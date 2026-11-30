"""Live contact form tests (#22) against a migrated demo database.

Skipped unless REDB_API_TEST_DB is set. Accounts are named t22_<random> and
every message uses a t22_<random> name or address, so runs never collide.
Cleanup is best-effort, as in test_review_live.py: the least-privilege runtime
role (db/security/roles.sql) cannot delete messages or accounts, so as that
role the test rows stay until an admin run removes them.
"""

import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

DATABASE = os.environ.get("REDB_API_TEST_DB")
PASSWORD = "correct horse battery"


@unittest.skipUnless(DATABASE, "set REDB_API_TEST_DB to run live MySQL API tests")
class LiveContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.config import load_settings
        from app.db import init_engine
        cls.settings = replace(load_settings(), db_name=DATABASE, static_dir=Path("/nonexistent"))
        init_engine(cls.settings)
        from app.main import create_app
        cls.app = create_app(cls.settings)
        cls.alice = cls.account("researcher")
        cls.curator = cls.account("curator")
        cls.other_curator = cls.account("curator")
        cls.viewer = cls.account("viewer")

    @classmethod
    def tearDownClass(cls):
        from app.db import dispose_engine
        statements = (
            r"DELETE FROM Contact_Message WHERE name LIKE 't22\_%' OR email LIKE 't22\_%'",
            r"DELETE FROM `User` WHERE username LIKE 't22\_%'",
        )
        try:
            for statement in statements:
                try:
                    cls.sql(statement)
                except OperationalError as exc:
                    if "1142" not in str(exc.orig):  # Runtime role: not permitted.
                        raise
        finally:
            dispose_engine()

    @classmethod
    def account(cls, role):
        """A signed-in client. Researchers register; other roles are provisioned."""
        from fastapi.testclient import TestClient
        client = TestClient(cls.app, base_url="https://testserver")
        name = "t22_" + secrets.token_hex(4)
        if role == "researcher":
            response = client.post("/api/auth/register", json={
                "username": name, "email": f"{name}@example.org", "password": PASSWORD})
        else:
            from app.db import transaction
            from app.provision import provision
            with transaction() as connection:
                provision(connection, name, role, PASSWORD)
            response = client.post("/api/auth/login", json={"username": name, "password": PASSWORD})
        assert response.status_code in (200, 201), response.text
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        client.username = name
        client.user_id = response.json()["user"]["user_id"]
        return client

    @classmethod
    def sql(cls, statement, **params):
        from app.db import get_engine
        with get_engine().begin() as connection:
            result = connection.execute(text(statement), params)
            return result.all() if result.returns_rows else None

    def anonymous(self):
        from fastapi.testclient import TestClient
        return TestClient(self.app, base_url="https://testserver")

    def payload(self, **changes):
        """A valid message with a fresh sender tag in the name and address."""
        tag = "t22_" + secrets.token_hex(4)
        return {"name": tag, "email": f"{tag}@example.org", "subject": "Hello",
                "body": "A question about a record.", **changes}

    def stored(self, message):
        """Rows for a payload's sender, by name or address, whatever else is invalid."""
        return self.sql("SELECT message_id, name, email, subject, body, user_id, status, "
                        "handled_by, handled_at FROM Contact_Message "
                        "WHERE name = :name OR email = :email ORDER BY message_id",
                        name=message["name"], email=message["email"].strip().lower())

    def send(self, message=None, client=None, **changes):
        message = message or self.payload(**changes)
        return message, (client or self.anonymous()).post("/api/contact", json=message)

    def listed(self, client, status, ids):
        """Items with these IDs, in listing order, found by walking every page."""
        found, page = [], 1
        while True:
            body = client.get("/api/review/messages",
                              params={"status": status, "page": page, "page_size": 100}).json()
            found += [item for item in body["items"] if item["message_id"] in ids]
            if page * 100 >= body["total"]:
                return found
            page += 1

    # ---- Sending ----

    def test_anonymous_send_stores_one_new_message(self):
        message, response = self.send(email="  Ada.Test@Example.ORG ", name="  t22_anon  ")
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(set(body), {"message_id", "status", "created_at"})
        self.assertEqual(body["status"], "new")
        self.assertTrue(body["created_at"].endswith("Z"))
        rows = self.sql("SELECT name, email, subject, body, user_id, status, handled_by, handled_at "
                        "FROM Contact_Message WHERE message_id = :id", id=body["message_id"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(tuple(rows[0]), ("t22_anon", "ada.test@example.org", message["subject"],
                                          message["body"], None, "new", None, None))

    def test_signed_in_send_links_the_user(self):
        message, response = self.send(client=self.alice)
        self.assertEqual(response.status_code, 201, response.text)
        [row] = self.stored(message)
        self.assertEqual(row[5], self.alice.user_id)

    def test_user_id_is_never_taken_from_the_body(self):
        message = self.payload()
        for extra in ({"user_id": self.curator.user_id}, {"status": "handled"},
                      {"handled_by": self.curator.user_id}):
            response = self.anonymous().post("/api/contact", json={**message, **extra})
            self.assertEqual(response.status_code, 422, extra)
        self.assertEqual(self.stored(message), [])

    def test_an_invalid_or_stale_session_cookie_sends_anonymously(self):
        client = self.anonymous()
        client.cookies.set(self.settings.session_cookie, "not-a-real-session-token")
        message, response = self.send(client=client)
        self.assertEqual(response.status_code, 201, response.text)
        [row] = self.stored(message)
        self.assertIsNone(row[5])

    def test_a_signed_in_user_needs_no_csrf_token(self):
        from fastapi.testclient import TestClient
        client = TestClient(self.app, base_url="https://testserver")
        client.cookies.update(self.alice.cookies)  # Cookie only, no X-CSRF-Token header.
        message, response = self.send(client=client)
        self.assertEqual(response.status_code, 201, response.text)
        [row] = self.stored(message)
        self.assertEqual(row[5], self.alice.user_id)

    def test_cross_site_posts_write_nothing(self):
        message = self.payload()
        response = self.anonymous().post("/api/contact", json=message,
                                         headers={"Origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.stored(message), [])
        same_site = self.anonymous().post("/api/contact", json=message,
                                          headers={"Origin": "https://testserver"})
        self.assertEqual(same_site.status_code, 201, same_site.text)

    def test_invalid_messages_write_nothing(self):
        tag = "t22_" + secrets.token_hex(4)
        base = {"name": tag, "email": f"{tag}@example.org", "subject": "Hello", "body": "Hi"}
        bad = ({**base, "email": "not-an-email"}, {**base, "email": "a@b"},
               {**base, "name": "   "}, {**base, "subject": ""}, {**base, "body": "  \n "},
               {**base, "name": "n" * 101}, {**base, "subject": "s" * 151},
               {**base, "body": "b" * 5001}, {**base, "subject": "two\nlines"},
               {**base, "user_id": 1}, {k: v for k, v in base.items() if k != "body"})
        for message in bad:
            response = self.anonymous().post("/api/contact", json=message)
            self.assertEqual(response.status_code, 422, message)
        wrong_type = self.anonymous().post("/api/contact", content="name=x&email=a@b.co",
                                           headers={"content-type": "text/plain"})
        self.assertEqual(wrong_type.status_code, 422)
        self.assertEqual(self.stored(base), [])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM Contact_Message WHERE name = :t "
                                  "OR email = :e", t=tag, e=base["email"])[0][0], 0)

    def test_limits_are_inclusive(self):
        tag = "t22_" + secrets.token_hex(4)
        message = {"name": "n" * 100, "email": f"{tag}@example.org", "subject": "s" * 150,
                   "body": "b" * 5000}
        response = self.anonymous().post("/api/contact", json=message)
        self.assertEqual(response.status_code, 201, response.text)
        [row] = self.sql("SELECT CHAR_LENGTH(name), CHAR_LENGTH(subject), CHAR_LENGTH(body) "
                         "FROM Contact_Message WHERE message_id = :id",
                         id=response.json()["message_id"])
        self.assertEqual(tuple(row), (100, 150, 5000))

    # ---- Rate limit ----

    def test_sixth_message_in_an_hour_is_429_and_writes_nothing(self):
        message = self.payload()
        for _ in range(5):
            self.assertEqual(self.send(message)[1].status_code, 201)
        response = self.anonymous().post("/api/contact", json=message)
        self.assertEqual(response.status_code, 429, response.text)
        self.assertIn("Too many messages", response.json()["detail"])
        self.assertEqual(len(self.stored(message)), 5)
        # The limit is per address, and ignores case and surrounding spaces.
        shouted = {**message, "email": "  " + message["email"].upper() + " "}
        self.assertEqual(self.anonymous().post("/api/contact", json=shouted).status_code, 429)
        self.assertEqual(len(self.stored(message)), 5)
        self.assertEqual(self.send()[1].status_code, 201)

    def test_old_messages_stop_counting_after_an_hour(self):
        message = self.payload()
        for _ in range(5):
            self.assertEqual(self.send(message)[1].status_code, 201)
        self.assertEqual(self.send(message)[1].status_code, 429)
        self.sql("UPDATE Contact_Message SET created_at = CURRENT_TIMESTAMP - INTERVAL 61 MINUTE "
                 "WHERE email = :email ORDER BY message_id LIMIT 2", email=message["email"])
        self.assertEqual(self.send(message)[1].status_code, 201)
        self.assertEqual(self.send(message)[1].status_code, 201)
        self.assertEqual(self.send(message)[1].status_code, 429)
        self.assertEqual(len(self.stored(message)), 7)

    def test_concurrent_requests_for_one_address_store_exactly_five(self):
        message = self.payload()

        def post(_):
            return self.anonymous().post("/api/contact", json=message).status_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = sorted(pool.map(post, range(8)))
        self.assertEqual(statuses, [201] * 5 + [429] * 3)
        self.assertEqual(len(self.stored(message)), 5)

    def test_the_lock_is_released_after_every_outcome(self):
        from app.db import get_engine
        from app.routers.contact import lock_name
        message = self.payload()
        for _ in range(6):  # Five sent, then one refused.
            self.send(message)
        self.send({**message, "email": "bad"})
        with get_engine().connect() as connection:
            free = connection.execute(text("SELECT IS_FREE_LOCK(:n)"),
                                      {"n": lock_name(message["email"])}).scalar()
        self.assertEqual(free, 1)

    # ---- Curator routes ----

    def test_curator_lists_oldest_first_and_filters_by_status(self):
        messages = [self.payload(subject=f"Order {n}") for n in range(3)]
        ids = [self.send(m)[1].json()["message_id"] for m in messages]
        items = self.listed(self.curator, "new", set(ids))
        self.assertEqual([item["message_id"] for item in items], ids)
        first = items[0]
        self.assertEqual(set(first), {"message_id", "name", "email", "subject", "body", "status",
                                      "created_at", "user_id", "username", "handled_by",
                                      "handled_at"})
        self.assertEqual((first["status"], first["handled_by"], first["handled_at"],
                          first["user_id"], first["username"]), ("new", None, None, None, None))
        self.assertEqual(self.listed(self.curator, "handled", set(ids)), [])
        self.assertEqual(self.curator.get("/api/review/messages").json()["status"], "new")

    def test_list_shows_the_signed_in_sender(self):
        message, response = self.send(client=self.alice)
        [item] = self.listed(self.curator, "new", {response.json()["message_id"]})
        self.assertEqual((item["user_id"], item["username"]),
                         (self.alice.user_id, self.alice.username))

    def test_list_paging(self):
        for _ in range(3):
            self.send()
        body = self.curator.get("/api/review/messages", params={"page_size": 2}).json()
        self.assertEqual((body["page"], body["page_size"], len(body["items"])), (1, 2, 2))
        self.assertGreaterEqual(body["total"], 3)
        second = self.curator.get("/api/review/messages", params={"page_size": 2, "page": 2}).json()
        self.assertEqual(second["page"], 2)
        self.assertFalse({i["message_id"] for i in body["items"]}
                         & {i["message_id"] for i in second["items"]})
        for params in ({"page": 0}, {"page_size": 0}, {"page_size": 101}, {"status": "all"}):
            self.assertEqual(self.curator.get("/api/review/messages", params=params).status_code,
                             422, params)

    def test_curator_marks_a_message_handled(self):
        message, response = self.send(client=self.alice)
        message_id = response.json()["message_id"]
        handled = self.curator.post(f"/api/review/messages/{message_id}", json={"status": "handled"})
        self.assertEqual(handled.status_code, 200, handled.text)
        body = handled.json()
        self.assertEqual((body["message_id"], body["status"], body["handled_by"]),
                         (message_id, "handled", self.curator.username))
        self.assertTrue(body["handled_at"].endswith("Z"))
        self.assertEqual((body["email"], body["body"]), (message["email"], message["body"]))
        [row] = self.stored(message)
        self.assertEqual((row[6], row[7]), ("handled", self.curator.user_id))
        self.assertIsNotNone(row[8])
        self.assertEqual([i["message_id"] for i in self.listed(self.curator, "new", {message_id})], [])
        [item] = self.listed(self.curator, "handled", {message_id})
        self.assertEqual(item["handled_by"], self.curator.username)

    def test_handling_twice_is_409_and_keeps_the_first_curator(self):
        message, response = self.send()
        url = f"/api/review/messages/{response.json()['message_id']}"
        self.assertEqual(self.curator.post(url, json={"status": "handled"}).status_code, 200)
        [before] = self.stored(message)
        again = self.other_curator.post(url, json={"status": "handled"})
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.json(), {"detail": "Message is already handled"})
        self.assertEqual(self.stored(message), [before])

    def test_unknown_message_is_404(self):
        response = self.curator.post("/api/review/messages/2147483647", json={"status": "handled"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Message not found"})

    def test_bad_ids_and_bodies_are_422_and_change_nothing(self):
        message, response = self.send()
        url = f"/api/review/messages/{response.json()['message_id']}"
        for bad in ({"status": "new"}, {"status": "handled", "handled_by": 1}, {}, {"status": None}):
            self.assertEqual(self.curator.post(url, json=bad).status_code, 422, bad)
        for bad_id in ("0", "-1", "abc", "2147483648"):
            self.assertEqual(self.curator.post(f"/api/review/messages/{bad_id}",
                                               json={"status": "handled"}).status_code, 422, bad_id)
        self.assertEqual(self.stored(message)[0][6], "new")

    def test_there_is_no_delete_route(self):
        message, response = self.send()
        url = f"/api/review/messages/{response.json()['message_id']}"
        self.assertIn(self.curator.delete(url).status_code, (404, 405))
        self.assertEqual(len(self.stored(message)), 1)

    # ---- Who may do what ----

    def test_only_curators_can_list_or_handle(self):
        message, response = self.send()
        url = f"/api/review/messages/{response.json()['message_id']}"
        handle = {"status": "handled"}
        self.assertEqual(self.anonymous().get("/api/review/messages").status_code, 401)
        self.assertEqual(self.anonymous().post(url, json=handle).status_code, 401)
        for client in (self.alice, self.viewer):
            self.assertEqual(client.get("/api/review/messages").status_code, 403, client.username)
            self.assertEqual(client.get("/api/review/messages?status=handled").status_code, 403)
            forbidden = client.post(url, json=handle)
            self.assertEqual(forbidden.status_code, 403, client.username)
            self.assertEqual(forbidden.json(), {"detail": "This action requires the curator role"})
        self.assertEqual(self.stored(message)[0][6], "new")

    def test_handling_needs_the_csrf_header(self):
        from fastapi.testclient import TestClient
        message, response = self.send()
        url = f"/api/review/messages/{response.json()['message_id']}"
        client = TestClient(self.app, base_url="https://testserver")
        client.cookies.update(self.curator.cookies)  # Signed in, but no CSRF header.
        forbidden = client.post(url, json={"status": "handled"})
        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(forbidden.json(), {"detail": "Missing or invalid CSRF token"})
        self.assertEqual(client.get("/api/review/messages").status_code, 200)  # Reads need none.
        self.assertEqual(self.stored(message)[0][6], "new")

    # ---- Routing and constraints ----

    def test_messages_list_is_not_swallowed_by_the_review_id_route(self):
        self.send()
        response = self.curator.get("/api/review/messages")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("items", response.json())
        self.assertNotIn("detail", response.json())
        # The review routes next door still work.
        self.assertEqual(self.curator.get("/api/review/queue").status_code, 200)
        self.assertEqual(self.curator.get("/api/review/meas-1").status_code, 404)

    def test_the_database_rejects_what_the_api_would_never_send(self):
        tag = "t22_" + secrets.token_hex(4)
        email = f"{tag}@example.org"
        valid = {"name": tag, "email": email, "subject": "s", "body": "b", "status": "new",
                 "handled_at": None}
        bad_rows = ({"name": " " + tag}, {"email": "a@b"}, {"email": "a b@c.co"},
                    {"email": "a@@b.co"}, {"subject": ""}, {"body": "  "}, {"status": "archived"},
                    {"status": "handled"},  # Handled needs handled_at.
                    {"handled_at": "2026-01-01 00:00:00"})  # New must not have it.
        for change in bad_rows:
            with self.assertRaises(OperationalError, msg=change) as caught:
                self.sql("INSERT INTO Contact_Message (name, email, subject, body, status, handled_at)"
                         " VALUES (:name, :email, :subject, :body, :status, :handled_at)",
                         **{**valid, **change})
            self.assertIn("3819", str(caught.exception.orig))  # Check constraint violated.
        self.assertEqual(self.sql("SELECT COUNT(*) FROM Contact_Message WHERE email = :e",
                                  e=email)[0][0], 0)

    def test_deleting_accounts_keeps_their_messages(self):
        sender, handler = self.account("researcher"), self.account("curator")
        message, response = self.send(client=sender)
        message_id = response.json()["message_id"]
        self.assertEqual(handler.post(f"/api/review/messages/{message_id}",
                                      json={"status": "handled"}).status_code, 200)
        try:
            self.sql("DELETE FROM `User` WHERE user_id IN (:a, :b)",
                     a=sender.user_id, b=handler.user_id)
        except OperationalError as exc:
            if "1142" not in str(exc.orig):
                raise
            self.skipTest("the database user cannot delete accounts")
        [row] = self.stored(message)
        self.assertEqual((row[5], row[6], row[7]), (None, "handled", None))
        self.assertIsNotNone(row[8])


if __name__ == "__main__":
    unittest.main()
