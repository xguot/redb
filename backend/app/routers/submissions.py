"""Researcher submissions (#9): list, create, edit, delete, and history.

Owner and actor always come from the session. Every UPDATE and DELETE has
submitted_by = <session user> in its WHERE clause, so a researcher cannot
touch another person's rows even with a valid ID. Unknown and foreign IDs
both return 404, so IDs reveal nothing. New submissions start pending with
no grade and stay private until a curator approves them (#10). Editing an
approved or rejected submission sends it back to pending review.
"""

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text

from ..auth import CurrentUser, require_role
from ..db import get_engine, transaction
from ..measurements import (MAX_ABS_K1_J_M3, SUBMISSION_COLUMNS, SUBMISSION_JOINS,
                            build_raw, dumps, history_payload, k1_si, load_publication_id,
                            load_structure, load_structure_by_id, load_submission, normalize,
                            parse_measurement_id, record_audit, replace_normalized_rows,
                            snapshot, submission_payload)

router = APIRouter(prefix="/api/submissions", tags=["submissions"])
SUBMITTERS = ("researcher", "curator")
submitter = require_role(*SUBMITTERS)
ID_PATH = PathParam(..., max_length=16)
# Rows this user created through the app; seed examples are never "mine".
OWNED = "m.submitted_by = :owner AND m.match_index_4648 IS NULL"


