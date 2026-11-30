"""Offline tests for the contact form (#22): models, limits, email format, and route guards."""

import unittest
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import load_settings
from app.main import create_app
from app.routers.contact import (MESSAGE_LIMIT, ContactMessage, MarkHandled, lock_name)

VALID = {"name": "Ada Lovelace", "email": "ada@example.org", "subject": "Hello",
         "body": "I have a question about a record."}


def email_of_length(length):
    domain = "d" * (length - 64 - 1 - 3) + ".co"
    return "a" * 64 + "@" + domain


class ContactMessageTests(unittest.TestCase):
    def test_valid_message(self):
        message = ContactMessage(**VALID)
        self.assertEqual(message.model_dump(), VALID)

    def test_text_is_trimmed_and_email_is_lowercased(self):
        message = ContactMessage(name="  Ada  ", email="  Ada@Example.ORG ", subject="\tHi\n",
                                 body="\n  Line one\nLine two  \n")
        self.assertEqual((message.name, message.email, message.subject),
                         ("Ada", "ada@example.org", "Hi"))
        self.assertEqual(message.body, "Line one\nLine two")

    def test_length_limits_are_inclusive(self):
        ContactMessage(**{**VALID, "name": "n" * 100, "subject": "s" * 150, "body": "b" * 5000})
        ContactMessage(**{**VALID, "email": email_of_length(254)})
        for field, size in (("name", 101), ("subject", 151), ("body", 5001)):
            with self.assertRaises(ValidationError, msg=field):
                ContactMessage(**{**VALID, field: "x" * size})
        with self.assertRaises(ValidationError):
            ContactMessage(**{**VALID, "email": email_of_length(255)})

    def test_blank_fields_are_rejected(self):
        for field in ("name", "email", "subject", "body"):
            for blank in ("", "   ", "\n\t "):
                with self.assertRaises(ValidationError, msg=(field, blank)):
                    ContactMessage(**{**VALID, field: blank})

    def test_missing_fields_are_rejected(self):
        for field in VALID:
            with self.assertRaises(ValidationError, msg=field):
                ContactMessage(**{k: v for k, v in VALID.items() if k != field})

    def test_email_format(self):
        for good in ("a@b.co", "first.last+tag@sub.example.org", "A@B.CO"):
            ContactMessage(**{**VALID, "email": good})
        for bad in ("plain", "a@b", "@b.co", "a@", "a@@b.co", "a@b@c.co", "a b@c.co",
                    "a@b .co", "a@b.co\n", "a@b.co, c@d.co", "a@b.", f"{'a' * 65}@b.co"):
            if bad == "a@b.co\n":
                continue  # Trimmed to a valid address.
            with self.assertRaises(ValidationError, msg=bad):
                ContactMessage(**{**VALID, "email": bad})

    def test_name_and_subject_are_one_line(self):
        for field in ("name", "subject"):
            for bad in ("two\nlines", "carriage\rreturn"):
                with self.assertRaises(ValidationError, msg=(field, bad)):
                    ContactMessage(**{**VALID, field: bad})

    def test_body_may_have_several_lines(self):
        ContactMessage(**{**VALID, "body": "one\n\ntwo\r\nthree"})

    def test_extra_fields_are_rejected(self):
        for extra in ({"user_id": 1}, {"status": "handled"}, {"handled_by": 1},
                      {"created_at": "2020-01-01"}, {"role": "curator"}):
            with self.assertRaises(ValidationError, msg=extra):
                ContactMessage(**VALID, **extra)

    def test_non_string_values_are_rejected(self):
        for field in VALID:
            for bad in (123, None, ["x"], {"a": 1}):
                with self.assertRaises(ValidationError, msg=(field, bad)):
                    ContactMessage(**{**VALID, field: bad})


class MarkHandledTests(unittest.TestCase):
    def test_only_handled_is_accepted(self):
        MarkHandled(status="handled")
        for bad in ({}, {"status": "new"}, {"status": "Handled"}, {"status": "handled", "x": 1},
                    {"status": None}, {"handled_by": 3}):
            with self.assertRaises(ValidationError, msg=bad):
                MarkHandled(**bad)


class RateLimitHelperTests(unittest.TestCase):
    def test_limit_is_five_per_hour(self):
        self.assertEqual(MESSAGE_LIMIT, 5)

    def test_lock_name_is_short_stable_and_per_address(self):
        first = lock_name("ada@example.org")
        self.assertEqual(first, lock_name("ada@example.org"))
        self.assertNotEqual(first, lock_name("bob@example.org"))
        self.assertTrue(first.startswith("redb_contact_"))
        self.assertEqual(len(first), len("redb_contact_") + 40)
        self.assertLessEqual(len(first), 64)  # MySQL's limit on lock names.
        self.assertNotIn("ada", first)  # The address itself never appears in the name.


class RouteGuardTests(unittest.TestCase):
    """These run with no database: everything below is decided before any query."""

    def setUp(self):
        settings = replace(load_settings(), static_dir=Path("/nonexistent"))
        self.app = create_app(settings, connect=False)
        self.client = TestClient(self.app, base_url="https://testserver")

    def test_anonymous_curator_routes_are_401(self):
        self.assertEqual(self.client.get("/api/review/messages").status_code, 401)
        self.assertEqual(self.client.get("/api/review/messages?status=handled").status_code, 401)
        self.assertEqual(self.client.post("/api/review/messages/1",
                                          json={"status": "handled"}).status_code, 401)

    def test_invalid_messages_are_422_before_the_database(self):
        for body in ({}, {**VALID, "email": "nope"}, {**VALID, "name": " "},
                     {**VALID, "body": "x" * 5001}, {**VALID, "user_id": 1},
                     {**VALID, "subject": "a\nb"}):
            response = self.client.post("/api/contact", json=body)
            self.assertEqual(response.status_code, 422, body)
            self.assertIsInstance(response.json()["detail"], str)

    def test_validation_errors_do_not_echo_the_message(self):
        response = self.client.post("/api/contact", json={**VALID, "email": "secret-not-an-email"})
        self.assertNotIn("secret-not-an-email", response.text)

    def test_body_must_be_json(self):
        for content_type in ("text/plain", "application/x-www-form-urlencoded"):
            response = self.client.post("/api/contact", content="name=a&email=a@b.co",
                                        headers={"content-type": content_type})
            self.assertEqual(response.status_code, 422, content_type)
        self.assertEqual(self.client.post("/api/contact", content="not json",
                                          headers={"content-type": "application/json"}).status_code,
                         422)

    def test_cross_site_posts_are_rejected(self):
        response = self.client.post("/api/contact", json=VALID,
                                    headers={"Origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "Cross-site request rejected"})

    def test_message_routes_come_before_the_review_id_route(self):
        # The OpenAPI paths follow registration order, which is the matching order.
        paths = list(self.app.openapi()["paths"])
        self.assertLess(paths.index("/api/review/messages"), paths.index("/api/review/{submission_id}"))

    def test_there_is_no_delete_route(self):
        for path, methods in self.app.openapi()["paths"].items():
            if path.startswith(("/api/contact", "/api/review/messages")):
                self.assertNotIn("delete", methods, path)
                self.assertNotIn("put", methods, path)
                self.assertNotIn("patch", methods, path)


if __name__ == "__main__":
    unittest.main()
