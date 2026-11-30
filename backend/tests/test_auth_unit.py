"""Offline tests for accounts and sessions (#8): no database required."""

import os
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth import require_role
from app.config import load_settings
from app.main import create_app
from app.routers.auth import Registration
from app.security import (csrf_matches, csrf_token, hash_password, needs_rehash,
                          new_session_token, token_digest, verify_password)

FIXTURE_HASH = "!DISABLED_SYNTHETIC_FIXTURE_ACCOUNT"


def client(**overrides):
    settings = replace(load_settings(), static_dir=Path("/nonexistent"), **overrides)
    return TestClient(create_app(settings, connect=False), base_url="https://testserver")


class PasswordTests(unittest.TestCase):
    def test_argon2id_round_trip(self):
        stored = hash_password("correct horse battery")
        self.assertTrue(stored.startswith("$argon2id$"))
        self.assertTrue(verify_password(stored, "correct horse battery"))
        self.assertFalse(verify_password(stored, "correct horse batterY"))
        self.assertFalse(needs_rehash(stored))

    def test_unusable_hashes_never_verify(self):
        for stored in (FIXTURE_HASH, None, "", "plaintext"):
            self.assertFalse(verify_password(stored, FIXTURE_HASH), stored)


class TokenTests(unittest.TestCase):
    def test_digest_is_stable_sha256_hex(self):
        token = new_session_token()
        self.assertGreaterEqual(len(token), 43)
        self.assertEqual(token_digest(token), token_digest(token))
        self.assertRegex(token_digest(token), r"^[0-9a-f]{64}$")
        self.assertNotEqual(token_digest(token), token)

    def test_csrf_token_is_bound_to_session(self):
        first, second = new_session_token(), new_session_token()
        self.assertTrue(csrf_matches(first, csrf_token(first)))
        self.assertFalse(csrf_matches(first, csrf_token(second)))
        for supplied in (None, "", "0" * 64):
            self.assertFalse(csrf_matches(first, supplied))


class RegistrationModelTests(unittest.TestCase):
    def valid(self, **changes):
        return {"username": "alice_1", "email": "a@example.org",
                "password": "correct horse battery", **changes}

    def test_client_cannot_choose_role(self):
        with self.assertRaises(ValidationError):
            Registration(**self.valid(role="curator"))

    def test_field_rules(self):
        Registration(**self.valid())
        for bad in ({"username": "ab"}, {"username": "has space"}, {"username": "a@b.c"},
                    {"email": "not-an-email"}, {"password": "too short"}):
            with self.assertRaises(ValidationError, msg=bad):
                Registration(**self.valid(**bad))


class ConfigTests(unittest.TestCase):
    def test_cookie_name_and_secure_flag(self):
        with mock.patch.dict(os.environ, {"SESSION_COOKIE_SECURE": ""}):
            settings = load_settings()
        self.assertTrue(settings.cookie_secure)
        self.assertEqual(settings.session_cookie, "__Host-redb_session")
        with mock.patch.dict(os.environ, {"SESSION_COOKIE_SECURE": "false"}):
            settings = load_settings()
        self.assertFalse(settings.cookie_secure)
        self.assertEqual(settings.session_cookie, "redb_session")
        with mock.patch.dict(os.environ, {"SESSION_COOKIE_SECURE": "maybe"}), \
                self.assertRaises(ValueError):
            load_settings()

    def test_unknown_role_is_a_programming_error(self):
        with self.assertRaises(ValueError):
            require_role("admin")


class RouteGuardTests(unittest.TestCase):
    """Checks that reject a request before any database access."""

    def test_anonymous_me_is_401(self):
        with client() as c:
            response = c.get("/api/auth/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "Sign in required"})

    def test_cross_site_writes_are_rejected(self):
        body = {"username": "alice_1", "password": "correct horse battery"}
        with client() as c:
            for origin in ("https://evil.example", "null", "https://testserver.evil.example"):
                response = c.post("/api/auth/login", json=body, headers={"Origin": origin})
                self.assertEqual(response.status_code, 403, origin)
                self.assertEqual(response.json(), {"detail": "Cross-site request rejected"})

    def test_role_field_rejected_before_database(self):
        with client() as c:
            response = c.post("/api/auth/register", json={
                "username": "mallory", "email": "m@example.org",
                "password": "correct horse battery", "role": "curator"})
        self.assertEqual(response.status_code, 422)
        self.assertIn("role", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
