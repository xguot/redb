"""Offline API tests: no database required."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import load_settings
from app.crystal import cell_volume, crystal_system, crystal_system_sql, expand_sites, parse_operation
from app.filters import SearchFilters, where_clause
from app.main import create_app


def client(static_dir=None, **overrides):
    settings = replace(load_settings(), static_dir=Path(static_dir or "/nonexistent"), **overrides)
    return TestClient(create_app(settings, connect=False))


class CrystalTests(unittest.TestCase):
    def test_crystal_system_ranges_match_sql(self):
        expectations = {1: "Triclinic", 2: "Triclinic", 3: "Monoclinic", 15: "Monoclinic",
                        16: "Orthorhombic", 74: "Orthorhombic", 75: "Tetragonal",
                        142: "Tetragonal", 143: "Trigonal", 167: "Trigonal", 168: "Hexagonal",
                        194: "Hexagonal", 195: "Cubic", 230: "Cubic", 0: None, 231: None, None: None}
        for number, name in expectations.items():
            self.assertEqual(crystal_system(number), name, number)
        sql = crystal_system_sql("n")
        self.assertIn("WHEN n BETWEEN 195 AND 230 THEN 'Cubic'", sql)

    def test_parse_operation_handles_translations_and_mixed_terms(self):
        rows = parse_operation("x-y, -x, z+1/2")
        self.assertEqual(rows, [((1.0, -1.0, 0.0), 0.0), ((-1.0, 0.0, 0.0), 0.0),
                                ((0.0, 0.0, 1.0), 0.5)])
        for bad in ("x,y", "x,y,q", "x,,z", "x*2,y,z"):
            with self.assertRaises(ValueError, msg=bad):
                parse_operation(bad)

    def test_expand_sites_wraps_and_deduplicates(self):
        site = {"label": "Gd1", "element": "Gd", "coords": [0.25, 0.0, 0.0], "occupancy": 1.0}
        expanded = expand_sites([site], ["x,y,z", "-x,-y,z", "x+1,y,z"])
        self.assertEqual([s["coords"] for s in expanded], [[0.25, 0.0, 0.0], [0.75, 0.0, 0.0]])
        origin = {"label": "Fe1", "element": "Fe", "coords": [0.0, 0.0, 0.0], "occupancy": 1.0}
        self.assertEqual(len(expand_sites([origin], ["x,y,z", "-x,-y,-z"])), 1)
        self.assertEqual(len(expand_sites([origin], [])), 1)

    def test_cell_volume(self):
        self.assertAlmostEqual(cell_volume(2, 3, 4, 90, 90, 90), 24.0)
        self.assertAlmostEqual(cell_volume(1, 1, 1, 90, 90, 120), 0.866025, places=6)
        self.assertIsNone(cell_volume(None, 1, 1, 90, 90, 90))


class FilterTests(unittest.TestCase):
    def test_frontend_query_string_parses(self):
        f = SearchFilters(q=" Nd2 ", elements="Fe,Sm,Fe", element_mode="exact", crystal_system="",
                          grade="Not usable", record_kind="", source="SYNTHETIC",
                          usable="true", sort="k1_desc", page="2", page_size="12")
        self.assertEqual(f.q, "Nd2")
        self.assertEqual(f.elements, ["Fe", "Sm"])
        self.assertIsNone(f.crystal_system)
        self.assertTrue(f.usable)
        self.assertEqual(f.page, 2)

    def test_space_group_and_k1_thresholds_parse(self):
        f = SearchFilters(space_group="194", k1_min="-1e6", k1_max="5e6")
        self.assertEqual((f.space_group, f.k1_min, f.k1_max), (194, -1e6, 5e6))
        blank = SearchFilters(space_group="", k1_min="", k1_max="")
        self.assertEqual((blank.space_group, blank.k1_min, blank.k1_max), (None, None, None))
        sql, params = where_clause(f)
        self.assertIn("space_group_number = :space_group", sql)
        self.assertIn("k1 >= :k1_min", sql)
        self.assertIn("k1 <= :k1_max", sql)
        self.assertEqual((params["space_group"], params["k1_min"], params["k1_max"]),
                         (194, -1e6, 5e6))
        self.assertNotIn("k1", where_clause(SearchFilters())[0])

    def test_invalid_values_are_rejected(self):
        for bad in ({"elements": "Xx"}, {"page_size": 101}, {"page": 0}, {"sort": "price"},
                    {"source": "ICSD"}, {"grade": "D"}, {"crystal_system": "Rhombic"},
                    {"space_group": 0}, {"space_group": 231}, {"space_group": "P1"},
                    {"k1_min": "abc"}, {"k1_min": "nan"}, {"k1_max": "inf"},
                    {"k1_min": 2, "k1_max": 1}):
            with self.assertRaises(ValidationError, msg=bad):
                SearchFilters(**bad)

    def test_user_input_is_bound_not_formatted(self):
        hostile = "x' OR 1=1 -- %_"
        sql, params = where_clause(SearchFilters(q=hostile, elements="Fe,Sm"))
        self.assertNotIn(hostile, sql)
        self.assertNotIn("Fe", sql)
        self.assertEqual(params["q_exact"], hostile)
        self.assertEqual(params["q_like"], "%x' OR 1=1 -- \\%\\_%")
        self.assertEqual((params["el0"], params["el1"], params["el_count"]), ("Fe", "Sm", 2))


class AppTests(unittest.TestCase):
    def test_liveness_needs_no_database(self):
        self.assertEqual(client().get("/api/health/live").json(), {"status": "ok"})

    def test_errors_are_detail_strings(self):
        c = client()
        response = c.get("/api/materials?elements=Fe,Xx&page_size=0")
        self.assertEqual(response.status_code, 422)
        self.assertIsInstance(response.json()["detail"], str)
        self.assertIn("Xx", response.json()["detail"])
        response = c.get("/api/materials?k1_min=5&k1_max=1")
        self.assertEqual(response.status_code, 422)
        self.assertIn("k1_min must not be greater than k1_max", response.json()["detail"])
        response = c.get("/api/unknown")
        self.assertEqual((response.status_code, response.json()), (404, {"detail": "Not found"}))

    def test_readiness_reports_unreachable_database_without_secrets(self):
        settings = replace(load_settings(), static_dir=Path("/nonexistent"), db_host="127.0.0.1",
                           db_port=9, db_password="do-not-leak", db_socket=None)
        with TestClient(create_app(settings)) as c:
            response = c.get("/api/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertIn("database unreachable", response.json()["detail"])
        self.assertNotIn("do-not-leak", response.text)

    def test_frontend_build_served_with_spa_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            dist = Path(directory)
            (dist / "assets").mkdir()
            (dist / "index.html").write_text("<html>app</html>")
            (dist / "assets" / "app.js").write_text("console.log(1)")
            c = client(dist)
            self.assertEqual(c.get("/").text, "<html>app</html>")
            self.assertEqual(c.get("/assets/app.js").text, "console.log(1)")
            self.assertEqual(c.get("/materials?elements=Sm").text, "<html>app</html>")
            self.assertEqual(c.get("/../../etc/passwd").text, "<html>app</html>")
            self.assertEqual(c.get("/api/nope").status_code, 404)
            self.assertEqual(c.get("/openapi.json").status_code, 200)

    def test_non_demo_database_name_is_refused(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"DB_NAME": "rareeart_project"}):
            with self.assertRaises(ValueError):
                load_settings()


if __name__ == "__main__":
    unittest.main()
