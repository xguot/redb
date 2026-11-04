"""Migration runner, backfill, and manifest verification checks.

The runner and verification scripts are exercised end to end through a fake
mysql client that records statements and state on disk. Real database
integration tests run only when a reachable mysql client and server are
configured through REDB_TEST_MYSQL.
"""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run_migrations = load_module("run_migrations", SCRIPTS / "run_migrations.py")
verify_manifest = load_module("verify_manifest_sql", SCRIPTS / "verify_manifest_sql.py")
backfill = load_module("backfill_app_lookups", SCRIPTS / "backfill_app_lookups.py")
demo = backfill.load_generator()

FAKE_CLIENT = r'''#!/usr/bin/env python3
"""Fake mysql client for migration tests, driven by environment variables."""
import json
import os
import re
import sys

STATE = os.environ["FAKE_STATE"]
LOG = os.environ["FAKE_LOG"]
sql = sys.stdin.read()


def load_state():
    if os.path.exists(STATE) and os.path.getsize(STATE):
        return json.load(open(STATE))
    return []


def save_state(state):
    json.dump(state, open(STATE, "w"))


if "SELECT VERSION()" in sql:
    print(os.environ.get("FAKE_VERSION", "10.4.28-MariaDB"))
elif "FROM `schema_migrations`" in sql:
    for version, name, checksum in load_state():
        print(f"{version}\t{name}\t{checksum}")
elif "CREATE TABLE IF NOT EXISTS `schema_migrations`" in sql:
    pass
elif "INSERT INTO `schema_migrations`" in sql:
    match = re.search(r"VALUES \((\d+), '([^']+)', '([0-9a-f]{64})'\)", sql)
    state = load_state()
    state.append([int(match.group(1)), match.group(2), match.group(3)])
    save_state(state)
elif "SELECT COUNT(*) FROM `" in sql:
    match = re.search(r"FROM `([^`]+)`", sql)
    counts = json.loads(os.environ.get("FAKE_COUNTS", "{}"))
    print(counts.get(match.group(1), 0))
else:
    with open(LOG, "a") as handle:
        handle.write(sql + "\n---\n")

if "FAIL_NOW" in sql:
    sys.stderr.write("forced failure")
    sys.exit(3)
'''


class ScriptCase(unittest.TestCase):
    """Shared fake-client fixture for subprocess-level script tests."""

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = Path(tempfile.mkdtemp(prefix="redb_tests_"))
        cls.fake_mysql = cls.tmpdir / "fake_mysql"
        cls.fake_mysql.write_text(FAKE_CLIENT)
        cls.fake_mysql.chmod(0o755)
        cls.state_path = cls.tmpdir / "state.json"
        cls.log_path = cls.tmpdir / "applied.log"

    def fresh_state(self):
        self.state_path.write_text("")
        self.log_path.write_text("")

    def run_script(self, script, *args, env_extra=None):
        env = dict(os.environ)
        env.update(
            {
                "FAKE_STATE": str(self.state_path),
                "FAKE_LOG": str(self.log_path),
            }
        )
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, "-B", str(script), *args],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )

    def state_rows(self):
        if not self.state_path.exists() or not self.state_path.stat().st_size:
            return []
        return json.loads(self.state_path.read_text())

    def migration_dir(self, files):
        directory = self.tmpdir / "migrations"
        if directory.exists():
            for child in directory.iterdir():
                child.unlink()
        else:
            directory.mkdir()
        for name, content in files.items():
            (directory / name).write_text(content)
        return directory


class MigrationLoaderTests(unittest.TestCase):
    def test_load_migrations_orders_and_ignores_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "0002_b.sql").write_text("two")
            (directory / "0001_a.sql").write_text("one")
            (directory / "notes.md").write_text("ignored")
            migrations = run_migrations.load_migrations(directory)
        self.assertEqual([version for version, *_ in migrations], [1, 2])
        self.assertEqual([name for _, name, *_ in migrations], ["a", "b"])
        for version, name, path, checksum in migrations:
            self.assertEqual(len(checksum), 64)

    def test_load_migrations_rejects_duplicate_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "0001_a.sql").write_text("one")
            (directory / "0001_z.sql").write_text("other")
            with self.assertRaises(ValueError):
                run_migrations.load_migrations(directory)

    def test_check_additive_rejects_forbidden_statements(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "0001_drop.sql").write_text("CREATE TABLE t (id INT);\nDROP TABLE t;")
            migrations = run_migrations.load_migrations(directory)
            with self.assertRaises(ValueError):
                run_migrations.check_additive(migrations)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "0002_safe.sql").write_text(
                "-- DROP TABLE mention inside a comment\nCREATE TABLE t (id INT);"
            )
            migrations = run_migrations.load_migrations(directory)
            run_migrations.check_additive(migrations)

    def test_plan_migrations_detects_drift(self):
        path = Path("0001_a.sql")
        checksum = "a" * 64
        pending, drift = run_migrations.plan_migrations(
            {1: ("a", checksum)}, [(1, "a", path, "b" * 64), (2, "b", path, checksum)]
        )
        self.assertEqual(len(drift), 1)
        self.assertEqual([version for version, *_ in pending], [2])


