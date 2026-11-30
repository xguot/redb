"""Offline tests for curator review decisions (#10)."""

import unittest
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import load_settings
from app.main import create_app
from app.routers.review import ALLOWED_FROM, Decision


class DecisionTests(unittest.TestCase):
    def test_valid_decisions(self):
        Decision(decision="reject")
        for grade in ("A", "B", "C"):
            Decision(decision="approve", grade=grade)
        for code in ("#01", "#09", "#10", "#11"):
            Decision(decision="approve", grade="Not usable", reason_code=code)

    def test_invalid_decisions(self):
        for bad in ({"decision": "approve"}, {"decision": "approve", "grade": "Not usable"},
                    {"decision": "approve", "grade": "B", "reason_code": "#02"},
                    {"decision": "approve", "grade": "Not usable", "reason_code": "#00"},
                    {"decision": "approve", "grade": "Not usable", "reason_code": "#12"},
                    {"decision": "reject", "grade": "Not usable", "reason_code": "#02"},
                    {"decision": "pending"}, {"decision": "approve", "grade": "A", "owner": 3}):
            with self.assertRaises(ValidationError, msg=bad):
                Decision(**bad)

    def test_transitions(self):
        self.assertEqual(set(ALLOWED_FROM["approved"]), {"pending", "rejected", "approved"})
        self.assertEqual(set(ALLOWED_FROM["rejected"]), {"pending", "approved"})


class RouteGuardTests(unittest.TestCase):
    def test_anonymous_requests_are_rejected_before_database(self):
        settings = replace(load_settings(), static_dir=Path("/nonexistent"))
        with TestClient(create_app(settings, connect=False), base_url="https://testserver") as c:
            self.assertEqual(c.get("/api/review/queue").status_code, 401)
            self.assertEqual(c.post("/api/review/meas-1", json={"decision": "reject"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
