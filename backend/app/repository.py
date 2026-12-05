"""Parameterized SQL repository for the public catalog read API.

Public visibility: only measurements with review_status = 'approved' appear in
search, stats, details, and exports. Pending and rejected submissions never do.

ID conventions (stable strings, URL-safe):
  material     comp-<Composition.composition_id>   e.g. comp-12
  structure    <Structure.source_code>             e.g. SYN-000001
  measurement  meas-<Measurement.measurement_id>    e.g. meas-1
  crystal-field record  cfp-<symmetry_data_combined.id>
"""

import json
import re
import threading
import time

from sqlalchemy import bindparam, text

from .crystal import RARE_EARTHS, cell_volume, crystal_system, crystal_system_sql, expand_sites
from .db import dataset_revision
from .filters import SORTS, where_clause
from .provenance import publication_authors, structure_metadata

DATASET_LABEL = "SYNTHETIC DEMONSTRATION DATA"
MATERIAL_ID = re.compile(r"^comp-([1-9][0-9]{0,9})$")
GRADE_RANK = "CASE {col} WHEN 'A' THEN 1 WHEN 'B' THEN 2 WHEN 'C' THEN 3 WHEN 'Not usable' THEN 4 END"
RANK_GRADE = "CASE {col} WHEN 1 THEN 'A' WHEN 2 THEN 'B' WHEN 3 THEN 'C' WHEN 4 THEN 'Not usable' END"
# Keys in the seed's raw_properties JSON that are bookkeeping, not properties.
RAW_BOOKKEEPING = {"dataset", "synthetic", "experimental", "material_name", "canonical_formula"}

# One row per composition. The representative observation is the approved,
# usable (A/B/C) observation with the best grade, ties broken by lowest ID; its
# K1 and K1 temperature always come from that same observation. The
# representative structure is that observation's structure, or else the
# composition's lowest structure_id.
SUMMARY_SQL = f"""
WITH pub AS (
  SELECT m.measurement_id, m.structure_id, m.grade, s.composition_id
  FROM Measurement m JOIN Structure s ON s.structure_id = m.structure_id
  WHERE m.review_status = 'approved'
), counts AS (
  SELECT composition_id, COUNT(*) AS measurement_count,
         SUM(grade IN ('A', 'B', 'C')) AS usable_count,
         MIN({GRADE_RANK.format(col='grade')}) AS best_rank
  FROM pub GROUP BY composition_id
), ranked AS (
  SELECT composition_id, measurement_id, structure_id,
         ROW_NUMBER() OVER (PARTITION BY composition_id
                            ORDER BY {GRADE_RANK.format(col='grade')}, measurement_id) AS rn
  FROM pub WHERE grade IN ('A', 'B', 'C')
), structs AS (
  SELECT composition_id, COUNT(*) AS structure_count,
         MIN(structure_id) AS first_structure_id, MIN(source_database) AS source_database
  FROM Structure GROUP BY composition_id
), params AS (
  SELECT s.composition_id, COUNT(*) AS parameter_count
  FROM symmetry_data_combined sdc JOIN Structure s ON s.cif_id = sdc.cif_id
  GROUP BY s.composition_id
), elements AS (
  SELECT composition_id, GROUP_CONCAT(element_symbol ORDER BY element_symbol) AS element_list
  FROM Composition_Element GROUP BY composition_id
)
SELECT c.composition_id,
       CONCAT('comp-', c.composition_id) AS material_id,
       c.canonical_formula AS formula,
       elements.element_list,
       COALESCE(counts.measurement_count, 0) AS measurement_count,
       COALESCE(counts.usable_count, 0) AS usable_count,
       {RANK_GRADE.format(col='counts.best_rank')} AS grade,
       COALESCE(structs.structure_count, 0) AS structure_count,
       COALESCE(params.parameter_count, 0) AS parameter_count,
       structs.source_database,
       ranked.measurement_id AS rep_measurement_id,
       st.source_code AS structure_code,
       {crystal_system_sql('st.space_group_it_number')} AS crystal_system,
       st.space_group_it_number AS space_group_number,
       sg.space_group_hm AS space_group,
       st.a, st.b, st.c, st.alpha, st.beta, st.gamma,
       k1.value AS k1,
       kt.value AS temperature
FROM Composition c
LEFT JOIN counts ON counts.composition_id = c.composition_id
LEFT JOIN ranked ON ranked.composition_id = c.composition_id AND ranked.rn = 1
LEFT JOIN structs ON structs.composition_id = c.composition_id
LEFT JOIN params ON params.composition_id = c.composition_id
LEFT JOIN elements ON elements.composition_id = c.composition_id
LEFT JOIN Structure st
  ON st.structure_id = COALESCE(ranked.structure_id, structs.first_structure_id)
LEFT JOIN Space_Groups sg ON sg.space_group_it_number = st.space_group_it_number
LEFT JOIN Normalized_Property k1
  ON k1.measurement_id = ranked.measurement_id AND k1.property_name = 'k1_J_m3'
LEFT JOIN Normalized_Property kt
  ON kt.measurement_id = ranked.measurement_id AND kt.property_name = 'k1_temperature_K'
"""


