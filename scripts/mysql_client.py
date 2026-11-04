#!/usr/bin/env python3
"""Shared mysql client plumbing for the migration and verification scripts.

Callers build the client command, pass SQL over stdin, and read tab-separated
rows. Credentials come from the mysql client environment (for example
MYSQL_PWD); never pass passwords as command-line arguments.
"""

import subprocess


def build_command(mysql, database, host, port, user, socket):
    """Build the mysql client command with common session flags."""
    command = [
        mysql,
        "--batch",
        "--skip-column-names",
        "--default-character-set=utf8mb4",
    ]
    if database:
        command.append(f"--database={database}")
    command.extend(["--init-command=SET SESSION sql_mode='STRICT_TRANS_TABLES,ONLY_FULL_GROUP_BY,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION'"])
    if host:
        command.append(f"--host={host}")
    if port:
        command.append(f"--port={port}")
    if user:
        command.append(f"--user={user}")
    if socket:
        command.append(f"--socket={socket}")
    return command


def run_sql(command, sql, label):
    """Run SQL through the client and return stdout on success."""
    completed = subprocess.run(command, input=sql, capture_output=True, text=True)
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"{label} failed: {detail}")
    return completed.stdout.strip()


def query_rows(command, sql):
    """Run a query and return rows split on tab characters."""
    output = run_sql(command, sql, "query")
    if not output:
        return []
    return [line.split("\t") for line in output.splitlines()]
