"""Offline tests for submission validation and normalization (#9)."""

import unittest
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import load_settings
from app.main import create_app
from app.measurements import build_raw, k1_si, normalize
from app.routers.submissions import K1, SubmissionCreate, SubmissionUpdate

# Seed structure SYN-000001 and its measurement 1 (db/demo/synthetic_demo.sql).
STRUCTURE_1 = {"structure_id": 1, "source_code": "SYN-000001", "canonical_formula": "BFeSc",
               "a": 7.55238, "b": 9.768949, "c": 5.349028, "alpha": 78.0, "beta": 83.0,
               "gamma": 97.0, "Z": 1}
SEED_NORMALIZED_1 = {"k1_J_m3": 6520664.0, "synthetic": True, "k1_abs_J_m3": 6520664.0,
                     "k1_temperature_K": 101.0, "k1_energy_J_per_fu": 2.469464900748088e-21,
                     "k1_volume_per_fu_A3": 378.713717}


class NormalizationTests(unittest.TestCase):
    def test_unit_conversion(self):
        self.assertEqual(k1_si(4.25, "MJ/m^3"), 4_250_000.0)
        self.assertEqual(k1_si(-1500, "kJ/m^3"), -1_500_000.0)
        self.assertEqual(k1_si(7, "J/m^3"), 7.0)
        self.assertEqual(k1_si(5, "erg/cm^3"), 0.5)

    def test_matches_the_seed_generator(self):
        raw = build_raw(STRUCTURE_1, {"value": 6.520664, "units": "MJ/m^3", "temperature_K": 101.0},
                        None, False)
        self.assertEqual(normalize(raw, STRUCTURE_1), SEED_NORMALIZED_1)
        self.assertTrue(raw["synthetic"])
        self.assertEqual(raw["dataset"], "synthetic-demo-submission")
        self.assertNotIn("curie_temperature", raw)

    def test_missing_geometry_leaves_volume_values_absent(self):
        structure = {**STRUCTURE_1, "Z": None}
        raw = build_raw(structure, {"value": 1.0, "units": "MJ/m^3", "temperature_K": 300},
                        {"value": 500}, True)
        normalized = normalize(raw, structure)
        self.assertEqual(set(normalized), {"synthetic", "k1_J_m3", "k1_abs_J_m3", "k1_temperature_K"})
        self.assertEqual(raw["curie_temperature"], {"value": 500, "units": "K"})


class ModelTests(unittest.TestCase):
    def test_k1_bounds(self):
        K1(value=-2, units="MJ/m^3", temperature_K=4.2)
        for bad in ({"value": 1001, "units": "MJ/m^3", "temperature_K": 300},
                    {"value": float("nan"), "units": "MJ/m^3", "temperature_K": 300},
                    {"value": 1, "units": "MJ/m^3", "temperature_K": -1},
                    {"value": 1, "units": "T", "temperature_K": 300}):
            with self.assertRaises(ValidationError, msg=bad):
                K1(**bad)

    def test_review_fields_are_not_accepted(self):
        base = {"structure_id": "SYN-000001", "publication": "synthetic:publication:000001",
                "k1": {"value": 1, "units": "MJ/m^3", "temperature_K": 300}}
        SubmissionCreate(**base)
        for extra in ({"grade": "A"}, {"review_status": "approved"}, {"submitted_by": 2},
                      {"structure_id": "ICSD-1"}, {"publication": "10.1000/xyz"}):
            with self.assertRaises(ValidationError, msg=extra):
                SubmissionCreate(**{**base, **extra})

    def test_partial_update_rules(self):
        self.assertEqual(SubmissionUpdate(experimental=True).model_fields_set, {"experimental"})
        self.assertIsNone(SubmissionUpdate(curie_temperature=None).curie_temperature)
        for bad in ({}, {"k1": None}, {"structure_id": None}, {"grade": "A"}):
            with self.assertRaises(ValidationError, msg=bad):
                SubmissionUpdate(**bad)


class RouteGuardTests(unittest.TestCase):
    def test_anonymous_requests_are_rejected_before_database(self):
        settings = replace(load_settings(), static_dir=Path("/nonexistent"))
        with TestClient(create_app(settings, connect=False), base_url="https://testserver") as c:
            self.assertEqual(c.get("/api/submissions").status_code, 401)
            self.assertEqual(c.post("/api/submissions", json={}).status_code, 401)
            self.assertEqual(c.delete("/api/submissions/meas-1").status_code, 401)


if __name__ == "__main__":
    unittest.main()
