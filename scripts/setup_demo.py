#!/usr/bin/env python3
"""Controlled initial import, migrations, and backfill; never run at web startup."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from mysql_client import build_command, query_rows, run_sql

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default in (("mysql", "mysql"), ("database", "rareeart_demo"),
                          ("host", None), ("port", None), ("user", None), ("socket", None)):
        parser.add_argument('--' + name, default=default)
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z][a-z0-9_]*_demo', args.database):
        parser.error('Use a separate lowercase database ending in _demo')
    seed = (ROOT / 'db/demo/synthetic_demo.sql').read_bytes()
    manifest = json.loads((ROOT / 'db/demo/synthetic_demo.json').read_text())
    if hashlib.sha256(seed).hexdigest() != manifest['sql_sha256']:
        raise SystemExit('Seed SHA-256 mismatch')
    base = build_command(args.mysql, None, args.host, args.port, args.user, args.socket)
    exists = query_rows(base, f"SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = '{args.database}';")
    if exists[0][0] != '0':
        command = build_command(args.mysql, args.database, args.host, args.port, args.user, args.socket)
        marker = query_rows(command, 'SELECT seed_hash FROM Dataset_Version WHERE version_id = 1;')
        if not marker or marker[0][0] != manifest['sql_sha256']:
            raise SystemExit('Nonempty database is not initialized with this seed; inspect before retrying')
        print('Existing matching dataset: seed import skipped.')
    else:
        run_sql(base, seed.decode().replace('`rareeart_demo`', '`' + args.database + '`'), 'synthetic import')
    shared = ['--mysql', args.mysql, '--database', args.database]
    for name in ('host', 'port', 'user', 'socket'):
        if getattr(args, name):
            shared.extend(['--' + name, getattr(args, name)])
    subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/run_migrations.py'), *shared], check=True)
    subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/backfill_app_lookups.py'), '--apply', *shared], check=True)
    print('Demo initialized. No usable account credentials were created.')


if __name__ == '__main__':
    main()