class RunnerFakeClientTests(ScriptCase):
    def test_apply_failure_stops_without_recording(self):
        directory = self.migration_dir(
            {
                "0001_ok.sql": "CREATE TABLE `a` (id INT);",
                "0002_bad.sql": "CREATE TABLE `b` (id INT);\nFAIL_NOW\n",
                "0003_later.sql": "CREATE TABLE `c` (id INT);",
            }
        )
        self.fresh_state()
        result = self.run_script(
            SCRIPTS / "run_migrations.py",
            "--mysql", str(self.fake_mysql),
            "--database", "demo_db_demo",
            "--migrations-dir", str(directory),
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual([row[0] for row in self.state_rows()], [1])
        applied = self.log_path.read_text()
        self.assertIn("CREATE TABLE `a`", applied)
        self.assertNotIn("CREATE TABLE `c`", applied)

    def test_apply_resumes_and_records_in_order(self):
        directory = self.migration_dir(
            {
                "0001_ok.sql": "CREATE TABLE `a` (id INT);",
                "0002_bad.sql": "CREATE TABLE `b` (id INT);\nFAIL_NOW\n",
                "0003_later.sql": "CREATE TABLE `c` (id INT);",
            }
        )
        self.fresh_state()
        self.run_script(
            SCRIPTS / "run_migrations.py",
            "--mysql", str(self.fake_mysql),
            "--database", "demo_db_demo",
            "--migrations-dir", str(directory),
        )
        (directory / "0002_bad.sql").write_text("CREATE TABLE `b` (id INT);")
        result = self.run_script(
            SCRIPTS / "run_migrations.py",
            "--mysql", str(self.fake_mysql),
            "--database", "demo_db_demo",
            "--migrations-dir", str(directory),
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual([row[0] for row in self.state_rows()], [1, 2, 3])

    def test_check_reports_pending_then_ok(self):
        directory = self.migration_dir({"0001_ok.sql": "CREATE TABLE `a` (id INT);"})
        self.fresh_state()
        result = self.run_script(
            SCRIPTS / "run_migrations.py",
            "--mysql", str(self.fake_mysql),
            "--database", "demo_db_demo",
            "--migrations-dir", str(directory),
            "--check",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("pending: 0001_ok", result.stdout)
        self.assertEqual(self.state_rows(), [])
        self.run_script(
            SCRIPTS / "run_migrations.py",
            "--mysql", str(self.fake_mysql),
            "--database", "demo_db_demo",
            "--migrations-dir", str(directory),
        )
        result = self.run_script(
            SCRIPTS / "run_migrations.py",
            "--mysql", str(self.fake_mysql),
            "--database", "demo_db_demo",
            "--migrations-dir", str(directory),
            "--check",
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("OK: all migrations applied", result.stdout)

    def test_drift_refuses_to_run(self):
        directory = self.migration_dir({"0001_ok.sql": "CREATE TABLE `a` (id INT);"})
        self.fresh_state()
        self.run_script(
            SCRIPTS / "run_migrations.py",
            "--mysql", str(self.fake_mysql),
            "--database", "demo_db_demo",
            "--migrations-dir", str(directory),
        )
        (directory / "0001_ok.sql").write_text("CREATE TABLE `a` (id BIGINT);")
        result = self.run_script(
            SCRIPTS / "run_migrations.py",
            "--mysql", str(self.fake_mysql),
            "--database", "demo_db_demo",
            "--migrations-dir", str(directory),
            "--check",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("drift", result.stdout)


class ManifestVerifyFakeClientTests(ScriptCase):
    def setUp(self):
        self.fresh_state()
        manifest = json.loads(
            (ROOT / "db/demo/synthetic_demo.json").read_text()
        )
        self.base_counts = manifest["table_counts"]

    def run_verify(self, counts):
        env_extra = {"FAKE_COUNTS": json.dumps(counts)}
        return self.run_script(
            SCRIPTS / "verify_manifest_sql.py",
            "--mysql", str(self.fake_mysql),
            "--database", "rareeart_demo",
            env_extra=env_extra,
        )

    def test_all_counts_match(self):
        result = self.run_verify(self.base_counts)
        self.assertEqual(result.returncode, 0)
        self.assertIn("All manifest table counts match.", result.stdout)

    def test_mismatch_fails(self):
        changed = dict(self.base_counts)
        changed["Measurement"] = changed["Measurement"] + 1000
        result = self.run_verify(changed)
        self.assertEqual(result.returncode, 1)
        self.assertIn("MISMATCH", result.stdout)


class BackfillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables, cls.summary = demo.build_dataset(50, 200, 30, 4750)

    def test_formula_parser_round_trips(self):
        rows = backfill.records(self.tables, "Structure")
        for row in rows:
            pairs = backfill.parse_formula(row["canonical_formula"])
            rebuilt = "".join(
                symbol + (str(count) if count != 1 else "")
                for symbol, count in pairs
            )
            self.assertEqual(rebuilt, row["canonical_formula"])

    def test_composition_rows_cover_distinct_formulas(self):
        formulas = {row["canonical_formula"] for row in backfill.records(self.tables, "Structure")}
        parts = backfill.render_compositions(demo, self.tables)
        self.assertIn("INSERT IGNORE INTO `Composition`", parts[0])
        element_statements = [p for p in parts if "Composition_Element" in p]
        self.assertEqual(len(element_statements), len(formulas))
        for statement in element_statements:
            self.assertIn("SELECT c.`composition_id`", statement)

    def test_normalized_property_rows_match_json(self):
        normalized_rows = [
            row for row in backfill.records(self.tables, "Measurement")
            if row["normalized_properties"] is not None
        ]
        parts = backfill.render_normalized_properties(demo, self.tables)
        text = "\n".join(parts)
        total = sum(part.count("),\n(") + 1 for part in parts)
        self.assertEqual(total, 5 * len(normalized_rows))
        for name, unit in backfill.NORMALIZED_UNITS:
            self.assertIn(name, text)
            self.assertIn(unit, text)

    def test_full_backfill_matches_manifest(self):
        manifest = json.loads((ROOT / "db/demo/synthetic_demo.json").read_text())
        tables = backfill.verify_determinism(demo, manifest)
        sql = backfill.render_backfill(demo, manifest, tables)
        self.assertIn("INSERT IGNORE INTO `Composition`", sql)
        self.assertIn("INSERT IGNORE INTO `Composition_Element`", sql)
        self.assertIn("INSERT IGNORE INTO `Normalized_Property`", sql)
        self.assertIn(manifest["sql_sha256"], sql)


def client_reachable(mysql):
    try:
        result = subprocess.run(
            [mysql, "--batch", "--skip-column-names", "-e", "SELECT 1"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False


MYSQL = os.environ.get(
    "REDB_TEST_MYSQL", "/Applications/XAMPP/xamppfiles/bin/mysql"
)


@unittest.skipUnless(
    os.environ.get("REDB_TEST_MYSQL") or client_reachable(MYSQL),
    "no reachable mysql client; set REDB_TEST_MYSQL to enable live tests",
)
class LiveDatabaseTests(unittest.TestCase):
    """Full seed import, migration, verification, and backfill on a live server."""

    @classmethod
    def setUpClass(cls):
        cls.database = "migrations_test_demo"
        command = [MYSQL, "--batch", "--skip-column-names"]
        subprocess.run(
            command + ["-e", f"DROP DATABASE IF EXISTS `{cls.database}`;"],
            capture_output=True,
            text=True,
            check=True,
        )
        seed = (ROOT / "db/demo/synthetic_demo.sql").read_text().replace(
            "rareeart_demo", cls.database
        )
        subprocess.run(command, input=seed, capture_output=True, text=True, check=True)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(
            [MYSQL, "--batch", "--skip-column-names",
             "-e", f"DROP DATABASE IF EXISTS `{cls.database}`;"],
            capture_output=True,
            text=True,
        )

    def run_script(self, script, *args):
        return subprocess.run(
            [sys.executable, "-B", str(script), "--mysql", MYSQL,
             "--database", self.database, *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

    def test_seed_migrations_backfill_and_manifest(self):
        result = self.run_script(SCRIPTS / "run_migrations.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("applied 8 migration(s)", result.stdout)
        result = self.run_script(SCRIPTS / "run_migrations.py", "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_script(SCRIPTS / "verify_manifest_sql.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_script(SCRIPTS / "backfill_app_lookups.py", "--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_script(SCRIPTS / "verify_manifest_sql.py")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