def _int(value):
    return None if value is None else int(value)


def _float(value):
    return None if value is None else float(value)


def _summary_item(row):
    m = row._mapping
    rep_has_k1 = m["k1"] is not None
    return {
        "_id": m["material_id"],
        "formula": m["formula"],
        "elements": (m["element_list"] or "").split(",") if m["element_list"] else [],
        "crystal_system": m["crystal_system"],
        "space_group": m["space_group"],
        "structure_id": m["structure_code"],
        "k1": _float(m["k1"]),
        "temperature": _float(m["temperature"]),
        # Set when a representative observation exists but has no normalized
        # values; the raw value is still shown on the detail page.
        "normalization_status": None if rep_has_k1 or m["rep_measurement_id"] is None
        else "not_normalized",
        "grade": m["grade"],
        "measurement_count": int(m["measurement_count"]),
        "usable_count": int(m["usable_count"]),
        "structure_count": int(m["structure_count"]),
        "volume": cell_volume(*(_float(m[k]) for k in ("a", "b", "c", "alpha", "beta", "gamma"))),
        "synthetic": True,
    }


def search(connection, filters, paginate=True):
    where, params = where_clause(filters)
    base = f"SELECT * FROM ({SUMMARY_SQL}) AS summary WHERE {where}"
    total = connection.execute(text(f"SELECT COUNT(*) FROM ({base}) AS counted"), params).scalar_one()
    query = f"{base} ORDER BY {SORTS[filters.sort]}"
    if paginate:
        query += " LIMIT :limit OFFSET :offset"
        params = {**params, "limit": filters.page_size,
                  "offset": (filters.page - 1) * filters.page_size}
    rows = connection.execute(text(query), params).all()
    return {"total": int(total), "page": filters.page, "page_size": filters.page_size,
            "items": [_summary_item(row) for row in rows]}


# Statistics are cached per process and invalidated by Dataset_Version.revision,
# which Measurement triggers bump on every insert/update/delete. Each request
# still reads the revision, so all Cloud Run instances refresh after a write.
_stats_cache = {"revision": None, "at": 0.0, "value": None}
_stats_lock = threading.Lock()


def stats(connection, cache_seconds=30):
    revision = dataset_revision(connection)
    with _stats_lock:
        cached = _stats_cache["value"]
        if (cached is not None and _stats_cache["revision"] == revision
                and time.monotonic() - _stats_cache["at"] < cache_seconds):
            return cached
    value = _compute_stats(connection, revision)
    with _stats_lock:
        _stats_cache.update(revision=revision, at=time.monotonic(), value=value)
    return value


