"""Live researcher submission tests (#9) against a migrated demo database.

Skipped unless REDB_API_TEST_DB is set. Accounts are named t9_<random>.
Cleanup removes their submissions, the audit rows of those submissions and
the accounts. It is best-effort, because the least-privilege runtime role
cannot delete accounts or audit history.
"""

import json
import os
import secrets
import unittest
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

DATABASE = os.environ.get("REDB_API_TEST_DB")
PASSWORD = "correct horse battery"
VALID = {"structure_id": "SYN-000001", "publication": "synthetic:publication:000001",
         "k1": {"value": 4.25, "units": "MJ/m^3", "temperature_K": 300},
         "curie_temperature": {"value": 550}}


@unittest.skipUnless(DATABASE, "set REDB_API_TEST_DB to run live MySQL API tests")
class LiveSubmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from app.config import load_settings
        from app.main import create_app
        settings = replace(load_settings(), db_name=DATABASE, static_dir=Path("/nonexistent"),
                           cache_seconds=0)
        cls.context = TestClient(create_app(settings), base_url="https://testserver")
        cls.anonymous = cls.context.__enter__()
        cls.app = cls.anonymous.app
        cls.alice, cls.alice_csrf = cls.account()
        cls.bob, cls.bob_csrf = cls.account()

    @classmethod
    def tearDownClass(cls):
        statements = (
            r"""DELETE a FROM Audit_Snapshot a JOIN `User` u
                  ON u.user_id = JSON_EXTRACT(COALESCE(a.after_state, a.before_state), '$.submitted_by')
                WHERE a.table_name = 'Measurement' AND u.username LIKE 't9\_%'""",
            r"DELETE m FROM Measurement m JOIN `User` u ON u.user_id = m.submitted_by "
            r"WHERE u.username LIKE 't9\_%'",
            r"DELETE FROM `User` WHERE username LIKE 't9\_%'",
        )
        try:
            for statement in statements:
                try:
                    cls.sql(statement)
                except OperationalError as exc:
                    if "1142" not in str(exc.orig):  # Runtime role: not permitted.
                        raise
        finally:
            cls.context.__exit__(None, None, None)

    @classmethod
    def account(cls, role=None):
        """Register (or provision, for other roles) a client with its own cookies."""
        from fastapi.testclient import TestClient
        client = TestClient(cls.app, base_url="https://testserver")
        name = "t9_" + secrets.token_hex(4)
        if role is None:
            response = client.post("/api/auth/register", json={
                "username": name, "email": f"{name}@example.org", "password": PASSWORD})
        else:
            from app.db import transaction
            from app.provision import provision
            with transaction() as connection:
                provision(connection, name, role, PASSWORD)
            response = client.post("/api/auth/login", json={"username": name, "password": PASSWORD})
        assert response.status_code in (200, 201), response.text
        return client, response.json()["csrf_token"]

    @classmethod
    def sql(cls, statement, **params):
        from app.db import get_engine
        with get_engine().begin() as connection:
            result = connection.execute(text(statement), params)
            return result.all() if result.returns_rows else None

    def submit(self, client=None, csrf=None, **changes):
        client, csrf = client or self.alice, csrf or self.alice_csrf
        return client.post("/api/submissions", json={**VALID, **changes},
                           headers={"X-CSRF-Token": csrf})

    def counts(self):
        return self.sql("SELECT (SELECT COUNT(*) FROM Measurement), "
                        "(SELECT COUNT(*) FROM Audit_Snapshot), "
                        "(SELECT COUNT(*) FROM Normalized_Property)")[0]

    def audit(self, measurement_id):
        return self.sql("SELECT action, before_state, after_state FROM Audit_Snapshot "
                        "WHERE table_name = 'Measurement' AND record_id = :id ORDER BY snapshot_id",
                        id=measurement_id)

    def public_ids(self, material_id):
        detail = self.anonymous.get(f"/api/materials/{material_id}").json()
        return {m["_id"] for m in detail["measurements"]}

    def test_create_is_pending_private_normalized_and_audited(self):
        stats = self.anonymous.get("/api/stats").json()
        response = self.submit()
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual((body["review_status"], body["grade"]), ("pending", None))
        self.assertEqual(body["structure"]["structure_id"], "SYN-000001")
        self.assertEqual(body["normalized_properties"]["k1_j_per_m3"], 4_250_000.0)

        measurement_id = int(body["_id"].removeprefix("meas-"))
        row = self.sql("SELECT match_index_4648, source_index, synthetic, raw_properties "
                       "FROM Measurement WHERE measurement_id = :id", id=measurement_id)[0]
        self.assertEqual(row[:3], (None, None, 1))
        self.assertTrue(json.loads(row[3])["synthetic"])
        # Same per-formula-unit volume the seed uses for this structure.
        seed_volume = self.sql("SELECT value FROM Normalized_Property WHERE measurement_id = 1 "
                               "AND property_name = 'k1_volume_per_fu_A3'")[0][0]
        typed = dict(self.sql("SELECT property_name, value FROM Normalized_Property "
                              "WHERE measurement_id = :id", id=measurement_id))
        self.assertEqual(len(typed), 5)
        self.assertAlmostEqual(typed["k1_volume_per_fu_A3"], seed_volume)

        [(action, before, after)] = self.audit(measurement_id)
        self.assertEqual((action, before), ("create", None))
        self.assertEqual(json.loads(after)["review_status"], "pending")

        # Private: not in public details or counts, but the shared revision moved.
        self.assertNotIn(body["_id"], self.public_ids(body["structure"]["material_id"]))
        after_stats = self.anonymous.get("/api/stats").json()
        self.assertEqual(after_stats["measurements"], stats["measurements"])
        self.assertGreater(after_stats["provenance"]["revision"], stats["provenance"]["revision"])
        listed = self.alice.get("/api/submissions").json()["items"]
        self.assertIn(body["_id"], [item["_id"] for item in listed])

    def test_owners_are_isolated(self):
        submission = self.submit().json()["_id"]
        headers = {"X-CSRF-Token": self.bob_csrf}
        self.assertEqual(self.bob.get(f"/api/submissions/{submission}").status_code, 404)
        self.assertEqual(self.bob.get(f"/api/submissions/{submission}/history").status_code, 404)
        self.assertEqual(self.bob.patch(f"/api/submissions/{submission}", headers=headers,
                                        json={"experimental": True}).status_code, 404)
        self.assertEqual(self.bob.delete(f"/api/submissions/{submission}",
                                         headers=headers).status_code, 404)
        self.assertNotIn(submission, [i["_id"] for i in self.bob.get("/api/submissions").json()["items"]])
        self.assertEqual(self.alice.get(f"/api/submissions/{submission}").json()["experimental"], False)

    def test_invalid_writes_change_nothing(self):
        submission = self.submit().json()["_id"]
        before = self.counts()
        bad_creates = [
            {"grade": "A"}, {"review_status": "approved"}, {"submitted_by": 1},
            {"structure_id": "SYN-999999"}, {"publication": "synthetic:publication:999999"},
            {"publication": "10.1000/real-doi"},
            {"k1": {"value": 1, "units": "T", "temperature_K": 300}},
            {"k1": {"value": 1, "units": "MJ/m^3", "temperature_K": 0}},
            {"k1": {"value": 5000, "units": "MJ/m^3", "temperature_K": 300}},
            {"k1": {"value": 1, "units": "MJ/m^3"}},
            {"curie_temperature": {"value": 300, "units": "C"}},
        ]
        for changes in bad_creates:
            self.assertEqual(self.submit(**changes).status_code, 422, changes)
        headers = {"X-CSRF-Token": self.alice_csrf}
        for patch in ({}, {"grade": "A"}, {"k1": None}, {"structure_id": "SYN-999999"}):
            response = self.alice.patch(f"/api/submissions/{submission}", json=patch, headers=headers)
            self.assertEqual(response.status_code, 422, patch)
        self.assertEqual(self.counts(), before)

    def test_editing_an_approved_record_returns_it_to_review(self):
        body = self.submit().json()
        measurement_id = int(body["_id"].removeprefix("meas-"))
        material = body["structure"]["material_id"]
        # Stand in for a curator approval (#10).
        self.sql("UPDATE Measurement SET review_status = 'approved', grade = 'A', reviewed_by = 2, "
                 "reviewed_at = NOW() WHERE measurement_id = :id", id=measurement_id)
        self.assertIn(body["_id"], self.public_ids(material))

        response = self.alice.patch(
            f"/api/submissions/{body['_id']}", headers={"X-CSRF-Token": self.alice_csrf},
            json={"k1": {"value": -1500, "units": "kJ/m^3", "temperature_K": 4.2},
                  "curie_temperature": None})
        self.assertEqual(response.status_code, 200, response.text)
        edited = response.json()
        self.assertEqual((edited["review_status"], edited["grade"], edited["reviewed_by"]),
                         ("pending", None, None))
        self.assertIsNone(edited["curie_temperature"])
        self.assertEqual(edited["normalized_properties"]["k1_j_per_m3"], -1_500_000.0)
        self.assertNotIn(body["_id"], self.public_ids(material))

        update = self.audit(measurement_id)[-1]
        self.assertEqual(update[0], "update")
        before, after = json.loads(update[1]), json.loads(update[2])
        self.assertEqual((before["review_status"], before["grade"]), ("approved", "A"))
        self.assertEqual(before["raw_properties"]["k1"]["value"], 4.25)
        self.assertEqual(after["raw_properties"]["k1"]["units"], "kJ/m^3")

    def test_delete_removes_data_but_keeps_history(self):
        submission = self.submit().json()["_id"]
        measurement_id = int(submission.removeprefix("meas-"))
        headers = {"X-CSRF-Token": self.alice_csrf}
        self.assertEqual(self.alice.delete(f"/api/submissions/{submission}").status_code, 403)
        self.assertEqual(self.alice.delete(f"/api/submissions/{submission}",
                                           headers=headers).status_code, 204)
        self.assertEqual(self.alice.get(f"/api/submissions/{submission}").status_code, 404)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM Normalized_Property "
                                  "WHERE measurement_id = :id", id=measurement_id)[0][0], 0)
        history = self.alice.get(f"/api/submissions/{submission}/history").json()["entries"]
        self.assertEqual([e["action"] for e in history], ["create", "delete"])
        self.assertEqual(history[-1]["before"]["raw_properties"]["k1"]["value"], 4.25)
        self.assertEqual(self.bob.get(f"/api/submissions/{submission}/history").status_code, 404)

    def test_seed_rows_are_never_editable(self):
        # Even a seed row's own fixture owner cannot change it through the API.
        alice_id = self.alice.get("/api/auth/me").json()["user"]["user_id"]
        [(original_owner,)] = self.sql("SELECT submitted_by FROM Measurement WHERE measurement_id = 1")
        self.sql("UPDATE Measurement SET submitted_by = :me WHERE measurement_id = 1", me=alice_id)
        try:
            headers = {"X-CSRF-Token": self.alice_csrf}
            self.assertEqual(self.alice.patch("/api/submissions/meas-1", headers=headers,
                                              json={"experimental": True}).status_code, 404)
            self.assertEqual(self.alice.delete("/api/submissions/meas-1",
                                               headers=headers).status_code, 404)
        finally:
            self.sql("UPDATE Measurement SET submitted_by = :owner WHERE measurement_id = 1",
                     owner=original_owner)

    def test_viewers_and_anonymous_users_cannot_submit(self):
        viewer, viewer_csrf = self.account(role="viewer")
        self.assertEqual(self.submit(viewer, viewer_csrf).status_code, 403)
        self.assertEqual(viewer.get("/api/submissions").status_code, 403)
        self.assertEqual(self.anonymous.post("/api/submissions", json=VALID).status_code, 401)
        self.assertEqual(self.alice.post("/api/submissions", json=VALID).status_code, 403)
        self.assertEqual(self.alice.get("/api/submissions/not-an-id").status_code, 404)


if __name__ == "__main__":
    unittest.main()
