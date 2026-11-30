"""Curator review of researcher submissions (#10).

This is demo curation of synthetic records, not scientific validation.

Decisions and allowed transitions:
    approve (with a grade)   pending | rejected | approved (re-grade)  ->  approved
    reject  (no grade)       pending | approved (retract)              ->  rejected

Grade and review status stay separate. "Not usable" is a quality grade on an
approved, public record and needs a #01-#11 reason code. "Rejected" means the
record is kept out of the catalog, with no grade.

Only curators may review, never their own submissions, and never seed
examples. Each decision records the reviewer, the time, and a before/after
Audit_Snapshot in the same transaction.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text

from ..auth import CurrentUser, require_role
from ..db import get_engine, transaction
from ..measurements import (SUBMISSION_COLUMNS, SUBMISSION_JOINS, load_submission,
                            parse_measurement_id, record_audit, snapshot, submission_payload)

router = APIRouter(prefix="/api/review", tags=["review"])
curator = require_role("curator")
ID_PATH = PathParam(..., max_length=16)
NOTICE = "Demo curation of synthetic data, not scientific validation."
APP_SUBMISSION = "m.match_index_4648 IS NULL"
TARGET = {"approve": "approved", "reject": "rejected"}
ALLOWED_FROM = {"approved": ("pending", "rejected", "approved"), "rejected": ("pending", "approved")}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    grade: Literal["A", "B", "C", "Not usable"] | None = None
    reason_code: str | None = Field(default=None, pattern=r"^#(0[1-9]|1[01])$")

    @model_validator(mode="after")
    def consistent(self):
        if self.decision == "reject":
            if self.grade is not None or self.reason_code is not None:
                raise ValueError("a rejection takes no grade or reason code")
        elif self.grade is None:
            raise ValueError("approving requires a grade")
        elif (self.grade == "Not usable") != (self.reason_code is not None):
            raise ValueError("a reason code is required for the Not usable grade, and only for it")
        return self


def _with_notice(payload):
    return {**payload, "notice": NOTICE}


@router.get("/queue")
def review_queue(status: Literal["pending", "approved", "rejected"] = "pending",
                 page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                 user: CurrentUser = Depends(curator)):
    """Researcher submissions in one review state, oldest change first."""
    params = {"status": status}
    with get_engine().connect() as connection:
        total = connection.execute(text(
            f"SELECT COUNT(*) FROM Measurement m WHERE {APP_SUBMISSION} AND m.review_status = :status"
        ), params).scalar_one()
        rows = connection.execute(text(f"""
            SELECT {SUBMISSION_COLUMNS} {SUBMISSION_JOINS}
            WHERE {APP_SUBMISSION} AND m.review_status = :status
            ORDER BY m.updated_at, m.measurement_id LIMIT :limit OFFSET :offset
        """), {**params, "limit": page_size, "offset": (page - 1) * page_size}).all()
    return {"status": status, "total": int(total), "page": page, "page_size": page_size,
            "notice": NOTICE, "items": [submission_payload(row) for row in rows]}


@router.get("/{submission_id}")
def review_item(submission_id: str = ID_PATH, user: CurrentUser = Depends(curator)):
    measurement_id = parse_measurement_id(submission_id)
    with get_engine().connect() as connection:
        row = connection.execute(
            text(f"SELECT {SUBMISSION_COLUMNS} {SUBMISSION_JOINS} "
                 f"WHERE m.measurement_id = :id AND {APP_SUBMISSION}"), {"id": measurement_id}).first()
    if row is None:
        raise HTTPException(404, "Submission not found")
    return _with_notice(submission_payload(row))


@router.post("/{submission_id}")
def review_submission(body: Decision, submission_id: str = ID_PATH,
                      user: CurrentUser = Depends(curator)):
    measurement_id = parse_measurement_id(submission_id)
    target = TARGET[body.decision]
    with transaction() as connection:
        row = connection.execute(text(f"""
            SELECT m.submitted_by, m.review_status FROM Measurement m
            WHERE m.measurement_id = :id AND {APP_SUBMISSION} FOR UPDATE
        """), {"id": measurement_id}).first()
        if row is None:
            raise HTTPException(404, "Submission not found")
        owner, current = int(row[0]), row[1]
        if owner == user.user_id:
            raise HTTPException(403, "Curators cannot review their own submissions")
        if current not in ALLOWED_FROM[target]:
            raise HTTPException(409, f"Cannot {body.decision} a submission that is {current}")
        before = snapshot(connection, measurement_id)
        connection.execute(text(f"""
            UPDATE Measurement m SET m.review_status = :target, m.grade = :grade,
              m.not_usable_reason_code = :reason, m.reviewed_by = :reviewer,
              m.reviewed_at = CURRENT_TIMESTAMP
            WHERE m.measurement_id = :id AND {APP_SUBMISSION} AND m.review_status = :current
        """), {"target": target, "grade": body.grade, "reason": body.reason_code,
               "reviewer": user.user_id, "id": measurement_id, "current": current})
        record_audit(connection, measurement_id, "review", before,
                     snapshot(connection, measurement_id), user.user_id)
        return _with_notice(submission_payload(load_submission(connection, measurement_id)))
