"""Live curator review tests (#10) against a migrated demo database.

Skipped unless REDB_API_TEST_DB is set. Accounts are named t10_<random>;
cleanup is best-effort, as in test_submissions_live.py.
"""

import json
import os
import secrets
import unittest
from dataclasses import replace
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

DATABASE = os.environ.get("REDB_API_TEST_DB")
PASSWORD = "correct horse battery"
SUBMISSION = {"structure_id": "SYN-000001", "publication": "synthetic:publication:000001",
              "k1": {"value": 4.25, "units": "MJ/m^3", "temperature_K": 300}}


@unittest.skipUnless(DATABASE, "set REDB_API_TEST_DB to run live MySQL API tests")
class LiveReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.config import load_settings
        from app.db import init_engine
        cls.settings = replace(load_settings(), db_name=DATABASE, static_dir=Path("/nonexistent"),
                               cache_seconds=0)
        init_engine(cls.settings)
        cls.start_app()
        cls.alice = cls.account("researcher")
        cls.bob = cls.account("researcher")
        cls.curator = cls.account("curator")
        cls.viewer = cls.account("viewer")

    @classmethod
    def start_app(cls):
        from app.main import create_app
        cls.app = create_app(cls.settings)

    @classmethod
    def tearDownClass(cls):
        from app.db import dispose_engine
        statements = (
            r"""DELETE a FROM Audit_Snapshot a JOIN `User` u
                  ON u.user_id = JSON_EXTRACT(COALESCE(a.after_state, a.before_state), '$.submitted_by')
                WHERE a.table_name = 'Measurement' AND u.username LIKE 't10\_%'""",
            r"DELETE m FROM Measurement m JOIN `User` u ON u.user_id = m.submitted_by "
            r"WHERE u.username LIKE 't10\_%'",
            r"DELETE FROM `User` WHERE username LIKE 't10\_%'",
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
        name = "t10_" + secrets.token_hex(4)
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
        return client

    @classmethod
    def sql(cls, statement, **params):
        from app.db import get_engine
        with get_engine().begin() as connection:
            result = connection.execute(text(statement), params)
            return result.all() if result.returns_rows else None

    def submit(self, client=None):
        response = (client or self.alice).post("/api/submissions", json=SUBMISSION)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def review(self, submission_id, client=None, **decision):
        return (client or self.curator).post(f"/api/review/{submission_id}", json=decision)

    def visibility(self, material_id):
        """What the public read routes report for one material."""
        from fastapi.testclient import TestClient
        public = TestClient(self.app, base_url="https://testserver")
        detail = public.get(f"/api/materials/{material_id}").json()
        exported = public.get("/api/materials/export.json", params={"q": detail["formula"]}).json()
        [export_row] = [i for i in exported["items"] if i["_id"] == material_id]
        stats = public.get("/api/stats").json()
        return {"ids": {m["_id"] for m in detail["measurements"]},
                "detail_count": detail["measurement_count"],
                "export_count": export_row["measurement_count"],
                "approved": stats["measurements"], "grades": stats["grades"]}

    def audit_count(self, measurement_id):
        return self.sql("SELECT COUNT(*) FROM Audit_Snapshot WHERE table_name = 'Measurement' "
                        "AND record_id = :id", id=measurement_id)[0][0]

    def test_decisions_change_public_visibility_everywhere(self):
        body = self.submit()
        material = body["structure"]["material_id"]
        queue = self.curator.get("/api/review/queue").json()
        self.assertIn(body["_id"], [item["_id"] for item in queue["items"]])
        self.assertIn("not scientific validation", queue["notice"])

        baseline = self.visibility(material)
        self.assertNotIn(body["_id"], baseline["ids"])
        response = self.review(body["_id"], decision="approve", grade="B")
        self.assertEqual(response.status_code, 200, response.text)
        approved = response.json()
        self.assertEqual((approved["review_status"], approved["grade"]), ("approved", "B"))
        self.assertTrue(approved["reviewed_by"].startswith("t10_"))
        self.assertIsNotNone(approved["reviewed_at"])

        shown = self.visibility(material)
        self.assertIn(body["_id"], shown["ids"])
        self.assertEqual(shown["detail_count"], baseline["detail_count"] + 1)
        self.assertEqual(shown["export_count"], baseline["export_count"] + 1)
        self.assertEqual(shown["approved"], baseline["approved"] + 1)
        self.assertEqual(shown["grades"]["B"], baseline["grades"]["B"] + 1)

        self.assertEqual(self.review(body["_id"], decision="reject").status_code, 200)
        self.assertEqual(self.visibility(material), baseline)

    def test_grades_and_reason_codes(self):
        submission = self.submit()["_id"]
        measurement_id = int(submission.removeprefix("meas-"))
        for decision in ({"decision": "approve"},
                         {"decision": "approve", "grade": "Not usable"},
                         {"decision": "approve", "grade": "A", "reason_code": "#03"},
                         {"decision": "approve", "grade": "Not usable", "reason_code": "#12"},
                         {"decision": "approve", "grade": "D"},
                         {"decision": "reject", "grade": "B"},
                         {"decision": "reject", "reason_code": "#01"},
                         {"decision": "publish"},
                         {"decision": "approve", "grade": "A", "reviewed_by": 1}):
            self.assertEqual(self.review(submission, **decision).status_code, 422, decision)
        self.assertEqual(self.audit_count(measurement_id), 1)  # Only the create.

        response = self.review(submission, decision="approve", grade="Not usable", reason_code="#03")
        body = response.json()
        self.assertEqual((body["review_status"], body["grade"], body["not_usable_reason_code"],
                          body["grade_reason"]), ("approved", "Not usable", "#03", "Synthetic reason 03"))
        response = self.review(submission, decision="reject")
        body = response.json()
        # Rejection is a review state, not the Not usable grade.
        self.assertEqual((body["review_status"], body["grade"], body["not_usable_reason_code"]),
                         ("rejected", None, None))

    def test_transitions_and_resubmission(self):
        submission = self.submit()["_id"]
        self.assertEqual(self.review(submission, decision="reject").status_code, 200)
        response = self.review(submission, decision="reject")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {"detail": "Cannot reject a submission that is rejected"})
        self.assertEqual(self.review(submission, decision="approve", grade="C").status_code, 200)
        self.assertEqual(self.review(submission, decision="approve", grade="A").json()["grade"], "A")

        # The owner edits it, so it goes back to the pending queue.
        edited = self.alice.patch(f"/api/submissions/{submission}", json={"experimental": True})
        self.assertEqual(edited.json()["review_status"], "pending")
        pending = self.curator.get("/api/review/queue").json()["items"]
        self.assertIn(submission, [item["_id"] for item in pending])

        history = self.alice.get(f"/api/submissions/{submission}/history").json()["entries"]
        self.assertEqual([e["action"] for e in history],
                         ["create", "review", "review", "review", "update"])
        review = self.sql("SELECT before_state, after_state, changed_by FROM Audit_Snapshot "
                          "WHERE table_name = 'Measurement' AND record_id = :id AND action = 'review' "
                          "ORDER BY snapshot_id LIMIT 1", id=int(submission.removeprefix("meas-")))[0]
        self.assertEqual(json.loads(review[0])["review_status"], "pending")
        self.assertEqual(json.loads(review[1])["review_status"], "rejected")
        self.assertEqual(self.review("meas-1", decision="reject").status_code, 404)  # Seed row.
        self.assertEqual(self.review("meas-999999999", decision="reject").status_code, 404)

    def test_only_other_curators_can_review(self):
        from fastapi.testclient import TestClient
        submission = self.submit()["_id"]
        measurement_id = int(submission.removeprefix("meas-"))
        anonymous = TestClient(self.app, base_url="https://testserver")
        self.assertEqual(anonymous.get("/api/review/queue").status_code, 401)
        self.assertEqual(anonymous.post(f"/api/review/{submission}",
                                        json={"decision": "reject"}).status_code, 401)
        for client in (self.viewer, self.alice, self.bob):
            self.assertEqual(client.get("/api/review/queue").status_code, 403)
            self.assertEqual(self.review(submission, client, decision="approve", grade="A").status_code, 403)
        no_csrf = TestClient(self.app, base_url="https://testserver", cookies=self.curator.cookies)
        self.assertEqual(no_csrf.post(f"/api/review/{submission}",
                                      json={"decision": "reject"}).status_code, 403)
        # A curator may submit data but not approve it.
        own = self.submit(self.curator)["_id"]
        response = self.review(own, decision="approve", grade="A")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "Curators cannot review their own submissions"})

        row = self.sql("SELECT review_status, grade, reviewed_by FROM Measurement "
                       "WHERE measurement_id = :id", id=measurement_id)[0]
        self.assertEqual(tuple(row), ("pending", None, None))
        self.assertEqual(self.audit_count(measurement_id), 1)

    def test_review_state_survives_restart(self):
        from fastapi.testclient import TestClient
        from app.db import dispose_engine, init_engine
        from app.repository import clear_stats_cache
        submission = self.submit()["_id"]
        self.review(submission, decision="approve", grade="A")
        cookies = dict(self.curator.cookies)
        # New pool, new app object, empty caches: like a new Cloud Run instance.
        dispose_engine()
        init_engine(self.settings)
        clear_stats_cache()
        self.start_app()
        curator = TestClient(self.app, base_url="https://testserver", cookies=cookies)
        approved = curator.get("/api/review/queue", params={"status": "approved"}).json()["items"]
        [item] = [i for i in approved if i["_id"] == submission]
        self.assertEqual((item["grade"], item["reviewed_by"]),
                         ("A", curator.get("/api/auth/me").json()["user"]["username"]))


if __name__ == "__main__":
    unittest.main()
