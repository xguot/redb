"""Account routes (#8): register, log in, log out, and the current user.

Every response here is marked no-store. Errors use the API-wide
{"detail": "..."} shape. Registration always creates a researcher; curator
accounts come only from the provisioning command (app/provision.py).
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..auth import (CurrentUser, check_csrf, clear_session_cookie, create_session, csrf_header,
                    optional_user, prune_user_sessions, require_user, revoke_session,
                    session_token_from, set_session_cookie)
from ..db import get_engine, transaction
from ..security import hash_password, needs_rehash, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]{3,32}$"
EMAIL_PATTERN = r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]+$"
INVALID_LOGIN = "Invalid username or password"
DUPLICATE = "That username or email is already registered"


class Registration(BaseModel):
    # extra="forbid" rejects fields such as "role", so a client cannot pick
    # its own privileges.
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=USERNAME_PATTERN)
    email: str = Field(max_length=255, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=12, max_length=256)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Username or email.
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=256)


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"


def _start_session(request, response, connection, user_row):
    """Create a session for user_row inside the caller's transaction."""
    settings = request.app.state.settings
    previous = session_token_from(request)
    if previous is not None:
        # Never keep a pre-login token alive (session fixation).
        revoke_session(connection, previous)
    prune_user_sessions(connection, user_row["user_id"])
    token = create_session(connection, user_row["user_id"], settings.session_hours)
    set_session_cookie(response, settings, token)
    _no_store(response)
    user = CurrentUser(int(user_row["user_id"]), user_row["username"], user_row["email"],
                       user_row["role"], token)
    return user.session_payload()


@router.post("/register", status_code=201)
def register(body: Registration, request: Request, response: Response):
    password_hash = hash_password(body.password)  # Slow on purpose; outside the transaction.
    email = body.email.lower()
    try:
        with transaction() as connection:
            result = connection.execute(text("""
                INSERT INTO `User` (username, email, password_hash, role)
                VALUES (:username, :email, :password_hash, 'researcher')
            """), {"username": body.username, "email": email, "password_hash": password_hash})
            row = {"user_id": result.lastrowid, "username": body.username, "email": email,
                   "role": "researcher"}
            return _start_session(request, response, connection, row)
    except IntegrityError:
        raise HTTPException(409, DUPLICATE) from None


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    identifier = body.username.strip()
    # Usernames cannot contain "@", so the identifier names one column.
    column, value = ("email", identifier.lower()) if "@" in identifier else ("username", identifier)
    with get_engine().connect() as connection:
        row = connection.execute(text(
            f"SELECT user_id, username, email, role, password_hash FROM `User` WHERE {column} = :v"
        ), {"v": value}).first()
    stored_hash = row._mapping["password_hash"] if row else None
    # Unknown users and disabled fixture accounts fail the same way, in the same time.
    if not verify_password(stored_hash, body.password):
        raise HTTPException(401, INVALID_LOGIN)
    user_row = dict(row._mapping)
    new_hash = hash_password(body.password) if needs_rehash(stored_hash) else None
    with transaction() as connection:
        if new_hash is not None:
            connection.execute(text("UPDATE `User` SET password_hash = :h WHERE user_id = :id"),
                               {"h": new_hash, "id": user_row["user_id"]})
        return _start_session(request, response, connection, user_row)


@router.post("/logout", status_code=204)
def logout(request: Request, user: CurrentUser | None = Depends(optional_user),
           _: str | None = Depends(csrf_header)):
    response = Response(status_code=204)
    if user is not None:
        check_csrf(request, user)
        with transaction() as connection:
            revoke_session(connection, user.session_token)
    clear_session_cookie(response, request.app.state.settings)
    _no_store(response)
    return response


@router.get("/me")
def me(response: Response, user: CurrentUser = Depends(require_user)):
    _no_store(response)
    return user.session_payload()
