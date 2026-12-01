"""Live checks for db/security/roles.sql: what each role can and cannot do.

This changes server-wide accounts and roles (redb_app, redb_reader,
redb_dev_*), so it runs only when REDB_TEST_DB_SECURITY=1, on a disposable
server such as the CI MySQL 8.4 service. It imports the seed into a temporary
*_demo database, applies roles.sql, gives three accounts random passwords, runs
allowed and forbidden statements as each one, then locks the accounts again
and drops the database. One test also runs the script as a temporary admin
that, like Cloud SQL's, has no privileges on the system schemas. Admin access comes from the mysql client's usual
option files, as in test_migrations.py.
"""

import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
MYSQL = os.environ.get("REDB_TEST_MYSQL", "mysql")
ENABLED = os.environ.get("REDB_TEST_DB_SECURITY") == "1"
ACCOUNTS = ("redb_app", "redb_reader", "redb_dev_jose")
DENIED = ("ERROR 1142", "ERROR 1044", "ERROR 1227", "ERROR 1410")


@unittest.skipUnless(ENABLED, "set REDB_TEST_DB_SECURITY=1 on a disposable MySQL server")
class DatabaseRoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = "security_" + uuid.uuid4().hex[:12] + "_demo"
        setup = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/setup_demo.py"),
                                "--mysql", MYSQL, "--database", cls.database],
                               cwd=ROOT, capture_output=True, text=True)
        if setup.returncode:
            raise RuntimeError("Demo setup failed: " + setup.stderr.strip())
        cls.admin((ROOT / "db/security/roles.sql").read_text(), database=cls.database)
        cls.option_dir = tempfile.TemporaryDirectory()
        cls.option_files = {}
        for account in ACCOUNTS:
            password = secrets.token_hex(16)
            cls.admin(f"ALTER USER '{account}'@'%' IDENTIFIED BY '{password}' ACCOUNT UNLOCK;")
            path = Path(cls.option_dir.name) / f"{account}.cnf"
            path.write_text(f"[client]\npassword={password}\n")
            path.chmod(0o600)
            cls.option_files[account] = path

    @classmethod
    def tearDownClass(cls):
        for account in ACCOUNTS:
            cls.admin(f"ALTER USER '{account}'@'%' ACCOUNT LOCK;", check=False)
        cls.admin(f"DROP DATABASE IF EXISTS `{cls.database}`;", check=False)
        cls.option_dir.cleanup()

    @classmethod
    def admin(cls, sql, database=None, check=True):
        command = [MYSQL, "--batch", "--skip-column-names"]
        if database:
            command.append(f"--database={database}")
        result = subprocess.run(command, input=sql, capture_output=True, text=True)
        if check and result.returncode:
            raise RuntimeError("Admin SQL failed: " + result.stderr.strip())
        return result

    def run_as(self, account, sql):
        # --defaults-extra-file must come first. --user on the command line
        # overrides the admin user from the client's option files.
        return subprocess.run(
            [MYSQL, f"--defaults-extra-file={self.option_files[account]}", f"--user={account}",
             "--batch", "--skip-column-names", f"--database={self.database}"],
            input=sql, capture_output=True, text=True)

    def assertAllowed(self, account, sql):
        result = self.run_as(account, sql)
        self.assertEqual(result.returncode, 0, f"{account} should run: {sql}\n{result.stderr}")
        return result.stdout.strip()

    def assertDenied(self, account, sql):
        result = self.run_as(account, sql)
        self.assertNotEqual(result.returncode, 0, f"{account} should be denied: {sql}")
        self.assertTrue(any(code in result.stderr for code in DENIED),
                        f"{account}: expected a privilege error for {sql}\n{result.stderr}")

    def test_script_runs_as_a_cloud_sql_like_admin(self):
        # Cloud SQL's admin role has no privileges on the protected system
        # schemas (mysql, sys, performance_schema), so the script must work
        # with rights on the application database alone. Mimic that admin:
        # account and role management plus full control of this one database.
        admin = "redb_test_admin_" + uuid.uuid4().hex[:8]
        password = secrets.token_hex(16)
        path = Path(self.option_dir.name) / f"{admin}.cnf"
        path.write_text(f"[client]\npassword={password}\n")
        path.chmod(0o600)
        self.admin(f"""
            CREATE USER '{admin}'@'%' IDENTIFIED BY '{password}';
            GRANT CREATE USER, CREATE ROLE, DROP ROLE, ROLE_ADMIN ON *.* TO '{admin}'@'%' WITH GRANT OPTION;
            GRANT ALL PRIVILEGES ON `{self.database}`.* TO '{admin}'@'%' WITH GRANT OPTION;
            GRANT INSERT, UPDATE, DELETE ON `{self.database}`.* TO 'redb_reader'@'%';
        """)
        try:
            result = subprocess.run(
                [MYSQL, f"--defaults-extra-file={path}", f"--user={admin}", "--batch",
                 f"--database={self.database}"],
                input=(ROOT / "db/security/roles.sql").read_text(), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            # The leftover direct grants are gone: the reader is read-only again.
            grants = self.admin("SHOW GRANTS FOR 'redb_reader'@'%';").stdout
            for privilege in ("INSERT", "UPDATE", "DELETE"):
                self.assertNotIn(privilege, grants)
            self.assertDenied("redb_reader", "DELETE FROM `Session`;")
        finally:
            self.admin(f"DROP USER IF EXISTS '{admin}'@'%';", check=False)

    def test_roles_are_active_at_login(self):
        expected = {"redb_app": "redb_app_runtime", "redb_reader": "redb_readonly",
                    "redb_dev_jose": "redb_developer"}
        for account, role in expected.items():
            self.assertEqual(self.assertAllowed(account, "SELECT CURRENT_ROLE();"), f"`{role}`@`%`")

    def test_runtime_can_do_exactly_what_the_api_needs(self):
        self.assertAllowed("redb_app", "SELECT COUNT(*) FROM Measurement; "
                                       "SELECT COUNT(*) FROM usable_magnetic_properties;")
        # Writes the API makes, rolled back so the database is unchanged.
        self.assertAllowed("redb_app", """
            START TRANSACTION;
            UPDATE `User` SET email = email WHERE user_id = 3;
            INSERT INTO `Session` (token_hash, user_id, expires_at)
              VALUES (REPEAT('a', 64), 3, NOW() + INTERVAL 1 HOUR);
            DELETE FROM `Session` WHERE token_hash = REPEAT('a', 64);
            UPDATE Measurement SET review_status = review_status WHERE measurement_id = 1;
            DELETE FROM Normalized_Property WHERE measurement_id = -1;
            INSERT INTO Audit_Snapshot (table_name, record_id, action, after_state)
              VALUES ('Measurement', 1, 'review', JSON_OBJECT());
            INSERT INTO Contact_Message (name, email, subject, body)
              VALUES ('Ada', 'ada@example.org', 'Hello', 'A question.');
            UPDATE Contact_Message SET status = 'handled', handled_by = 3,
              handled_at = NOW() WHERE email = 'ada@example.org';
            ROLLBACK;
        """)
        for sql in ("UPDATE Audit_Snapshot SET action = 'delete';",
                    "DELETE FROM Audit_Snapshot;",
                    "DELETE FROM `User` WHERE user_id = 5;",
                    "DELETE FROM Contact_Message;",
                    "UPDATE Publication SET title = 'x' WHERE publication_id = 1;",
                    "DELETE FROM Structure WHERE structure_id = 1;",
                    "CREATE TABLE runtime_scratch (id INT);",
                    "DROP TABLE Measurement;",
                    "SELECT user FROM mysql.user;"):
            self.assertDenied("redb_app", sql)

    def test_reader_is_read_only(self):
        self.assertAllowed("redb_reader", "SELECT COUNT(*) FROM benchmark_magnetic_properties; "
                                          "SHOW CREATE VIEW usable_magnetic_properties;")
        for sql in ("UPDATE Measurement SET grade = 'A' WHERE measurement_id = 1;",
                    "INSERT INTO Audit_Snapshot (table_name, record_id, action) "
                    "VALUES ('Measurement', 1, 'review');",
                    "DELETE FROM `Session`;"):
            self.assertDenied("redb_reader", sql)

    def test_developer_can_evolve_schema_but_not_drop_or_grant(self):
        try:
            self.assertAllowed("redb_dev_jose", "CREATE TABLE dev_scratch (id INT); "
                                                "ALTER TABLE dev_scratch ADD COLUMN v INT; "
                                                "INSERT INTO dev_scratch (id, v) SELECT 1, 2;")
            for sql in ("DROP TABLE dev_scratch;",
                        "GRANT SELECT ON Measurement TO 'redb_reader'@'%';",
                        "CREATE DATABASE dev_other_demo;",
                        "SELECT user FROM mysql.user;"):
                self.assertDenied("redb_dev_jose", sql)
        finally:
            self.admin("DROP TABLE IF EXISTS dev_scratch;", database=self.database, check=False)


if __name__ == "__main__":
    unittest.main()
