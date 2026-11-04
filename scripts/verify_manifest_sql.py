#!/usr/bin/env python3
"""Verify demo database table counts against the committed manifest.

Query COUNT(*) for every table listed in db/demo/synthetic_demo.json and
compare the result with the recorded value. Exit nonzero on any mismatch.
Supply credentials through the mysql client environment, such as MYSQL_PWD.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mysql_client import build_command, query_rows

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "db/demo/synthetic_demo.json"


def check_counts(command, expected):
    """Return a list of tables whose live count differs from the manifest."""
    mismatches = []
    for table in sorted(expected):
        expected_count = expected[table]
        rows = query_rows(command, f"SELECT COUNT(*) FROM `{table}`;")
        found = int(rows[0][0]) if rows and rows[0] else -1
        status = "ok" if found == expected_count else "MISMATCH"
        print(f"{table:32s} expected {expected_count:>6d} found {found:>6d} {status}")
        if found != expected_count:
            mismatches.append(table)
    return mismatches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mysql", default="mysql", help="mysql client executable")
    parser.add_argument("--database", default="rareeart_demo")
    parser.add_argument("--host")
    parser.add_argument("--port")
    parser.add_argument("--user")
    parser.add_argument("--socket")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text())
    command = build_command(
        args.mysql, args.database, args.host, args.port, args.user, args.socket
    )
    mismatches = check_counts(command, manifest["table_counts"])
    if mismatches:
        print(f"count mismatch in {len(mismatches)} table(s): {', '.join(mismatches)}")
        raise SystemExit(1)
    print("All manifest table counts match.")


if __name__ == "__main__":
    main()