def clear_stats_cache():
    with _stats_lock:
        _stats_cache.update(revision=None, at=0.0, value=None)


def _compute_stats(connection, revision):
    counts = connection.execute(text("""
        SELECT (SELECT COUNT(*) FROM Composition) AS materials,
               (SELECT COUNT(*) FROM Structure WHERE source_database = 'SYNTHETIC') AS structures,
               (SELECT COUNT(*) FROM Measurement WHERE review_status = 'approved') AS measurements,
               (SELECT COUNT(*) FROM Publication) AS publications
    """)).one()._mapping
    all_elements = {row[0]: int(row[1]) for row in connection.execute(text(
        "SELECT element_symbol, COUNT(*) FROM Composition_Element "
        "GROUP BY element_symbol ORDER BY element_symbol"))}
    systems = {}
    for name, count in connection.execute(text(
            f"SELECT crystal_system, COUNT(*) FROM ({SUMMARY_SQL}) AS summary "
            "GROUP BY crystal_system ORDER BY crystal_system")):
        systems[name or "Unknown"] = int(count)
    grades = {grade: 0 for grade in ("A", "B", "C", "Not usable")}
    for grade, count in connection.execute(text(
            "SELECT grade, COUNT(*) FROM Measurement WHERE review_status = 'approved' "
            "GROUP BY grade")):
        if grade in grades:
            grades[grade] = int(count)
    version = connection.execute(text(
        "SELECT version_key, seed_hash, applied_at FROM Dataset_Version WHERE version_id = 1"
    )).first()
    return {
        "materials": int(counts["materials"]),
        "structures": int(counts["structures"]),
        "measurements": int(counts["measurements"]),
        "publications": int(counts["publications"]),
        "elements": {e: all_elements[e] for e in RARE_EARTHS if e in all_elements},
        "all_elements": all_elements,
        "crystal_systems": systems,
        "grades": grades,
        "provenance": {
            "dataset": DATASET_LABEL,
            "synthetic": True,
            "version_key": version[0] if version else None,
            "seed_sha256": version[1] if version else None,
            "generated_at": version[2].isoformat() + "Z" if version and version[2] else None,
            "revision": revision,
        },
    }


def _clean_raw_properties(raw):
    cleaned = {}
    for key, value in (raw or {}).items():
        if key in RAW_BOOKKEEPING:
            continue
        if isinstance(value, dict):
            value = dict(value)
            if "temperature_K" in value:
                value["temperature"] = value.pop("temperature_K")
        cleaned[key] = value
    cleaned.setdefault("k1", {"value": None, "units": None})
    return cleaned


