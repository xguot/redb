"""Live account and session tests (#8) against a migrated demo database.

Skipped unless REDB_API_TEST_DB is set (see test_api_live.py). The tests
create accounts named t8_<random> and delete them afterwards; their sessions
are removed by the Session foreign key's ON DELETE CASCADE.
"""

import os
import secrets
import unittest
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from sqlalchemy import text

DATABASE = os.environ.get("REDB_API_TEST_DB")
PASSWORD = "correct horse battery"
PREFIX = "t8_"


@unittest.skipUnless(DATABASE, "set REDB_API_TEST_DB to run live MySQL API tests")
class LiveAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.config import load_settings
        cls.settings = replace(load_settings(), db_name=DATABASE, static_dir=Path("/nonexistent"),
                               cookie_secure=True)

    @classmethod
    def tearDownClass(cls):
        from sqlalchemy.exc import OperationalError
        try:
            with cls.engine_scope() as engine, engine.begin() as connection:
                connection.execute(text(r"DELETE FROM `User` WHERE username LIKE 't8\_%'"))
        except OperationalError as exc:
            # The least-privilege runtime account (db/security/roles.sql) may not
            # delete accounts. The t8_ accounts own no data, so leave them.
            if "1142" not in str(exc.orig):
                raise
            print("Skipped t8_ account cleanup: the database user cannot delete accounts.")

    @classmethod
    @contextmanager
    def engine_scope(cls):
        from app.db import dispose_engine, init_engine
        engine = init_engine(cls.settings)
        try:
            yield engine
        finally:
            dispose_engine()

    @contextmanager
    def client(self):
        """A fresh app instance. Leaving the block disposes its pool, like a restart."""
        from fastapi.testclient import TestClient
        from app.main import create_app
        with TestClient(create_app(self.settings), base_url="https://testserver") as client:
            yield client

    def new_name(self):
        return PREFIX + secrets.token_hex(4)

    def register(self, client, name=None, **extra):
        name = name or self.new_name()
        body = {"username": name, "email": f"{name}@example.org", "password": PASSWORD, **extra}
        return client.post("/api/auth/register", json=body)

    def sql(self, statement, **params):
        from app.db import get_engine
        with get_engine().begin() as connection:
            result = connection.execute(text(statement), params)
            return result.all() if result.returns_rows else None

    def test_register_login_me_logout(self):
        with self.client() as c:
            response = self.register(c)
            self.assertEqual(response.status_code, 201, response.text)
            body = response.json()
            self.assertEqual(body["user"]["role"], "researcher")
            self.assertEqual(response.headers["cache-control"], "no-store")
            cookie = response.headers["set-cookie"]
            for attribute in ("__Host-redb_session=", "HttpOnly", "Secure", "Path=/",
                              "SameSite=strict"):
                self.assertIn(attribute, cookie)
            self.assertNotIn("Domain", cookie)

            me = c.get("/api/auth/me").json()
            self.assertEqual(me["user"], body["user"])
            self.assertEqual(me["csrf_token"], body["csrf_token"])

            # Logout needs the CSRF header; without it the session survives.
            self.assertEqual(c.post("/api/auth/logout").status_code, 403)
            self.assertEqual(c.get("/api/auth/me").status_code, 200)
            response = c.post("/api/auth/logout", headers={"X-CSRF-Token": body["csrf_token"]})
            self.assertEqual(response.status_code, 204)
            self.assertEqual(c.get("/api/auth/me").status_code, 401)

            # Logging back in, by username or email, issues a new session.
            name = body["user"]["username"]
            for identifier in (name, f"{name.upper()}@EXAMPLE.ORG"):
                response = c.post("/api/auth/login",
                                  json={"username": identifier, "password": PASSWORD})
                self.assertEqual(response.status_code, 200, identifier)
                self.assertNotEqual(response.json()["csrf_token"], body["csrf_token"])

            rows = self.sql("SELECT s.token_hash, s.revoked_at FROM `Session` s "
                            "JOIN `User` u USING (user_id) WHERE u.username = :u", u=name)
            # Only digests are stored, and the pre-login session was revoked then pruned.
            self.assertEqual(len(rows), 1)
            self.assertRegex(rows[0][0], r"^[0-9a-f]{64}$")
            self.assertIsNone(rows[0][1])

    def test_sessions_survive_restart_and_are_independent(self):
        with self.client() as first:
            alice = self.register(first).json()
            alice_cookies = dict(first.cookies)
        with self.client() as second:
            bob = self.register(second).json()
        # A new app instance with a new pool still accepts the stored sessions.
        with self.client() as restarted:
            restarted.cookies.update(alice_cookies)
            self.assertEqual(restarted.get("/api/auth/me").json()["user"], alice["user"])
        self.assertNotEqual(alice["user"]["user_id"], bob["user"]["user_id"])

    def test_expired_and_revoked_sessions_are_rejected(self):
        with self.client() as c:
            user = self.register(c).json()["user"]
            self.sql("UPDATE `Session` SET created_at = NOW() - INTERVAL 2 DAY, "
                     "expires_at = NOW() - INTERVAL 1 SECOND WHERE user_id = :id",
                     id=user["user_id"])
            self.assertEqual(c.get("/api/auth/me").status_code, 401)

            c.post("/api/auth/login", json={"username": user["username"], "password": PASSWORD})
            self.assertEqual(c.get("/api/auth/me").status_code, 200)
            self.sql("UPDATE `Session` SET revoked_at = NOW() WHERE user_id = :id",
                     id=user["user_id"])
            self.assertEqual(c.get("/api/auth/me").status_code, 401)

    def test_login_failures_are_indistinguishable(self):
        with self.client() as c:
            name = self.register(c).json()["user"]["username"]
            attempts = [(name, "wrong password!!"), (self.new_name(), PASSWORD),
                        ("demo_curator", "!DISABLED_SYNTHETIC_FIXTURE_ACCOUNT"),
                        ("demo_researcher_1", PASSWORD)]
            for username, password in attempts:
                response = c.post("/api/auth/login",
                                  json={"username": username, "password": password})
                self.assertEqual(response.status_code, 401, username)
                self.assertEqual(response.json(), {"detail": "Invalid username or password"})

    def test_duplicates_and_role_escalation_are_rejected(self):
        with self.client() as c:
            name = self.new_name()
            self.assertEqual(self.register(c, name).status_code, 201)
            self.assertEqual(self.register(c, name.upper()).status_code, 409)
            response = c.post("/api/auth/register", json={
                "username": self.new_name(), "email": f"{name}@EXAMPLE.org", "password": PASSWORD})
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json(), {"detail": "That username or email is already registered"})

            escalated = self.new_name()
            response = self.register(c, escalated, role="curator")
            self.assertEqual(response.status_code, 422)
            self.assertEqual(self.sql("SELECT COUNT(*) FROM `User` WHERE username = :u",
                                      u=escalated)[0][0], 0)

    def test_provisioned_curator_can_log_in_and_reset_revokes_sessions(self):
        from app.db import transaction
        from app.provision import provision
        name = self.new_name()
        with self.client() as c:
            with transaction() as connection:
                _, created = provision(connection, name, "curator", "first long password")
            self.assertTrue(created)
            response = c.post("/api/auth/login",
                              json={"username": name, "password": "first long password"})
            self.assertEqual(response.json()["user"]["role"], "curator")

            with transaction() as connection:
                _, created = provision(connection, name, "curator", "second long password")
            self.assertFalse(created)
            self.assertEqual(c.get("/api/auth/me").status_code, 401)
            response = c.post("/api/auth/login",
                              json={"username": name, "password": "first long password"})
            self.assertEqual(response.status_code, 401)

            with transaction() as connection, self.assertRaises(ValueError):
                provision(connection, "etl_system", "curator", "a long enough password")


if __name__ == "__main__":
    unittest.main()
