"""Contact form (#22): anyone can send a message, and curators read and close them.

POST /api/contact is public and JSON only. It needs no CSRF token, like
registration; the Origin check in main.py covers browser cross-site posts.
user_id comes from the session cookie when there is one, never from the body.

Each email address may send at most MESSAGE_LIMIT messages in a rolling hour.
The limit is counted in SQL under a MySQL named lock, so it holds across every
Cloud Run instance: the lock serializes senders of one address, and the count
and insert happen in one transaction before the lock is released.

The curator routes sit at /api/review/messages. main.py includes their router
before the review router, because GET /api/review/{id} would otherwise take
"messages" as a submission ID. There is no delete route; messages stay on file.
"""

import hashlib
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from ..auth import CurrentUser, optional_user, require_role
from ..db import get_engine, transaction
from .auth import EMAIL_PATTERN

log = logging.getLogger("redb.api")

router = APIRouter(prefix="/api/contact", tags=["contact"])
curator_router = APIRouter(prefix="/api/review/messages", tags=["contact"])
curator = require_role("curator")

MESSAGE_LIMIT = 5          # messages per email per rolling hour
LOCK_TIMEOUT_SECONDS = 5
SINGLE_LINE = r"^[^\r\n]*$"
MESSAGE_ID = PathParam(..., ge=1, le=2147483647)
RATE_LIMITED = "Too many messages from this email address. Try again later."
BUSY = "Could not send the message right now. Try again shortly."

MESSAGE_COLUMNS = """c.message_id, c.name, c.email, c.subject, c.body, c.status, c.created_at,
    c.user_id, sender.username AS sender_username,
    handler.username AS handled_by, c.handled_at"""
MESSAGE_JOINS = """FROM Contact_Message c
    LEFT JOIN `User` sender ON sender.user_id = c.user_id
    LEFT JOIN `User` handler ON handler.user_id = c.handled_by"""


class ContactMessage(BaseModel):
    # extra="forbid" rejects fields such as "user_id" or "status".
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100, pattern=SINGLE_LINE)
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    subject: str = Field(min_length=1, max_length=150, pattern=SINGLE_LINE)
    body: str = Field(min_length=1, max_length=5000)

    @field_validator("email")
    @classmethod
    def lowercase(cls, value):
        return value.lower()


class MarkHandled(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["handled"]


def _timestamp(value):
    return None if value is None else value.isoformat() + "Z"


def message_payload(row):
    m = row._mapping
    return {"message_id": int(m["message_id"]), "name": m["name"], "email": m["email"],
            "subject": m["subject"], "body": m["body"], "status": m["status"],
            "created_at": _timestamp(m["created_at"]),
            "user_id": None if m["user_id"] is None else int(m["user_id"]),
            "username": m["sender_username"], "handled_by": m["handled_by"],
            "handled_at": _timestamp(m["handled_at"])}


def lock_name(email):
    """A MySQL lock name for one address: names are capped at 64 characters."""
    return "redb_contact_" + hashlib.sha256(email.encode()).hexdigest()[:40]


def _release_lock(connection, name):
    try:
        connection.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": name})
        connection.rollback()
    except SQLAlchemyError as exc:
        # A lock is tied to its connection. Never return one that may still hold it.
        log.error("Could not release contact lock: %s", type(exc).__name__)
        connection.invalidate()


@router.post("", status_code=201)
def send_message(body: ContactMessage, user: CurrentUser | None = Depends(optional_user)):
    name = lock_name(body.email)
    with get_engine().connect() as connection:
        acquired = connection.execute(text("SELECT GET_LOCK(:name, :seconds)"),
                                      {"name": name, "seconds": LOCK_TIMEOUT_SECONDS}).scalar()
        connection.commit()  # Ends the implicit transaction; the lock stays held.
        if acquired != 1:
            raise HTTPException(503, BUSY)
        try:
            with connection.begin():
                recent = connection.execute(text("""
                    SELECT COUNT(*) FROM Contact_Message
                    WHERE email = :email AND created_at > CURRENT_TIMESTAMP - INTERVAL 1 HOUR
                """), {"email": body.email}).scalar_one()
                if int(recent) >= MESSAGE_LIMIT:
                    raise HTTPException(429, RATE_LIMITED)
                result = connection.execute(text("""
                    INSERT INTO Contact_Message (name, email, subject, body, user_id)
                    VALUES (:name, :email, :subject, :body, :user_id)
                """), {"name": body.name, "email": body.email, "subject": body.subject,
                       "body": body.body, "user_id": user.user_id if user else None})
                created = connection.execute(text(
                    "SELECT created_at FROM Contact_Message WHERE message_id = :id"),
                    {"id": result.lastrowid}).scalar_one()
        finally:
            _release_lock(connection, name)
    return {"message_id": int(result.lastrowid), "status": "new",
            "created_at": _timestamp(created)}


@curator_router.get("")
def list_messages(status: Literal["new", "handled"] = "new",
                  page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                  user: CurrentUser = Depends(curator)):
    """Contact messages in one state, oldest first."""
    with get_engine().connect() as connection:
        total = connection.execute(text(
            "SELECT COUNT(*) FROM Contact_Message WHERE status = :status"),
            {"status": status}).scalar_one()
        rows = connection.execute(text(f"""
            SELECT {MESSAGE_COLUMNS} {MESSAGE_JOINS} WHERE c.status = :status
            ORDER BY c.created_at, c.message_id LIMIT :limit OFFSET :offset
        """), {"status": status, "limit": page_size, "offset": (page - 1) * page_size}).all()
    return {"status": status, "total": int(total), "page": page, "page_size": page_size,
            "items": [message_payload(row) for row in rows]}


@curator_router.post("/{message_id}")
def handle_message(body: MarkHandled, message_id: int = MESSAGE_ID,
                   user: CurrentUser = Depends(curator)):
    with transaction() as connection:
        updated = connection.execute(text("""
            UPDATE Contact_Message SET status = 'handled', handled_by = :curator,
              handled_at = CURRENT_TIMESTAMP
            WHERE message_id = :id AND status = 'new'
        """), {"curator": user.user_id, "id": message_id}).rowcount
        if not updated:
            current = connection.execute(text(
                "SELECT status FROM Contact_Message WHERE message_id = :id"),
                {"id": message_id}).first()
            if current is None:
                raise HTTPException(404, "Message not found")
            raise HTTPException(409, "Message is already handled")
        row = connection.execute(text(
            f"SELECT {MESSAGE_COLUMNS} {MESSAGE_JOINS} WHERE c.message_id = :id"),
            {"id": message_id}).one()
        return message_payload(row)
