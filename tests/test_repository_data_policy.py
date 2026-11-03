import importlib.util
from pathlib import Path
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_repository_data.py"
spec = importlib.util.spec_from_file_location("data_policy", SCRIPT)
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


class RepositoryDataPolicyTests(unittest.TestCase):
    def test_rejects_original_paths_even_without_notices(self):
        for path in ("data/materials.txt", "db/mysql/02_seed_staging.sql", "milestone2.sql",
                     "docs/milestone2/database_snapshot.json", ".local/catalog.json"):
            self.assertTrue(policy.inspect_file(path, b"{}"), path)

    def test_rejects_renamed_dataset_formats_and_binaries(self):
        for path in ("copy.cif", "copy.csv", "report.pdf", "screenshot.png", "export.zip"):
            self.assertTrue(policy.inspect_file(path, b"fixture"), path)
        self.assertTrue(policy.inspect_file("renamed.txt", b"header\0payload"))

    def test_rejects_vendor_notices_even_in_renamed_text(self):
        notice = b"This copy of Pear" + b"son's Crystal Data is licensed to: Example"
        self.assertTrue(policy.inspect_file("renamed.txt", notice))
        vendor_id = b"icsd_" + b"123456"
        self.assertTrue(policy.inspect_file("notes.md", vendor_id))

    def test_rejects_literal_sql_outside_approved_seed(self):
        self.assertTrue(policy.inspect_file("copy.sql", b"INSERT INTO records (id) VALUES (1);"))
        self.assertTrue(policy.inspect_file("copy.sql", b"LOAD DATA INFILE 'records';"))

    def test_rejects_nested_scientific_json_records(self):
        content = b'{"payload":[{"canonical_formula":"Example","raw_properties":{}}]}'
        self.assertTrue(policy.inspect_file("renamed.json", content))

    def test_allows_configuration_schema_and_source_code(self):
        self.assertFalse(policy.inspect_file("frontend/package.json", b'{"name":"demo","scripts":{}}'))
        self.assertFalse(policy.inspect_file("db/mysql/01_schema.sql", b"CREATE TABLE records (id INT PRIMARY KEY);"))
        self.assertFalse(policy.inspect_file("backend/app.py", b"def demo():\n    return {'synthetic': True}\n"))


if __name__ == "__main__":
    unittest.main()
