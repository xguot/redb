"""Provision a usable demo account, such as the demo curator (#8).

Ordinary sign-up only creates researchers. Curator (and viewer) logins come
from this deliberate operator command, which never takes a password on the
command line:

    # Generate a strong password; only the password is written to stdout.
    python -m app.provision --username demo_curator --role curator --generate \\
      | gcloud secrets versions add redb-demo-curator-password --data-file=-

    # Or read one line from stdin.
    python -m app.provision --username demo_researcher_1 --role researcher --password-stdin

Run it from backend/ with the usual DB_* variables (for Cloud SQL, through the
Cloud SQL Auth Proxy or as a Cloud Run job). An existing account, including a
disabled seed fixture, gets the new hash and role. All of its sessions are
revoked, so old logins stop working immediately.
"""

import argparse
import re
import secrets
import sys

from sqlalchemy import text

from .auth import ROLES, revoke_user_sessions
from .config import load_settings
from .db import dispose_engine, init_engine, transaction
from .routers.auth import EMAIL_PATTERN, USERNAME_PATTERN
from .security import hash_password

SYSTEM_ACCOUNTS = {"etl_system"}  # Owns the seed review history; never logs in.
MIN_PASSWORD = 12


def provision(connection, username, role, password, email=None):
    """Create or reset an account inside the caller's transaction.

    Returns (user_id, created).
    """
    if role not in ROLES:
        raise ValueError(f"role must be one of {', '.join(ROLES)}")
    if not re.fullmatch(USERNAME_PATTERN, username):
        raise ValueError("username must be 3-32 letters, digits, '.', '_' or '-'")
    if username in SYSTEM_ACCOUNTS:
        raise ValueError(f"{username} is a system account and cannot log in")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"password must be at least {MIN_PASSWORD} characters")
    email = (email or f"{username}@synthetic.invalid").lower()
    if not re.fullmatch(EMAIL_PATTERN, email):
        raise ValueError("email is not valid")
    password_hash = hash_password(password)
    row = connection.execute(text("SELECT user_id FROM `User` WHERE username = :u FOR UPDATE"),
                             {"u": username}).first()
    if row is None:
        result = connection.execute(text("""
            INSERT INTO `User` (username, email, password_hash, role)
            VALUES (:u, :e, :h, :r)
        """), {"u": username, "e": email, "h": password_hash, "r": role})
        return int(result.lastrowid), True
    user_id = int(row[0])
    connection.execute(text("UPDATE `User` SET password_hash = :h, role = :r WHERE user_id = :id"),
                       {"h": password_hash, "r": role, "id": user_id})
    revoke_user_sessions(connection, user_id)
    return user_id, False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--username", required=True)
    parser.add_argument("--role", required=True, choices=ROLES)
    parser.add_argument("--email", help="only used when creating a new account")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--generate", action="store_true",
                        help="generate a password and print only it to stdout")
    source.add_argument("--password-stdin", action="store_true",
                        help="read the password from the first line of stdin")
    args = parser.parse_args(argv)

    if args.generate:
        password = secrets.token_urlsafe(18)
    else:
        password = sys.stdin.readline().rstrip("\r\n")

    init_engine(load_settings())
    try:
        with transaction() as connection:
            user_id, created = provision(connection, args.username, args.role, password,
                                         args.email)
    except ValueError as exc:
        parser.exit(2, f"error: {exc}\n")
    finally:
        dispose_engine()

    action = "Created" if created else "Reset"
    print(f"{action} {args.role} account {args.username} (user_id {user_id}); "
          "earlier sessions revoked.", file=sys.stderr)
    if args.generate:
        # No trailing newline when piped, so a secret store gets the exact value.
        sys.stdout.write(password + ("\n" if sys.stdout.isatty() else ""))


if __name__ == "__main__":
    main()
