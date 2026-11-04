#!/usr/bin/env python3
"""Apply versioned SQL migrations to the demo database.

Migration files live in db/migrations with names like 0001_name.sql. The
runner creates a schema_migrations tracking table, records each applied file
with its SHA-256 checksum, applies pending files in ascending order, and
refuses to run when a recorded file changed after being applied. Migration
files must be additive: DROP, TRUNCATE, and RENAME statements are rejected.

The database must already exist with the synthetic seed imported. Use --check
to report pending or drifted migrations without applying anything. Supply
credentials through the mysql client environment, such as MYSQL_PWD.
"""

import argparse
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mysql_client import build_command, query_rows, run_sql

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MIGRATIONS_DIR = ROOT / "db/migrations"
FILENAME = re.compile(r"^(\d{3,4})_([a-z0-9_]+)\.sql$")
FORBIDDEN = re.compile(r"^\s*(DROP|TRUNCATE|RENAME)\b", re.IGNORECASE)

TRACKING_DDL = (
    "CREATE TABLE IF NOT EXISTS `schema_migrations` ("
    "`version` INT NOT NULL,"
    "`name` VARCHAR(255) NOT NULL,"
    "`checksum` CHAR(64) NOT NULL,"
    "`applied_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,"
    "PRIMARY KEY (`version`)"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;"
)


def load_migrations(directory):
    """Return ordered (version, name, path, checksum) tuples from a directory."""
    found = {}
    for path in sorted(directory.iterdir()):
        match = FILENAME.match(path.name)
        if not match and path.suffix == '.sql':
            raise ValueError(f"Invalid migration filename: {path.name}")
        if not match:
            continue
        version = int(match.group(1))
        if version in found:
            raise ValueError(f"Duplicate migration version {version:04d}")
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        found[version] = (match.group(2), path, checksum)
    if sorted(found) != list(range(1, len(found) + 1)):
        raise ValueError("Migration versions must be contiguous starting at 1")
    return [(version, *found[version]) for version in sorted(found)]


def check_additive(migrations):
    """Reject migration files that would drop, truncate, or rename data."""
    for version, name, path, checksum in migrations:
        for line_number, line in enumerate(path.read_text().splitlines(), 1):
            if line.lstrip().startswith("--"):
                continue
            if FORBIDDEN.match(line):
                raise ValueError(
                    f"{path.name}:{line_number} uses a forbidden statement; "
                    "migrations must be additive"
                )


def ensure_tracking_table(command):
    """Create the schema_migrations tracking table when it is missing."""
    run_sql(command, TRACKING_DDL, "schema_migrations setup")


def applied_checksums(command):
    """Return recorded migrations as {version: (name, checksum)}."""
    rows = query_rows(
        command,
        "SELECT `version`, `name`, `checksum` FROM `schema_migrations`;",
    )
    return {int(version): (name, checksum) for version, name, checksum in rows}


def plan_migrations(applied, migrations):
    """Split migrations into pending files and applied files with drift."""
    pending = []
    drift = []
    available = {row[0] for row in migrations}
    if set(applied) - available:
        raise ValueError("Database contains unknown migrations")
    if sorted(applied) != list(range(1, len(applied) + 1)):
        raise ValueError("Applied migrations have a missing predecessor")
    for version, name, path, checksum in migrations:
        if version in applied:
            recorded = applied[version]
            if recorded != (name, checksum):
                drift.append((version, name, *recorded, checksum))
        else:
            pending.append((version, name, path, checksum))
    return pending, drift


def apply_migration(command, version, name, path, checksum):
    """Apply one migration file and record it only after the client succeeds."""
    run_sql(command, path.read_text(), f"migration {version:04d}_{name}")
    run_sql(
        command,
        "INSERT INTO `schema_migrations` (`version`, `name`, `checksum`) "
        f"VALUES ({version}, '{name}', '{checksum}');",
        f"record migration {version:04d}_{name}",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mysql", default="mysql", help="mysql client executable")
    parser.add_argument("--database", default="rareeart_demo")
    parser.add_argument("--host")
    parser.add_argument("--port")
    parser.add_argument("--user")
    parser.add_argument("--socket")
    parser.add_argument(
        "--migrations-dir", type=Path, default=DEFAULT_MIGRATIONS_DIR
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Report pending or drifted migrations without applying anything",
    )
    args = parser.parse_args()

    migrations = load_migrations(args.migrations_dir)
    if not migrations:
        raise SystemExit(f"No migration files in {args.migrations_dir}")
    check_additive(migrations)

    command = build_command(
        args.mysql, args.database, args.host, args.port, args.user, args.socket
    )
    version_rows = query_rows(command, "SELECT VERSION();")
    print(f"client: {args.mysql}")
    print(f"server: {version_rows[0][0] if version_rows else 'unknown'}")

    if args.check:
        exists = query_rows(command, "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = 'schema_migrations';")
        applied = applied_checksums(command) if exists and exists[0][0] == '1' else {}
    else:
        ensure_tracking_table(command)
        applied = applied_checksums(command)
    pending, drift = plan_migrations(applied, migrations)

    if drift:
        for version, name, recorded_name, recorded_checksum, checksum in drift:
            print(
                f"drift: {version:04d}_{name} was applied as "
                f"{recorded_name} ({recorded_checksum}) but the file now "
                f"hashes to {checksum}"
            )
        raise SystemExit("Refusing to continue while applied migrations drifted")

    if args.check:
        if pending:
            for version, name, path, checksum in pending:
                print(f"pending: {version:04d}_{name}")
            raise SystemExit("Pending migrations remain; run without --check to apply")
        print("OK: all migrations applied and unchanged")
        return

    for version, name, path, checksum in pending:
        print(f"apply {version:04d}_{name}")
        try:
            apply_migration(command, version, name, path, checksum)
        except RuntimeError as error:
            print(error)
            print(
                "The failed migration was not recorded. MySQL DDL is not "
                "transactional; inspect the database state before retrying."
            )
            raise SystemExit(1)
    print(f"applied {len(pending)} migration(s)")


if __name__ == "__main__":
    main()
