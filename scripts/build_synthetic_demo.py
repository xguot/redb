#!/usr/bin/env python3
"""Build an independent, deterministic SQL demo without reading source datasets.

Only the repository-owned table definitions in db/mysql/01_schema.sql are read.
All structures, observations, people, and references are synthetic fixtures.
"""

import argparse
from collections import Counter
from decimal import Decimal
from functools import reduce
import hashlib
import json
import math
from pathlib import Path
import random
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db/mysql/01_schema.sql"
DEFAULT_OUTPUT = ROOT / "db/demo/synthetic_demo.sql"
GENERATOR_VERSION = 2
RARE_EARTHS = "Sc Y La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu".split()
PARTNERS = "Fe Co Ni Mn Cu Zn".split()
IDENTITY = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def matrix(*rows):
    return tuple(tuple(row) for row in rows)


# Elementary rotation groups, constructed mathematically rather than from CIFs.
GROUPS = (
    (1, "P1", "1", "Triclinic", "aP", (IDENTITY,)),
    (3, "P2", "2", "Monoclinic", "mP", (
        IDENTITY, matrix((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
    )),
    (16, "P222", "222", "Orthorhombic", "oP", (
        IDENTITY, matrix((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
        matrix((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
        matrix((1, 0, 0), (0, -1, 0), (0, 0, -1)),
    )),
    (75, "P4", "4", "Tetragonal", "tP", (
        IDENTITY, matrix((0, -1, 0), (1, 0, 0), (0, 0, 1)),
        matrix((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
        matrix((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
    )),
    (143, "P3", "3", "Trigonal", "hP", (
        IDENTITY, matrix((0, -1, 0), (1, -1, 0), (0, 0, 1)),
        matrix((-1, 1, 0), (-1, 0, 0), (0, 0, 1)),
    )),
    (168, "P6", "6", "Hexagonal", "hP", (
        IDENTITY, matrix((1, -1, 0), (1, 0, 0), (0, 0, 1)),
        matrix((0, -1, 0), (1, -1, 0), (0, 0, 1)),
        matrix((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
        matrix((-1, 1, 0), (-1, 0, 0), (0, 0, 1)),
        matrix((0, 1, 0), (-1, 1, 0), (0, 0, 1)),
    )),
    (195, "P23", "23", "Cubic", "cP", tuple(
        tuple(tuple(signs[row] * int(col == permutation[row]) for col in range(3))
              for row in range(3))
        for permutation in ((0, 1, 2), (2, 0, 1), (1, 2, 0))
        for signs in ((1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1))
    )),
)


def xyz(operation):
    def expression(row):
        text = "".join(("+" if coefficient > 0 else "-") + symbol
                       for coefficient, symbol in zip(row, "xyz") if coefficient)
        return text.lstrip("+") or "0"
    return ",".join(expression(row) for row in operation)


def volume(cell):
    a, b, c, alpha, beta, gamma = cell
    ca, cb, cg = (math.cos(math.radians(angle)) for angle in (alpha, beta, gamma))
    return a * b * c * math.sqrt(1 + 2 * ca * cb * cg - ca * ca - cb * cb - cg * cg)


def make_cell(system, rng):
    a, b, c = (round(rng.uniform(4.0, 10.0), 6) for _ in range(3))
    angles = (90.0, 90.0, 90.0)
    if system == "Triclinic":
        angles = (78.0, 83.0, 97.0)
    elif system == "Monoclinic":
        angles = (90.0, round(rng.uniform(100.0, 120.0), 6), 90.0)
    elif system in ("Tetragonal", "Trigonal", "Hexagonal"):
        b = a
        if system in ("Trigonal", "Hexagonal"):
            angles = (90.0, 90.0, 120.0)
    elif system == "Cubic":
        b = c = a
    return (a, b, c, *angles)


def fractional_sites(elements, operations, rng):
    """Use a prime integer grid to reject special positions and collisions."""
    occupied = set()
    sites = []
    for element in elements:
        for _ in range(1000):
            position = tuple(rng.randrange(1, 997) for _ in range(3))
            orbit = {tuple(sum(row[j] * position[j] for j in range(3)) % 997
                           for row in operation) for operation in operations}
            if len(orbit) == len(operations) and not orbit.intersection(occupied):
                occupied.update(orbit)
                sites.append((element, *(round(v / 997, 9) for v in position)))
                break
        else:
            raise ValueError("Unable to generate distinct general positions")
    return sites


def build_dataset(structures, measurements, publications, seed):
    if min(structures, measurements, publications) < 1:
        raise ValueError("Record counts must be positive")
    rng = random.Random(seed)
    tables = {}

    def table(name, columns):
        rows = []
        tables[name] = (tuple(columns.split()), rows)
        return rows

    metadata = table("cif_metadata", "id audit_creation_date audit_creation_method chemical_formula_structural chemical_formula_sum chemical_name_mineral chemical_compound_source chemical_name_structure_type database_code_PCD")
    atoms = table("atom_site_data", "id cif_id atom_site_label atom_site_type_symbol atom_site_symmetry_multiplicity atom_site_fract_x atom_site_fract_y atom_site_fract_z atom_site_occupancy")
    authors = table("author_data", "id cif_id author_name author_address")
    cells = table("cell_parameters", "id cif_id cell_length_a cell_length_b cell_length_c cell_angle_alpha cell_angle_beta cell_angle_gamma cell_formula_units_Z")
    experiments = table("experimental_details", "id cif_id cell_measurement_temperature diffrn_measurement_device")
    points = table("point_group_symmetry", "id cif_id point_group")
    citations = table("publication_data", "id cif_id publ_section_title journal_year journal_volume journal_page_first journal_language")
    refinements = table("refinement_details", "id cif_id computing_structure_solution computing_structure_refinement")
    groups = table("Space_Groups", "space_group_it_number space_group_hm")
    symmetry = table("symmetry_data", "id cif_id space_group_it_number")
    positions = table("symmetry_positions", "id cif_id symmetry_equiv_pos_site_id symmetry_equiv_pos_as_xyz")
    fields = table("symmetry_data_combined", "id cif_id U_value")
    a_terms = table("Symmetry_Combined_A_terms", "sdc_id term_label value")
    b_terms = table("Symmetry_Combined_B_terms", "sdc_id term_label value")
    users = table("User", "user_id username email password_hash role")
    crystals = table("Structure", "structure_id cif_id canonical_formula source_database source_code space_group_it_number prototype pearson_symbol a b c alpha beta gamma Z cif_path")
    papers = table("Publication", "publication_id doi title journal volume page_first year")
    paper_authors = table("Publication_Authors", "publication_id author_name")
    observations = table("Measurement", "measurement_id structure_id publication_id submitted_by grade match_index_4648 raw_properties normalized_properties not_usable_reason_code")

    for user_id, (name, role) in enumerate((
        ("etl_system", "curator"), ("demo_curator", "curator"),
        ("demo_researcher_1", "researcher"), ("demo_researcher_2", "researcher"),
        ("demo_viewer", "viewer"),
    ), 1):
        users.append((user_id, name, name + "@synthetic.invalid",
                      "!DISABLED_SYNTHETIC_FIXTURE_ACCOUNT", role))
    for group in GROUPS:
        groups.append(group[:2])
    for paper_id in range(1, publications + 1):
        papers.append((paper_id, f"synthetic:publication:{paper_id:06d}",
                       f"Synthetic reference {paper_id:06d}; fictional, no research source",
                       "SYNTHETIC DEMO REFERENCES", "demo", str(paper_id), "2000"))
        for suffix in ("A", "B"):
            paper_authors.append((paper_id, f"Synthetic Author {paper_id:06d} {suffix}"))

    formulas = {}
    volumes_per_fu = {}
    crystal_systems = Counter()
    for crystal_id in range(1, structures + 1):
        family = (crystal_id - 1) % (len(RARE_EARTHS) * len(PARTNERS))
        counts = {RARE_EARTHS[family % len(RARE_EARTHS)]: 1 + family % 2,
                  PARTNERS[family // len(RARE_EARTHS)]: 1 + family % 4}
        if family % 3 == 0:
            counts["B"] = 1
        divisor = reduce(math.gcd, counts.values())
        formula = "".join(element + (str(n // divisor) if n // divisor != 1 else "")
                          for element, n in sorted(counts.items()))
        group = GROUPS[(crystal_id - 1) % len(GROUPS)]
        number, hm, point_group, system, pearson, operations = group
        cell = make_cell(system, rng)
        z = divisor * len(operations)
        elements = [element for element, n in sorted(counts.items()) for _ in range(n)]
        sites = fractional_sites(elements, operations, rng)
        formulas[crystal_id] = formula
        # Quantize libm-derived geometry before serializing it or deriving energy.
        # Decimal arithmetic below avoids platform-specific last-bit differences.
        volumes_per_fu[crystal_id] = round(volume(cell) / z, 6)
        crystal_systems[system] += 1
        metadata.append((crystal_id, "2000-01-01", f"Independent synthetic generator v{GENERATOR_VERSION}; seed={seed}",
                         formula, formula, f"Synthetic demo structure {crystal_id:06d}",
                         "SYNTHETIC DEMONSTRATION DATA; NO EXPERIMENTAL SOURCE", f"Synthetic {system} geometry", None))
        crystals.append((crystal_id, crystal_id, formula, "SYNTHETIC", f"SYN-{crystal_id:06d}",
                         number, f"SYNTHETIC {system}", pearson + str(len(sites) * len(operations)),
                         *cell, z, None))
        cells.append((crystal_id, crystal_id, *cell, z))
        points.append((crystal_id, crystal_id, point_group))
        symmetry.append((crystal_id, crystal_id, number))
        experiments.append((crystal_id, crystal_id, "Synthetic 300 K", "SYNTHETIC; no experiment performed"))
        refinements.append((crystal_id, crystal_id, "Independent mathematical geometry generator",
                            "SYNTHETIC; no refinement performed"))
        reference_id = 1 + (crystal_id - 1) % publications
        citations.append((crystal_id, crystal_id, f"Synthetic structure reference {reference_id:06d}; fictional",
                          "2000", "demo", str(reference_id), "English"))
        for suffix in ("A", "B"):
            authors.append((len(authors) + 1, crystal_id,
                            f"Synthetic Author {reference_id:06d} {suffix}", "SYNTHETIC; no real institution"))
        for site_number, (element, x, y, z_fraction) in enumerate(sites, 1):
            atoms.append((len(atoms) + 1, crystal_id, f"{element}{site_number}", element,
                          len(operations), x, y, z_fraction, 1.0))
        for operation_number, operation in enumerate(operations, 1):
            positions.append((len(positions) + 1, crystal_id, str(operation_number), xyz(operation)))

    for field_id in range(1, min(32, structures) + 1):
        fields.append((field_id, field_id, float(2 + field_id % 5)))
        for label in ("20", "22", "40", "44", "60", "66"):
            a_terms.append((field_id, "A" + label, round(rng.uniform(-1, 1), 6)))
            b_terms.append((field_id, "B" + label, round(rng.uniform(-1, 1), 6)))

    grade_cycle = ("A", "B", "C", "C", "C", "Not usable")
    family_count = min(structures, len(RARE_EARTHS) * len(PARTNERS))
    measured_family_count = max(1, family_count * 3 // 4)
    measured_pool = [identity for identity in range(1, structures + 1)
                     if (identity - 1) % (len(RARE_EARTHS) * len(PARTNERS)) < measured_family_count]
    observed_structures = set()
    grade_counts = Counter()
    normalized_count = 0
    for measurement_id in range(1, measurements + 1):
        crystal_id = measured_pool[(measurement_id - 1) % len(measured_pool)]
        observed_structures.add(crystal_id)
        grade = grade_cycle[(measurement_id - 1) % len(grade_cycle)]
        temperature = float(100 + measurement_id % 501)
        k1_mj_m3 = round(rng.uniform(-2.0, 12.0), 6)
        raw = {"synthetic": True, "dataset": f"synthetic-demo-v{GENERATOR_VERSION}", "experimental": False,
               "canonical_formula": formulas[crystal_id],
               "material_name": f"Synthetic demo structure {crystal_id:06d}",
               "k1": {"value": k1_mj_m3, "units": "MJ/m^3", "temperature_K": temperature},
               "curie_temperature": {"value": 300 + measurement_id % 701, "units": "K"}}
        normalized = None
        if grade != "Not usable" and measurement_id % 11:
            k1_si = round(k1_mj_m3 * 1_000_000, 6)
            normalized = {"synthetic": True, "k1_J_m3": k1_si, "k1_abs_J_m3": abs(k1_si),
                          "k1_temperature_K": temperature,
                          "k1_volume_per_fu_A3": volumes_per_fu[crystal_id],
                          "k1_energy_J_per_fu": float(Decimal(str(k1_si)) * Decimal(str(volumes_per_fu[crystal_id])) * Decimal("1e-30"))}
            normalized_count += 1
        reason = f"#{1 + measurement_id % 11:02d}" if grade == "Not usable" else None
        owner = (1, 1, 1, 3, 4)[(measurement_id - 1) % 5]
        observations.append((measurement_id, crystal_id, 1 + (measurement_id - 1) % publications,
                             owner, grade, measurement_id, json.dumps(raw, sort_keys=True, separators=(",", ":")),
                             json.dumps(normalized, sort_keys=True, separators=(",", ":")) if normalized else None, reason))
        grade_counts[grade] += 1

    validate_dataset(tables)
    summary = {"table_counts": {name: len(rows) for name, (_, rows) in tables.items()},
               "composition_count": len(set(formulas.values())), "grade_counts": dict(sorted(grade_counts.items())),
               "crystal_system_counts": dict(sorted(crystal_systems.items())),
               "normalized_measurements": normalized_count,
               "structure_only_count": structures - len(observed_structures),
               "structure_only_compositions": len(set(formulas.values()) - {formulas[identity] for identity in observed_structures})}
    return tables, summary


def validate_dataset(tables):
    """Check relational invariants before serializing SQL with FK checks enabled."""
    records = {name: [dict(zip(columns, row)) for row in rows] for name, (columns, rows) in tables.items()}
    for name, (columns, rows) in tables.items():
        if any(len(row) != len(columns) for row in rows):
            raise ValueError(f"Column count mismatch in {name}")
    keys = {"User": "user_id", "Structure": "structure_id", "Publication": "publication_id",
            "Measurement": "measurement_id", "Space_Groups": "space_group_it_number"}
    for name in records:
        if name not in ("Publication_Authors", "Symmetry_Combined_A_terms", "Symmetry_Combined_B_terms"):
            key = keys.get(name, "id")
            values = [row[key] for row in records[name]]
            if len(set(values)) != len(values):
                raise ValueError(f"Duplicate primary key in {name}")
    references = {name: {row[keys.get(name, "id")] for row in rows}
                  for name, rows in records.items() if name not in ("Publication_Authors", "Symmetry_Combined_A_terms", "Symmetry_Combined_B_terms")}
    for name, rows in records.items():
        for row in rows:
            for field, parent in (("cif_id", "cif_metadata"), ("structure_id", "Structure"),
                                  ("publication_id", "Publication"), ("submitted_by", "User"),
                                  ("sdc_id", "symmetry_data_combined"), ("space_group_it_number", "Space_Groups")):
                if field in row and row[field] not in references[parent]:
                    raise ValueError(f"Broken {name}.{field} reference")
    for row in records["Measurement"]:
        raw = json.loads(row["raw_properties"])
        normalized = json.loads(row["normalized_properties"]) if row["normalized_properties"] else None
        if not raw.get("synthetic") or (normalized is not None and not normalized.get("synthetic")):
            raise ValueError("Missing synthetic marker")
        if (row["grade"] == "Not usable") != bool(row["not_usable_reason_code"]):
            raise ValueError("Inconsistent grade/reason")
        if normalized and not math.isclose(normalized["k1_J_m3"], raw["k1"]["value"] * 1_000_000, abs_tol=1e-6):
            raise ValueError("Inconsistent normalized K1")


def sql_value(value):
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Non-finite SQL number")
        return repr(value)
    # Generated strings never contain backslashes, keeping JSON portable across SQL modes.
    if "\\" in value:
        raise ValueError("Unexpected backslash in synthetic string")
    return "'" + value.replace("'", "''") + "'"


def render_sql(tables, schema_text, database, seed):
    if not re.fullmatch(r"[a-z][a-z0-9_]*_demo", database):
        raise ValueError("Demo database names must end in _demo and use lowercase letters, digits, or underscores")
    definitions = re.findall(r"(?ms)^CREATE TABLE `([^`]+)` (.*?);", schema_text)
    if [name for name, _ in definitions] != list(tables):
        raise ValueError("Schema table definitions changed; review the generator before regenerating")
    parts = ["-- SYNTHETIC DEMONSTRATION DATA. NOT EXPERIMENTAL RESULTS.",
             "-- All record values and geometry were generated independently; no licensed dataset was read.",
             "-- No Pearson/ICSD identifiers, real DOIs, raw CIF files, or working user passwords.",
             f"-- Generator version {GENERATOR_VERSION}; deterministic seed {seed}.",
             "-- Import into a fresh demo database. No tables are dropped and FK checks stay enabled.",
             "SET NAMES utf8mb4;", "SET time_zone = '+00:00';",
             f"CREATE DATABASE IF NOT EXISTS `{database}` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;",
             f"USE `{database}`;", ""]
    parts.extend(f"CREATE TABLE `{name}` {definition};\n" for name, definition in definitions)
    parts.append("START TRANSACTION;")
    for name, (columns, rows) in tables.items():
        column_sql = ", ".join(f"`{column}`" for column in columns)
        for start in range(0, len(rows), 250):
            tuples = ["(" + ", ".join(sql_value(value) for value in row) + ")" for row in rows[start:start + 250]]
            parts.append(f"INSERT INTO `{name}` ({column_sql}) VALUES\n" + ",\n".join(tuples) + ";")
    parts.extend(("COMMIT;", ""))
    return "\n".join(parts).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--structures", type=int, default=3311)
    parser.add_argument("--measurements", type=int, default=4648)
    parser.add_argument("--publications", type=int, default=1232)
    parser.add_argument("--seed", type=int, default=4750)
    parser.add_argument("--database", default="rareeart_demo")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="Verify committed output without writing files")
    args = parser.parse_args()
    try:
        schema_bytes = SCHEMA.read_bytes()
        tables, summary = build_dataset(args.structures, args.measurements, args.publications, args.seed)
        sql = render_sql(tables, schema_bytes.decode("utf-8"), args.database, args.seed)
    except ValueError as error:
        parser.error(str(error))
    manifest = {"synthetic": True, "generator_version": GENERATOR_VERSION, "seed": args.seed,
                "database": args.database, "schema_sha256": hashlib.sha256(schema_bytes).hexdigest(),
                "sql_sha256": hashlib.sha256(sql).hexdigest(), "sql_bytes": len(sql), **summary}
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    manifest_path = args.output.with_suffix(".json")
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != sql or not manifest_path.is_file() or manifest_path.read_bytes() != manifest_bytes:
            print("Synthetic demo output is missing or stale; run the generator without --check.", file=sys.stderr)
            return 1
        print("Synthetic SQL and manifest match deterministic generation.")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(sql)
        manifest_path.write_bytes(manifest_bytes)
        print(f"Wrote {args.output} ({len(sql):,} bytes / {len(sql) / 1_000_000:.2f} MB)")
        print(f"Wrote {manifest_path}")
    print(f"Structures: {args.structures:,}; measurements: {args.measurements:,}; fictional references: {args.publications:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
