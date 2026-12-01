"""Session lookup and permission checks shared by the account, submission,
and review routers (#8-#10).

Route usage:
    user: CurrentUser = Depends(require_user)                 # any signed-in user
    user: CurrentUser = Depends(require_writer)               # signed in + CSRF header
    user: CurrentUser = Depends(require_role("curator"))      # signed in + role + CSRF

Roles always come from the database row behind the session, never from the
request. Session validity (unexpired, unrevoked) is checked in SQL against the
database clock, so every Cloud Run instance agrees.
"""

from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import APIKeyHeader
from sqlalchemy import text

from .db import get_engine
from .security import csrf_matches, csrf_token, new_session_token, token_digest

ROLES = ("curator", "researcher", "viewer")
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
CSRF_HEADER = "X-CSRF-Token"
MAX_TOKEN_LENGTH = 128
# Declares the CSRF header in the OpenAPI schema, so the /docs page offers an
# "Authorize" box for it. The check itself is check_csrf below.
csrf_header = APIKeyHeader(name=CSRF_HEADER, scheme_name="CSRF token", auto_error=False,
                           description="Paste csrf_token from POST /api/auth/login or "
                                       "GET /api/auth/me.")


@dataclass(frozen=True)
class CurrentUser:
    user_id: int
    username: str
    email: str
    role: str
    session_token: str = field(repr=False)

    def public(self):
        """The JSON shape returned to the browser. Never includes the token."""
        return {"user_id": self.user_id, "username": self.username,
                "email": self.email, "role": self.role}

    def session_payload(self):
        return {"user": self.public(), "csrf_token": csrf_token(self.session_token)}


def _settings(request):
    return request.app.state.settings


def session_token_from(request):
    token = request.cookies.get(_settings(request).session_cookie)
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return None
    return token


def load_session_user(connection, token):
    row = connection.execute(text("""
        SELECT u.user_id, u.username, u.email, u.role
        FROM `Session` s JOIN `User` u ON u.user_id = s.user_id
        WHERE s.token_hash = :digest
          AND s.revoked_at IS NULL
          AND s.expires_at > CURRENT_TIMESTAMP
    """), {"digest": token_digest(token)}).first()
    if row is None:
        return None
    m = row._mapping
    return CurrentUser(int(m["user_id"]), m["username"], m["email"], m["role"], token)


def optional_user(request: Request):
    """The signed-in user, or None. Cached on the request after the first lookup."""
    if hasattr(request.state, "current_user"):
        return request.state.current_user
    token = session_token_from(request)
    user = None
    if token is not None:
        # A short-lived connection, so write routes do not hold two pooled
        # connections at once.
        with get_engine().connect() as connection:
            user = load_session_user(connection, token)
    request.state.current_user = user
    return user


def require_user(user: CurrentUser | None = Depends(optional_user)):
    if user is None:
        raise HTTPException(401, "Sign in required")
    return user


def check_csrf(request, user):
    if request.method in UNSAFE_METHODS and not csrf_matches(
            user.session_token, request.headers.get(CSRF_HEADER)):
        raise HTTPException(403, "Missing or invalid CSRF token")


def require_writer(request: Request, user: CurrentUser = Depends(require_user),
                   _: str | None = Depends(csrf_header)):
    check_csrf(request, user)
    return user


def require_role(*roles):
    unknown = set(roles) - set(ROLES)
    if unknown:
        raise ValueError(f"Unknown roles: {sorted(unknown)}")

    def dependency(request: Request, user: CurrentUser = Depends(require_user),
                   _: str | None = Depends(csrf_header)):
        if user.role not in roles:
            raise HTTPException(403, f"This action requires the {' or '.join(roles)} role")
        check_csrf(request, user)
        return user

    return dependency


# ---- Session rows (used by the auth router and the provisioning command) ----

def create_session(connection, user_id, hours):
    """Insert a session and return its raw token. Call inside a transaction."""
    token = new_session_token()
    connection.execute(text("""
        INSERT INTO `Session` (token_hash, user_id, created_at, expires_at)
        VALUES (:digest, :user_id, CURRENT_TIMESTAMP,
                CURRENT_TIMESTAMP + INTERVAL :hours HOUR)
    """), {"digest": token_digest(token), "user_id": user_id, "hours": hours})
    return token


def revoke_session(connection, token):
    connection.execute(text("""
        UPDATE `Session` SET revoked_at = CURRENT_TIMESTAMP
        WHERE token_hash = :digest AND revoked_at IS NULL
    """), {"digest": token_digest(token)})


def revoke_user_sessions(connection, user_id):
    connection.execute(text("""
        UPDATE `Session` SET revoked_at = CURRENT_TIMESTAMP
        WHERE user_id = :user_id AND revoked_at IS NULL
    """), {"user_id": user_id})


def prune_user_sessions(connection, user_id):
    """Delete a user's sessions that can no longer authenticate."""
    connection.execute(text("""
        DELETE FROM `Session`
        WHERE user_id = :user_id
          AND (revoked_at IS NOT NULL OR expires_at <= CURRENT_TIMESTAMP)
    """), {"user_id": user_id})


def set_session_cookie(response: Response, settings, token):
    response.set_cookie(settings.session_cookie, token, max_age=settings.session_hours * 3600,
                        path="/", secure=settings.cookie_secure, httponly=True,
                        samesite="strict")


def clear_session_cookie(response: Response, settings):
    response.delete_cookie(settings.session_cookie, path="/", secure=settings.cookie_secure,
                           httponly=True, samesite="strict")