class K1(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float = Field(allow_inf_nan=False)
    units: Literal["MJ/m^3", "kJ/m^3", "J/m^3", "erg/cm^3"]
    temperature_K: float = Field(gt=0, le=2000, allow_inf_nan=False)

    @model_validator(mode="after")
    def within_range(self):
        if abs(k1_si(self.value, self.units)) > MAX_ABS_K1_J_M3:
            raise ValueError("K1 must be within ±1000 MJ/m^3")
        return self


class CurieTemperature(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float = Field(gt=0, le=2000, allow_inf_nan=False)
    units: Literal["K"] = "K"


STRUCTURE_CODE = r"^SYN-[0-9]{6}$"
REFERENCE_ID = r"^synthetic:publication:[0-9]{6}$"


class SubmissionCreate(BaseModel):
    # extra="forbid": grade, review_status, submitted_by and the like are rejected.
    model_config = ConfigDict(extra="forbid")
    structure_id: str = Field(pattern=STRUCTURE_CODE)
    publication: str = Field(pattern=REFERENCE_ID)
    k1: K1
    curie_temperature: CurieTemperature | None = None
    experimental: bool = False


class SubmissionUpdate(BaseModel):
    """Partial edit: only the fields sent change. Send curie_temperature: null to remove it."""
    model_config = ConfigDict(extra="forbid")
    structure_id: str | None = Field(default=None, pattern=STRUCTURE_CODE)
    publication: str | None = Field(default=None, pattern=REFERENCE_ID)
    k1: K1 | None = None
    curie_temperature: CurieTemperature | None = None
    experimental: bool | None = None

    @model_validator(mode="after")
    def has_changes(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to change")
        for name in ("structure_id", "publication", "k1", "experimental"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


def _owned_for_update(connection, measurement_id, owner):
    """Lock the caller's own submission row, or 404."""
    row = connection.execute(text(f"""
        SELECT m.measurement_id, m.structure_id, m.raw_properties FROM Measurement m
        WHERE m.measurement_id = :id AND {OWNED} FOR UPDATE
    """), {"id": measurement_id, "owner": owner}).first()
    if row is None:
        raise HTTPException(404, "Submission not found")
    return row._mapping


@router.get("")
def list_submissions(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                     user: CurrentUser = Depends(submitter)):
    params = {"owner": user.user_id}
    with get_engine().connect() as connection:
        total = connection.execute(
            text(f"SELECT COUNT(*) FROM Measurement m WHERE {OWNED}"), params).scalar_one()
        rows = connection.execute(text(f"""
            SELECT {SUBMISSION_COLUMNS} {SUBMISSION_JOINS} WHERE {OWNED}
            ORDER BY m.measurement_id DESC LIMIT :limit OFFSET :offset
        """), {**params, "limit": page_size, "offset": (page - 1) * page_size}).all()
    return {"total": int(total), "page": page, "page_size": page_size,
            "items": [submission_payload(row) for row in rows]}


@router.post("", status_code=201)
def create_submission(body: SubmissionCreate, user: CurrentUser = Depends(submitter)):
    with transaction() as connection:
        structure = load_structure(connection, body.structure_id)
        publication_id = load_publication_id(connection, body.publication)
        raw = build_raw(structure, body.k1.model_dump(),
                        body.curie_temperature and body.curie_temperature.model_dump(),
                        body.experimental)
        normalized = normalize(raw, structure)
        result = connection.execute(text("""
            INSERT INTO Measurement (structure_id, publication_id, submitted_by, grade,
                                     match_index_4648, raw_properties, normalized_properties,
                                     not_usable_reason_code, review_status, source_index)
            VALUES (:structure_id, :publication_id, :owner, NULL, NULL, :raw, :normalized,
                    NULL, 'pending', NULL)
        """), {"structure_id": structure["structure_id"], "publication_id": publication_id,
               "owner": user.user_id, "raw": dumps(raw), "normalized": dumps(normalized)})
        measurement_id = int(result.lastrowid)
        replace_normalized_rows(connection, measurement_id, normalized)
        record_audit(connection, measurement_id, "create", None,
                     snapshot(connection, measurement_id), user.user_id)
        return submission_payload(load_submission(connection, measurement_id))


@router.get("/{submission_id}")
def get_submission(submission_id: str = ID_PATH, user: CurrentUser = Depends(submitter)):
    measurement_id = parse_measurement_id(submission_id)
    with get_engine().connect() as connection:
        row = connection.execute(
            text(f"SELECT {SUBMISSION_COLUMNS} {SUBMISSION_JOINS} "
                 f"WHERE m.measurement_id = :id AND {OWNED}"),
            {"id": measurement_id, "owner": user.user_id}).first()
    if row is None:
        raise HTTPException(404, "Submission not found")
    return submission_payload(row)


@router.patch("/{submission_id}")
def update_submission(body: SubmissionUpdate, submission_id: str = ID_PATH,
                      user: CurrentUser = Depends(submitter)):
    measurement_id = parse_measurement_id(submission_id)
    changes = body.model_fields_set
    with transaction() as connection:
        current = _owned_for_update(connection, measurement_id, user.user_id)
        before = snapshot(connection, measurement_id)
        raw = current["raw_properties"]
        raw = raw if isinstance(raw, dict) else json.loads(raw)
        structure = (load_structure(connection, body.structure_id) if "structure_id" in changes
                     else load_structure_by_id(connection, current["structure_id"]))
        publication_id = (load_publication_id(connection, body.publication)
                          if "publication" in changes else None)
        k1 = body.k1.model_dump() if "k1" in changes else raw["k1"]
        if "curie_temperature" in changes:
            curie = body.curie_temperature and body.curie_temperature.model_dump()
        else:
            curie = raw.get("curie_temperature")
        experimental = body.experimental if "experimental" in changes else raw.get("experimental")
        raw = build_raw(structure, k1, curie, experimental)
        normalized = normalize(raw, structure)
        # Any edit returns the record to review: grade and reviewer are cleared.
        result = connection.execute(text(f"""
            UPDATE Measurement m SET
              m.structure_id = :structure_id,
              m.publication_id = COALESCE(:publication_id, m.publication_id),
              m.raw_properties = :raw, m.normalized_properties = :normalized,
              m.review_status = 'pending', m.grade = NULL, m.not_usable_reason_code = NULL,
              m.reviewed_by = NULL, m.reviewed_at = NULL
            WHERE m.measurement_id = :id AND {OWNED}
        """), {"structure_id": structure["structure_id"], "publication_id": publication_id,
               "raw": dumps(raw), "normalized": dumps(normalized), "id": measurement_id,
               "owner": user.user_id})
        if result.rowcount != 1:
            raise HTTPException(404, "Submission not found")
        replace_normalized_rows(connection, measurement_id, normalized)
        record_audit(connection, measurement_id, "update", before,
                     snapshot(connection, measurement_id), user.user_id)
        return submission_payload(load_submission(connection, measurement_id))


@router.delete("/{submission_id}", status_code=204)
def delete_submission(submission_id: str = ID_PATH, user: CurrentUser = Depends(submitter)):
    measurement_id = parse_measurement_id(submission_id)
    with transaction() as connection:
        _owned_for_update(connection, measurement_id, user.user_id)
        record_audit(connection, measurement_id, "delete", snapshot(connection, measurement_id),
                     None, user.user_id)
        connection.execute(text("DELETE FROM Normalized_Property WHERE measurement_id = :id"),
                           {"id": measurement_id})
        result = connection.execute(
            text(f"DELETE m FROM Measurement m WHERE m.measurement_id = :id AND {OWNED}"),
            {"id": measurement_id, "owner": user.user_id})
        if result.rowcount != 1:
            raise HTTPException(404, "Submission not found")
    return Response(status_code=204)


@router.get("/{submission_id}/history")
def submission_history(submission_id: str = ID_PATH, user: CurrentUser = Depends(submitter)):
    """Audit trail for one record, including after it was deleted.

    The owner is read from the audit snapshots themselves, so history stays
    visible to its owner (and to curators) once the measurement row is gone.
    """
    measurement_id = parse_measurement_id(submission_id)
    with get_engine().connect() as connection:
        rows = connection.execute(text("""
            SELECT a.action, a.changed_at, u.username AS changed_by, a.before_state,
                   a.after_state,
                   COALESCE(JSON_EXTRACT(a.after_state, '$.submitted_by'),
                            JSON_EXTRACT(a.before_state, '$.submitted_by')) AS owner_id
            FROM Audit_Snapshot a LEFT JOIN `User` u ON u.user_id = a.changed_by
            WHERE a.table_name = 'Measurement' AND a.record_id = :id
            ORDER BY a.snapshot_id
        """), {"id": measurement_id}).all()
    owners = {int(row._mapping["owner_id"]) for row in rows if row._mapping["owner_id"] is not None}
    if not rows or (user.role != "curator" and owners != {user.user_id}):
        raise HTTPException(404, "Submission not found")
    return {"_id": submission_id, "entries": history_payload(rows)}
