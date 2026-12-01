"""Measurement writes shared by researcher submissions (#9) and curator review (#10).

Rules every write follows:
- The raw JSON is built here from validated fields. Clients never send JSON
  blobs, owners, grades, or review states.
- Normalized values (the JSON column and the typed Normalized_Property rows)
  are recomputed from the raw values on every change, the same way the seed
  generator computes them.
- Each change commits in one transaction together with an Audit_Snapshot row
  holding the before and after state, so a failure leaves neither data nor
  audit changes. Audit rows have no foreign key and outlive deleted records.
- Seed examples (match_index_4648 IS NOT NULL) are reference data. The API
  never edits or deletes them.
"""

import json
import re
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import text

from .crystal import cell_volume

K1_UNITS = {"MJ/m^3": 1_000_000, "kJ/m^3": 1_000, "J/m^3": 1, "erg/cm^3": Decimal("0.1")}
MAX_ABS_K1_J_M3 = 1e9  # 1000 MJ/m^3, far above any real magnet.
SUBMISSION_DATASET = "synthetic-demo-submission"
NORMALIZED_UNITS = (("k1_J_m3", "J/m^3"), ("k1_abs_J_m3", "J/m^3"), ("k1_temperature_K", "K"),
                    ("k1_volume_per_fu_A3", "A^3"), ("k1_energy_J_per_fu", "J"))
MEASUREMENT_ID = re.compile(r"^meas-([1-9][0-9]{0,9})$")


def parse_measurement_id(value):
    match = MEASUREMENT_ID.match(value)
    if not match:
        raise HTTPException(404, "Submission not found")
    return int(match.group(1))


def k1_si(value, units):
    return round(float(Decimal(str(value)) * Decimal(K1_UNITS[units])), 6)


def volume_per_fu(structure):
    volume = cell_volume(*(structure[k] for k in ("a", "b", "c", "alpha", "beta", "gamma")))
    z = structure["Z"]
    return None if volume is None or not z else round(volume / z, 6)


def build_raw(structure, k1, curie_temperature, experimental):
    raw = {"synthetic": True, "dataset": SUBMISSION_DATASET, "experimental": bool(experimental),
           "canonical_formula": structure["canonical_formula"],
           "material_name": f"Synthetic submission for {structure['source_code']}",
           "k1": {"value": k1["value"], "units": k1["units"],
                  "temperature_K": k1["temperature_K"]}}
    if curie_temperature is not None:
        raw["curie_temperature"] = {"value": curie_temperature["value"], "units": "K"}
    return raw


def normalize(raw, structure):
    """Normalized values for raw, matching scripts/build_synthetic_demo.py."""
    k1 = raw["k1"]
    si = k1_si(k1["value"], k1["units"])
    normalized = {"synthetic": True, "k1_J_m3": si, "k1_abs_J_m3": abs(si),
                  "k1_temperature_K": float(k1["temperature_K"])}
    per_fu = volume_per_fu(structure)
    if per_fu is not None:
        normalized["k1_volume_per_fu_A3"] = per_fu
        normalized["k1_energy_J_per_fu"] = float(
            Decimal(str(si)) * Decimal(str(per_fu)) * Decimal("1e-30"))
    return normalized


