"""Password hashing and session/CSRF tokens for the account routes (#8).

- Passwords use Argon2id with the argon2-cffi defaults (the RFC 9106
  low-memory profile). Only the encoded hash is stored in User.password_hash.
- A session token is 256 random bits sent to the browser in an HttpOnly
  cookie. The database keeps only its SHA-256 digest (Session.token_hash), so
  reading the table does not reveal a usable cookie.
- The CSRF token is an HMAC keyed by the session token. It needs no storage,
  and a page on another site cannot compute it because it cannot read the
  HttpOnly cookie.
"""

import hashlib
import hmac
import secrets
import threading

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()
# Each hash uses 64 MiB. Bound concurrent hashing so a burst of sign-ins
# cannot exhaust a small Cloud Run instance; extra requests wait their turn.
_hash_slots = threading.BoundedSemaphore(4)
# Checked when an account has no usable hash, so an unknown username or a
# disabled fixture account takes as long to reject as a wrong password.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password):
    with _hash_slots:
        return _hasher.hash(password)


def is_usable_hash(stored_hash):
    return isinstance(stored_hash, str) and stored_hash.startswith("$argon2")


def verify_password(stored_hash, password):
    """True only when stored_hash is an Argon2 hash of password."""
    usable = is_usable_hash(stored_hash)
    try:
        with _hash_slots:
            matched = _hasher.verify(stored_hash if usable else _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return usable and matched


def needs_rehash(stored_hash):
    return _hasher.check_needs_rehash(stored_hash)


def new_session_token():
    return secrets.token_urlsafe(32)


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(session_token):
    return hmac.new(session_token.encode(), b"redb-csrf-v1", hashlib.sha256).hexdigest()


def csrf_matches(session_token, supplied):
    return bool(supplied) and hmac.compare_digest(csrf_token(session_token), supplied)