def material_detail(connection, material_id):
    """Return the detail payload, or None when the ID is unknown."""
    match = MATERIAL_ID.match(material_id)
    if not match:
        return None
    composition_id = int(match.group(1))
    row = connection.execute(
        text(f"SELECT * FROM ({SUMMARY_SQL}) AS summary WHERE composition_id = :cid"),
        {"cid": composition_id}).first()
    if row is None:
        return None
    summary = _summary_item(row)

    structures = connection.execute(text("""
        SELECT s.structure_id, s.cif_id, s.source_code, s.source_database, s.canonical_formula,
               s.space_group_it_number, s.prototype, s.a, s.b, s.c, s.alpha, s.beta, s.gamma,
               sg.space_group_hm, cm.chemical_formula_structural
        FROM Structure s
        LEFT JOIN Space_Groups sg ON sg.space_group_it_number = s.space_group_it_number
        LEFT JOIN cif_metadata cm ON cm.id = s.cif_id
        WHERE s.composition_id = :cid ORDER BY s.structure_id
    """), {"cid": composition_id}).all()
    cif_ids = [r._mapping["cif_id"] for r in structures]
    metadata_by_cif = structure_metadata(connection, cif_ids)
    sites_by_cif, ops_by_cif = {}, {}
    if cif_ids:
        for r in connection.execute(text("""
                SELECT cif_id, atom_site_label, atom_site_type_symbol, atom_site_fract_x,
                       atom_site_fract_y, atom_site_fract_z, atom_site_occupancy
                FROM atom_site_data WHERE cif_id IN :ids ORDER BY id
            """).bindparams(bindparam("ids", expanding=True)), {"ids": cif_ids}):
            m = r._mapping
            sites_by_cif.setdefault(m["cif_id"], []).append({
                "label": m["atom_site_label"], "element": m["atom_site_type_symbol"],
                "coords": [_float(m["atom_site_fract_x"]), _float(m["atom_site_fract_y"]),
                           _float(m["atom_site_fract_z"])],
                "occupancy": _float(m["atom_site_occupancy"]),
            })
        for r in connection.execute(text("""
                SELECT cif_id, symmetry_equiv_pos_as_xyz FROM symmetry_positions
                WHERE cif_id IN :ids ORDER BY id
            """).bindparams(bindparam("ids", expanding=True)), {"ids": cif_ids}):
            ops_by_cif.setdefault(r[0], []).append(r[1])

    structure_payload = []
    code_by_structure_id = {}
    for r in structures:
        m = r._mapping
        code_by_structure_id[m["structure_id"]] = m["source_code"]
        sites = sites_by_cif.get(m["cif_id"], [])
        complete = bool(sites) and None not in (m["a"], m["b"], m["c"])
        lattice = {k: _float(m[k]) for k in ("a", "b", "c", "alpha", "beta", "gamma")}
        lattice["volume"] = cell_volume(*lattice.values())
        structure_payload.append({
            "_id": m["source_code"],
            "status": None if complete else "metadata_only",
            "database_source": m["source_database"],
            "database_code": m["source_code"],
            "synthetic": True,
            "synthetic_metadata": metadata_by_cif.get(m["cif_id"]),
            "composition": {"canonical_formula": m["canonical_formula"],
                            "structural_formula": m["chemical_formula_structural"]},
            "phase": {"crystal_system": crystal_system(m["space_group_it_number"]),
                      "space_group_number": m["space_group_it_number"],
                      "space_group_hm": m["space_group_hm"],
                      "prototype_structure": m["prototype"]},
            "lattice": lattice,
            "sites": sites,
            "expanded_sites": expand_sites(sites, ops_by_cif.get(m["cif_id"], [])) if sites else [],
            "symmetry_operations": ops_by_cif.get(m["cif_id"], []),
            "source_warnings": [] if complete else ["missing_geometry"],
        })

    measurements = connection.execute(text(f"""
        SELECT m.measurement_id, m.structure_id, m.grade, m.not_usable_reason_code,
               rc.label AS reason_label, m.raw_properties, m.publication_id, p.doi,
               MAX(CASE WHEN n.property_name = 'k1_J_m3' THEN n.value END) AS k1_j_per_m3,
               MAX(CASE WHEN n.property_name = 'k1_temperature_K' THEN n.value END) AS k1_temperature_k
        FROM Measurement m
        JOIN Structure s ON s.structure_id = m.structure_id
        LEFT JOIN Publication p ON p.publication_id = m.publication_id
        LEFT JOIN Reason_Code rc ON rc.code = m.not_usable_reason_code
        LEFT JOIN Normalized_Property n ON n.measurement_id = m.measurement_id
        WHERE s.composition_id = :cid AND m.review_status = 'approved'
        GROUP BY m.measurement_id, m.structure_id, m.grade, m.not_usable_reason_code,
                 rc.label, m.raw_properties, m.publication_id, p.doi
        ORDER BY {GRADE_RANK.format(col='m.grade')}, m.measurement_id
    """), {"cid": composition_id}).all()
    measurement_payload = []
    publications = set()
    authors_by_publication = publication_authors(
        connection, [r._mapping["publication_id"] for r in measurements])
    for r in measurements:
        m = r._mapping
        raw = json.loads(m["raw_properties"]) if isinstance(m["raw_properties"], str) \
            else (m["raw_properties"] or {})
        if m["publication_id"] is not None:
            publications.add(m["publication_id"])
        normalized = m["k1_j_per_m3"] is not None
        measurement_payload.append({
            "_id": f"meas-{m['measurement_id']}",
            "experimental": bool(raw.get("experimental", False)),
            "synthetic": True,
            "structure_ref": {"structure_id": code_by_structure_id.get(m["structure_id"]),
                              "available": m["structure_id"] in code_by_structure_id,
                              "is_surrogate": False},
            "quality": {"assigned_grade": m["grade"],
                        "grade_reason": m["reason_label"],
                        "not_usable_reason_code": m["not_usable_reason_code"]},
            "raw_properties": _clean_raw_properties(raw),
            "normalized_properties": {"k1_j_per_m3": _float(m["k1_j_per_m3"]),
                                      "k1_temperature_k": _float(m["k1_temperature_k"]),
                                      "status": None if normalized else "not_normalized"},
            # Fictional reference ID (synthetic:publication:NNNNNN). Never a DOI link.
            "publication": {"doi": m["doi"], "fictional": True,
                            "authors": authors_by_publication.get(m["publication_id"], [])}
            if m["doi"] else None,
        })

    parameter_rows = connection.execute(text("""
        SELECT sdc.id, sdc.cif_id, sdc.U_value, s.source_code, s.canonical_formula, pg.point_group
        FROM symmetry_data_combined sdc
        JOIN Structure s ON s.cif_id = sdc.cif_id
        LEFT JOIN point_group_symmetry pg ON pg.cif_id = sdc.cif_id
        WHERE s.composition_id = :cid ORDER BY sdc.id
    """), {"cid": composition_id}).all()
    terms = {"A": {}, "B": {}}
    sdc_ids = [r[0] for r in parameter_rows]
    if sdc_ids:
        for side, table in (("A", "Symmetry_Combined_A_terms"), ("B", "Symmetry_Combined_B_terms")):
            for sdc_id, label, value in connection.execute(text(
                    f"SELECT sdc_id, term_label, value FROM `{table}` "
                    "WHERE sdc_id IN :ids ORDER BY sdc_id, term_label"
                    ).bindparams(bindparam("ids", expanding=True)), {"ids": sdc_ids}):
                terms[side].setdefault(sdc_id, {})[label] = _float(value)
    parameters = [{
        "_id": f"cfp-{r[0]}",
        "reported_formula": r[4],
        "u_value": _float(r[2]),
        "point_group": r[5],
        "structure_id": r[3],
        "link_status": "linked",
        "source_cif_id": r[1],
        "A_terms": terms["A"].get(r[0], {}),
        "B_terms": terms["B"].get(r[0], {}),
    } for r in parameter_rows]

    return {
        **summary,
        "dataset": DATASET_LABEL,
        "rare_earths": [e for e in summary["elements"] if e in RARE_EARTHS],
        "publication_count": len(publications),
        "structures": structure_payload,
        "measurements": measurement_payload,
        "crystal_field_parameters": parameters,
    }


READINESS_MIGRATIONS = 10


def readiness(connection):
    """Return a list of failed readiness checks (empty means ready). Never writes."""
    problems = []
    applied = connection.execute(text("SELECT COUNT(*) FROM schema_migrations")).scalar_one()
    if int(applied) < READINESS_MIGRATIONS:
        problems.append(f"migrations applied {applied}/{READINESS_MIGRATIONS}")
    marker = connection.execute(text(
        "SELECT version_key FROM Dataset_Version WHERE version_id = 1")).first()
    if marker is None or not str(marker[0]).startswith("synthetic-demo"):
        problems.append("synthetic dataset marker missing")
    return problems