def dumps(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"))


def load_structure(connection, code):
    row = connection.execute(text("""
        SELECT structure_id, source_code, canonical_formula, composition_id,
               a, b, c, alpha, beta, gamma, Z
        FROM Structure WHERE source_code = :code AND source_database = 'SYNTHETIC'
    """), {"code": code}).first()
    if row is None:
        raise HTTPException(422, f"structure_id: unknown synthetic structure {code}")
    return dict(row._mapping)


def load_structure_by_id(connection, structure_id):
    row = connection.execute(text("SELECT source_code FROM Structure WHERE structure_id = :id"),
                             {"id": structure_id}).first()
    return load_structure(connection, row[0])


def load_publication_id(connection, reference):
    row = connection.execute(text("SELECT publication_id FROM Publication WHERE doi = :ref"),
                             {"ref": reference}).first()
    if row is None:
        raise HTTPException(422, f"publication: unknown fictional reference {reference}")
    return int(row[0])


def replace_normalized_rows(connection, measurement_id, normalized):
    connection.execute(text("DELETE FROM Normalized_Property WHERE measurement_id = :id"),
                       {"id": measurement_id})
    rows = [{"id": measurement_id, "name": name, "value": normalized[name], "unit": unit}
            for name, unit in NORMALIZED_UNITS if normalized and name in normalized]
    if rows:
        connection.execute(text("""
            INSERT INTO Normalized_Property (measurement_id, property_name, value, unit)
            VALUES (:id, :name, :value, :unit)
        """), rows)


def snapshot(connection, measurement_id):
    """The full stored state of one measurement as a JSON string, or None."""
    row = connection.execute(text("""
        SELECT JSON_OBJECT(
            'measurement_id', measurement_id, 'structure_id', structure_id,
            'publication_id', publication_id, 'submitted_by', submitted_by,
            'review_status', review_status, 'grade', grade,
            'not_usable_reason_code', not_usable_reason_code,
            'reviewed_by', reviewed_by, 'reviewed_at', reviewed_at,
            'raw_properties', raw_properties, 'normalized_properties', normalized_properties)
        FROM Measurement WHERE measurement_id = :id
    """), {"id": measurement_id}).first()
    return None if row is None else row[0]


def record_audit(connection, measurement_id, action, before, after, user_id):
    connection.execute(text("""
        INSERT INTO Audit_Snapshot (table_name, record_id, action, before_state, after_state,
                                    changed_by)
        VALUES ('Measurement', :id, :action, CAST(:before AS JSON), CAST(:after AS JSON), :user_id)
    """), {"id": measurement_id, "action": action, "before": before, "after": after,
           "user_id": user_id})


# Columns for reading one submission with its structure and reference.
SUBMISSION_COLUMNS = """
    m.measurement_id, m.submitted_by, m.review_status, m.grade, m.not_usable_reason_code,
    rc.label AS reason_label, m.raw_properties, m.normalized_properties,
    m.created_at, m.updated_at, m.reviewed_at, reviewer.username AS reviewed_by,
    owner.username AS submitted_by_username,
    s.source_code, s.canonical_formula, s.composition_id, p.doi
"""
SUBMISSION_JOINS = """
    FROM Measurement m
    JOIN Structure s ON s.structure_id = m.structure_id
    JOIN Publication p ON p.publication_id = m.publication_id
    JOIN `User` owner ON owner.user_id = m.submitted_by
    LEFT JOIN `User` reviewer ON reviewer.user_id = m.reviewed_by
    LEFT JOIN Reason_Code rc ON rc.code = m.not_usable_reason_code
"""


def _json(value):
    if value is None or isinstance(value, dict):
        return value
    return json.loads(value)


def _timestamp(value):
    return None if value is None else value.isoformat() + "Z"


def submission_payload(row):
    m = row._mapping
    raw = _json(m["raw_properties"]) or {}
    normalized = _json(m["normalized_properties"])
    return {
        "_id": f"meas-{m['measurement_id']}",
        "synthetic": True,
        "review_status": m["review_status"],
        "grade": m["grade"],
        "not_usable_reason_code": m["not_usable_reason_code"],
        "grade_reason": m["reason_label"],
        "submitted_by": m["submitted_by_username"],
        "reviewed_by": m["reviewed_by"],
        "structure": {"structure_id": m["source_code"], "formula": m["canonical_formula"],
                      "material_id": None if m["composition_id"] is None
                      else f"comp-{m['composition_id']}"},
        "publication": {"doi": m["doi"], "fictional": True},
        "experimental": bool(raw.get("experimental", False)),
        "k1": raw.get("k1"),
        "curie_temperature": raw.get("curie_temperature"),
        "normalized_properties": {
            "k1_j_per_m3": normalized.get("k1_J_m3") if normalized else None,
            "k1_temperature_k": normalized.get("k1_temperature_K") if normalized else None,
            "k1_energy_j_per_fu": normalized.get("k1_energy_J_per_fu") if normalized else None,
            "status": None if normalized else "not_normalized"},
        "created_at": _timestamp(m["created_at"]),
        "updated_at": _timestamp(m["updated_at"]),
        "reviewed_at": _timestamp(m["reviewed_at"]),
    }


def load_submission(connection, measurement_id):
    return connection.execute(
        text(f"SELECT {SUBMISSION_COLUMNS} {SUBMISSION_JOINS} WHERE m.measurement_id = :id"),
        {"id": measurement_id}).first()


def history_payload(rows):
    entries = []
    for row in rows:
        m = row._mapping
        before, after = _json(m["before_state"]), _json(m["after_state"])
        entries.append({
            "action": m["action"],
            "changed_at": _timestamp(m["changed_at"]),
            "changed_by": m["changed_by"],
            "review_status": {"before": (before or {}).get("review_status"),
                              "after": (after or {}).get("review_status")},
            "grade": {"before": (before or {}).get("grade"), "after": (after or {}).get("grade")},
            "before": before,
            "after": after,
        })
    return entries
