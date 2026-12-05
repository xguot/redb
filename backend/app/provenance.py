"""Public, synthetic crystal metadata. Never return source files or account data."""

from sqlalchemy import bindparam, text


def structure_metadata(connection, cif_ids):
    """Batch metadata by CIF ID so each phase keeps its own values and authors."""
    if not cif_ids:
        return {}
    rows = connection.execute(text("""
        SELECT cm.id AS cif_id,
               cp.cell_length_a AS a, cp.cell_length_b AS b, cp.cell_length_c AS c,
               cp.cell_angle_alpha AS alpha, cp.cell_angle_beta AS beta,
               cp.cell_angle_gamma AS gamma, cp.cell_formula_units_Z AS formula_units,
               ed.cell_measurement_temperature AS temperature,
               ed.diffrn_measurement_device AS device,
               rd.computing_structure_solution AS solution,
               rd.computing_structure_refinement AS refinement,
               pd.publ_section_title AS title, pd.journal_year AS year,
               pd.journal_volume AS volume, pd.journal_page_first AS page_first,
               pd.journal_language AS language,
               sd.space_group_it_number AS space_group_number, sg.space_group_hm
        FROM cif_metadata cm
        LEFT JOIN cell_parameters cp ON cp.cif_id = cm.id
        LEFT JOIN experimental_details ed ON ed.cif_id = cm.id
        LEFT JOIN refinement_details rd ON rd.cif_id = cm.id
        LEFT JOIN publication_data pd ON pd.cif_id = cm.id
        LEFT JOIN symmetry_data sd ON sd.cif_id = cm.id
        LEFT JOIN Space_Groups sg ON sg.space_group_it_number = sd.space_group_it_number
        WHERE cm.id IN :ids ORDER BY cm.id
    """).bindparams(bindparam("ids", expanding=True)), {"ids": cif_ids})
    result = {}
    for row in rows:
        m = row._mapping
        result[m["cif_id"]] = {
            "synthetic": True,
            "cell": {k: m[k] for k in ("a", "b", "c", "alpha", "beta", "gamma", "formula_units")},
            "experiment": {k: m[k] for k in ("temperature", "device")},
            "refinement": {k: m[k] for k in ("solution", "refinement")},
            "citation": {k: m[k] for k in ("title", "year", "volume", "page_first", "language")},
            "symmetry": {"number": m["space_group_number"], "name": m["space_group_hm"]},
            "authors": [],
        }
    authors = connection.execute(text("""
        SELECT cif_id, author_name, author_address FROM author_data
        WHERE cif_id IN :ids ORDER BY cif_id, id
    """).bindparams(bindparam("ids", expanding=True)), {"ids": cif_ids})
    for cif_id, name, address in authors:
        result[cif_id]["authors"].append({"name": name, "affiliation": address})
    return result


def publication_authors(connection, publication_ids):
    if not publication_ids:
        return {}
    rows = connection.execute(text("""
        SELECT publication_id, author_name FROM Publication_Authors
        WHERE publication_id IN :ids ORDER BY publication_id, author_name
    """).bindparams(bindparam("ids", expanding=True)), {"ids": sorted(set(publication_ids))})
    result = {}
    for publication_id, name in rows:
        result.setdefault(publication_id, []).append(name)
    return result
