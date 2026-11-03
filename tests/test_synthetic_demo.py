"""Independent relational, geometry, provenance, and regeneration checks."""

from collections import Counter
import importlib.util
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build_synthetic_demo.py"
spec = importlib.util.spec_from_file_location("synthetic_demo", SCRIPT)
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def records(tables, name):
    columns, rows = tables[name]
    return [dict(zip(columns, row)) for row in rows]


class SyntheticDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables, cls.summary = demo.build_dataset(50, 200, 30, 4750)

    def test_generation_needs_no_source_data_or_file_access(self):
        with patch("builtins.open", side_effect=AssertionError("Unexpected source read")), \
             patch.object(Path, "open", side_effect=AssertionError("Unexpected source read")):
            tables, _ = demo.build_dataset(7, 12, 5, 11)
        for row in records(tables, "Structure"):
            self.assertEqual(row["source_database"], "SYNTHETIC")
            self.assertTrue(row["source_code"].startswith("SYN-"))
            self.assertIsNone(row["cif_path"])
        self.assertTrue(all(row["database_code_PCD"] is None for row in records(tables, "cif_metadata")))
        self.assertTrue(all(row["doi"].startswith("synthetic:") for row in records(tables, "Publication")))
        self.assertTrue(all(row["password_hash"].startswith("!DISABLED_") for row in records(tables, "User")))

    def test_schema_shape_and_demo_scenarios(self):
        self.assertEqual(len(self.tables), 19)
        self.assertEqual(self.summary["table_counts"]["Structure"], 50)
        self.assertEqual(self.summary["table_counts"]["Measurement"], 200)
        self.assertEqual(len(self.summary["crystal_system_counts"]), 7)
        self.assertGreater(self.summary["structure_only_compositions"], 0)
        self.assertGreater(self.summary["normalized_measurements"], 0)
        self.assertLess(self.summary["normalized_measurements"], 200)
        self.assertEqual(set(self.summary["grade_counts"]), {"A", "B", "C", "Not usable"})
        self.assertTrue(all(count > 0 for count in self.summary["table_counts"].values()))
        self.assertEqual({row["submitted_by"] for row in records(self.tables, "Measurement")}, {1, 3, 4})

    def test_symmetry_groups_are_closed_and_preserve_cell_metric(self):
        def product(left, right):
            return tuple(tuple(sum(left[i][k] * right[k][j] for k in range(3))
                               for j in range(3)) for i in range(3))

        by_number = {group[0]: group[-1] for group in demo.GROUPS}
        for operations in by_number.values():
            members = set(operations)
            self.assertEqual(len(members), len(operations))
            self.assertIn(demo.IDENTITY, members)
            for left in operations:
                for right in operations:
                    self.assertIn(product(left, right), members)
        for crystal in records(self.tables, "Structure"):
            a, b, c = (crystal[key] for key in ("a", "b", "c"))
            ca, cb, cg = (math.cos(math.radians(crystal[key])) for key in ("alpha", "beta", "gamma"))
            metric = ((a*a, a*b*cg, a*c*cb), (a*b*cg, b*b, b*c*ca), (a*c*cb, b*c*ca, c*c))
            for operation in by_number[crystal["space_group_it_number"]]:
                for i in range(3):
                    for j in range(3):
                        transformed = sum(operation[k][i] * metric[k][l] * operation[l][j]
                                          for k in range(3) for l in range(3))
                        self.assertAlmostEqual(transformed, metric[i][j], places=7)

    def test_geometry_has_distinct_full_orbits_and_consistent_formula_units(self):
        by_number = {group[0]: group[-1] for group in demo.GROUPS}
        all_atoms = records(self.tables, "atom_site_data")
        for crystal in records(self.tables, "Structure"):
            operations = by_number[crystal["space_group_it_number"]]
            occupied = set()
            composition = Counter()
            for site in (row for row in all_atoms if row["cif_id"] == crystal["cif_id"]):
                position = tuple(site[key] for key in ("atom_site_fract_x", "atom_site_fract_y", "atom_site_fract_z"))
                orbit = {tuple(round(sum(row[j] * position[j] for j in range(3)) % 1, 7)
                               for row in operation) for operation in operations}
                self.assertEqual(len(orbit), site["atom_site_symmetry_multiplicity"])
                self.assertFalse(orbit.intersection(occupied))
                occupied.update(orbit)
                composition[site["atom_site_type_symbol"]] += len(orbit)
            parsed = {symbol: int(count or 1) * crystal["Z"]
                      for symbol, count in re.findall(r"([A-Z][a-z]?)(\d*)", crystal["canonical_formula"])}
            self.assertEqual(dict(composition), parsed)

    def test_integrity_checker_rejects_broken_references(self):
        tables, _ = demo.build_dataset(7, 12, 5, 11)
        columns, rows = tables["Measurement"]
        changed = list(rows[0])
        changed[columns.index("structure_id")] = 99999
        rows[0] = tuple(changed)
        with self.assertRaisesRegex(ValueError, "Broken Measurement.structure_id"):
            demo.validate_dataset(tables)

    def test_numeric_output_tolerates_last_bit_geometry_variation(self):
        original_volume = demo.volume
        for direction in (math.inf, -math.inf):
            with patch.object(demo, "volume", side_effect=lambda cell: math.nextafter(original_volume(cell), direction)):
                perturbed, summary = demo.build_dataset(50, 200, 30, 4750)
            self.assertEqual(perturbed, self.tables)
            self.assertEqual(summary, self.summary)

    def test_output_is_reproducible_and_check_does_not_overwrite(self):
        with tempfile.TemporaryDirectory(prefix="redb-synthetic-test-") as directory:
            output = Path(directory) / "synthetic.sql"
            command = [sys.executable, "-B", str(SCRIPT), "--structures", "7", "--measurements", "12",
                       "--publications", "5", "--database", "fixture_demo", "--output", str(output)]
            subprocess.run(command, check=True, capture_output=True)
            first = output.read_bytes()
            first_manifest = output.with_suffix(".json").read_bytes()
            subprocess.run(command, check=True, capture_output=True)
            self.assertEqual(first, output.read_bytes())
            self.assertEqual(first_manifest, output.with_suffix(".json").read_bytes())
            subprocess.run([*command, "--check"], check=True, capture_output=True)
            manifest = json.loads(first_manifest)
            self.assertEqual(manifest["sql_bytes"], len(first))
            output.write_bytes(first + b"-- tampered\n")
            result = subprocess.run([*command, "--check"], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output.read_bytes(), first + b"-- tampered\n")

    def test_real_database_name_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Demo database names"):
            demo.render_sql(self.tables, demo.SCHEMA.read_text(), "rareeart_project", 4750)


if __name__ == "__main__":
    unittest.main()
