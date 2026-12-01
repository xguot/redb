"""Live tests against a migrated synthetic demo database.

Skipped unless REDB_API_TEST_DB names a database prepared with
scripts/setup_demo.py (for example rareeart_demo). Connection settings come
from the usual DB_* environment variables. The tests only read, except one
that inserts a pending measurement inside a transaction and rolls it back.
"""

import csv
import io
import json
import os
import unittest
from dataclasses import replace
from pathlib import Path

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[2]
DATABASE = os.environ.get("REDB_API_TEST_DB")


@unittest.skipUnless(DATABASE, "set REDB_API_TEST_DB to run live MySQL API tests")
class LiveApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from app.config import load_settings
        from app.main import create_app
        settings = replace(load_settings(), db_name=DATABASE, static_dir=Path("/nonexistent"),
                           cache_seconds=0)
        cls.context = TestClient(create_app(settings))
        cls.client = cls.context.__enter__()
        cls.manifest = json.loads((ROOT / "db/demo/synthetic_demo.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.context.__exit__(None, None, None)

    def get(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_ready(self):
        self.assertEqual(self.get("/api/health/ready"), {"status": "ready"})

    def test_stats_reconcile_with_manifest(self):
        stats = self.get("/api/stats")
        counts = self.manifest["table_counts"]
        self.assertEqual(stats["materials"], self.manifest["composition_count"])
        self.assertEqual(stats["structures"], counts["Structure"])
        self.assertEqual(stats["measurements"], counts["Measurement"])
        self.assertEqual(stats["publications"], counts["Publication"])
        self.assertEqual(stats["grades"], self.manifest["grade_counts"])
        self.assertEqual(sum(stats["crystal_systems"].values()), stats["materials"])
        self.assertTrue(stats["provenance"]["synthetic"])
        self.assertEqual(stats["provenance"]["seed_sha256"], self.manifest["sql_sha256"])

    def test_record_kinds_match_manifest(self):
        structure_only = self.get("/api/materials?record_kind=structure_only")["total"]
        measured = self.get("/api/materials?record_kind=measured")["total"]
        self.assertEqual(structure_only, self.manifest["structure_only_compositions"])
        self.assertEqual(structure_only + measured, self.manifest["composition_count"])

    def test_pagination_is_stable_and_complete(self):
        seen = []
        for sort in ("relevance", "formula", "measurements", "k1_desc"):
            seen = []
            page = 1
            while True:
                result = self.get(f"/api/materials?sort={sort}&page={page}&page_size=25")
                seen.extend(item["_id"] for item in result["items"])
                if page * 25 >= result["total"]:
                    break
                page += 1
            self.assertEqual(len(seen), len(set(seen)), sort)
            self.assertEqual(len(seen), self.manifest["composition_count"], sort)

    def test_element_modes(self):
        contains = self.get("/api/materials?elements=Sm&page_size=100")
        self.assertTrue(all("Sm" in item["elements"] for item in contains["items"]))
        exact = self.get("/api/materials?elements=Fe,Sm&element_mode=exact&page_size=100")
        self.assertTrue(all(sorted(item["elements"]) == ["Fe", "Sm"] for item in exact["items"]))
        self.assertLessEqual(exact["total"], contains["total"])
        self.assertEqual(self.get("/api/materials?elements=Og")["total"], 0)

    def test_export_matches_search_under_same_filters(self):
        for query in ("elements=Sm", "grade=A&usable=true", "crystal_system=Cubic&sort=k1_desc",
                      "record_kind=structure_only", "q=Fe"):
            search = self.get(f"/api/materials?{query}&page_size=100")
            response = self.client.get(f"/api/materials/export.csv?{query}")
            rows = list(csv.DictReader(io.StringIO(response.text)))
            self.assertEqual(len(rows), search["total"], query)
            self.assertEqual([r["material_id"] for r in rows],
                             [item["_id"] for item in search["items"]], query)
            self.assertTrue(all(r["dataset"] == "SYNTHETIC DEMONSTRATION DATA" for r in rows))
            exported = self.get(f"/api/materials/export.json?{query}")
            self.assertTrue(exported["synthetic"])
            self.assertEqual(exported["total"], search["total"])

    def test_representative_k1_and_temperature_come_from_one_observation(self):
        for item in self.get("/api/materials?sort=k1_desc&page_size=10")["items"]:
            detail = self.get(f"/api/materials/{item['_id']}")
            match = [m for m in detail["measurements"]
                     if m["normalized_properties"]["k1_j_per_m3"] == item["k1"]
                     and m["normalized_properties"]["k1_temperature_k"] == item["temperature"]]
            self.assertTrue(match, item["_id"])

    def test_detail_has_every_field_the_frontend_reads(self):
        """Mirrors frontend/src/App.jsx MaterialDetail and CrystalViewer usage."""
        detail = self.get("/api/materials/comp-1")
        for key in ("_id", "formula", "rare_earths", "grade", "measurement_count",
                    "publication_count", "structure_count", "structure_id", "structures",
                    "measurements", "crystal_field_parameters"):
            self.assertIn(key, detail)
        ids = {s["_id"] for s in detail["structures"]}
        self.assertIn(detail["structure_id"], ids)
        for structure in detail["structures"]:
            for key in ("status", "database_source", "database_code", "source_warnings",
                        "sites", "expanded_sites"):
                self.assertIn(key, structure)
            self.assertEqual(set(structure["composition"]), {"canonical_formula", "structural_formula"})
            for key in ("crystal_system", "space_group_hm", "prototype_structure"):
                self.assertIn(key, structure["phase"])
            for key in ("a", "b", "c", "alpha", "beta", "gamma", "volume"):
                self.assertIsNotNone(structure["lattice"][key])
            for site in structure["sites"] + structure["expanded_sites"]:
                self.assertEqual(set(site), {"label", "element", "coords", "occupancy"})
                self.assertEqual(len(site["coords"]), 3)
        for m in detail["measurements"]:
            self.assertIn(m["structure_ref"]["structure_id"], ids)
            self.assertIn("value", m["raw_properties"]["k1"])
            self.assertTrue(set(m["normalized_properties"]) >=
                            {"k1_j_per_m3", "k1_temperature_k", "status"})
            self.assertTrue(m["publication"]["doi"].startswith("synthetic:publication:"))
            self.assertNotIn("synthetic", m["raw_properties"])
            self.assertEqual(m["quality"]["not_usable_reason_code"] is not None,
                             m["quality"]["assigned_grade"] == "Not usable")
        for record in detail["crystal_field_parameters"]:
            for key in ("_id", "reported_formula", "u_value", "point_group", "structure_id",
                        "link_status", "source_cif_id", "A_terms", "B_terms"):
                self.assertIn(key, record)

    def test_no_private_paths_or_real_doi_links(self):
        body = self.client.get("/api/materials/comp-1").text
        for forbidden in ("cif_path", "/Users/", "doi.org", "password"):
            self.assertNotIn(forbidden, body)

    def test_pending_submissions_stay_private(self):
        from app import repository
        from app.db import get_engine
        from app.filters import SearchFilters
        with get_engine().connect() as connection:
            transaction = connection.begin()
            try:
                before = repository.search(connection, SearchFilters(q="comp-1"))["items"][0]
                connection.execute(text("""
                    INSERT INTO Measurement (structure_id, publication_id, submitted_by, grade,
                      review_status, raw_properties, normalized_properties, synthetic)
                    SELECT s.structure_id, 1, 2, NULL, 'pending',
                      '{"k1": {"value": 99, "units": "MJ/m^3"}, "synthetic": true}', NULL, TRUE
                    FROM Structure s WHERE s.composition_id = 1 ORDER BY s.structure_id LIMIT 1
                """))
                after = repository.search(connection, SearchFilters(q="comp-1"))["items"][0]
                self.assertEqual(before["measurement_count"], after["measurement_count"])
                detail = repository.material_detail(connection, "comp-1")
                self.assertEqual(len(detail["measurements"]), before["measurement_count"])
            finally:
                transaction.rollback()

    def test_unknown_material(self):
        for material_id in ("comp-999999", "comp-0", "SYN-000001", "comp-1;DROP"):
            response = self.client.get(f"/api/materials/{material_id}")
            self.assertEqual(response.status_code, 404, material_id)


if __name__ == "__main__":
    unittest.main()
