#!/usr/bin/env python3
"""Emit synthetic lookup rows for the migrated application tables.

Rebuild the committed dataset deterministically with the repository generator,
then emit idempotent INSERT statements that populate Composition,
Composition_Element, Normalized_Property, and Dataset_Version after the
migrations are applied. The output matches the committed seed because the
generator is deterministic and the manifest is checked first.

element_count records the total atoms per formula unit. Use --check to
verify determinism against the manifest without emitting SQL, and --apply to
pipe the SQL into the mysql client instead of printing it.
"""

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "scripts/build_synthetic_demo.py"
MANIFEST = ROOT / "db/demo/synthetic_demo.json"
FORMULA = re.compile(r"([A-Z][a-z]?)(\d*)")
NORMALIZED_UNITS = (
    ("k1_J_m3", "J/m^3"),
    ("k1_abs_J_m3", "J/m^3"),
    ("k1_temperature_K", "K"),
    ("k1_volume_per_fu_A3", "A^3"),
    ("k1_energy_J_per_fu", "J"),
)


def load_generator():
    """Load the synthetic generator module without executing its main."""
    spec = importlib.util.spec_from_file_location("synthetic_demo", GENERATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def records(tables, name):
    """Return rows of one generator table as dictionaries."""
    columns, rows = tables[name]
    return [dict(zip(columns, row)) for row in rows]


def parse_formula(formula):
    """Parse a generator-style formula into sorted element count pairs."""
    pairs = []
    for symbol, count_text in FORMULA.findall(formula):
        pairs.append((symbol, int(count_text) if count_text else 1))
    rebuilt = "".join(
        symbol + (str(count) if count != 1 else "") for symbol, count in pairs
    )
    if not pairs or rebuilt != formula:
        raise ValueError(f"Cannot parse formula {formula!r}")
    return sorted(pairs)


def render_compositions(demo, tables):
    """Render INSERTs for Composition and Composition_Element."""
    formulas = sorted({row["canonical_formula"] for row in records(tables, "Structure")})
    parts = []
    for start in range(0, len(formulas), 250):
        tuples = []
        for formula in formulas[start : start + 250]:
            pairs = parse_formula(formula)
            total = sum(count for symbol, count in pairs)
            tuples.append(
                "("
                + ", ".join(
                    (
                        demo.sql_value(formula),
                        str(total),
                    )
                )
                + ")"
            )
        parts.append(
            "INSERT IGNORE INTO `Composition` "
            "(`canonical_formula`, `element_count`) VALUES\n"
            + ",\n".join(tuples)
            + ";"
        )
    for formula in formulas:
        selects = []
        for symbol, count in parse_formula(formula):
            selects.append(
                "SELECT c.`composition_id`, "
                f"{demo.sql_value(symbol)}, {count} "
                "FROM `Composition` c "
                f"WHERE c.`canonical_formula` = {demo.sql_value(formula)}"
            )
        parts.append(
            "INSERT IGNORE INTO `Composition_Element` "
            "(`composition_id`, `element_symbol`, `atomic_count`)\n"
            + "\nUNION ALL\n".join(selects)
            + ";"
        )
    return parts


def render_normalized_properties(demo, tables):
    """Render INSERTs for typed normalized properties."""
    tuples = []
    for row in records(tables, "Measurement"):
        if row["normalized_properties"] is None:
            continue
        normalized = json.loads(row["normalized_properties"])
        for name, unit in NORMALIZED_UNITS:
            tuples.append(
                "("
                + ", ".join(
                    (
                        str(row["measurement_id"]),
                        demo.sql_value(name),
                        demo.sql_value(normalized[name]),
                        demo.sql_value(unit),
                    )
                )
                + ")"
            )
    parts = []
    for start in range(0, len(tuples), 250):
        parts.append(
            "INSERT IGNORE INTO `Normalized_Property` "
            "(`measurement_id`, `property_name`, `value`, `unit`) VALUES\n"
            + ",\n".join(tuples[start : start + 250])
            + ";"
        )
    return parts


def render_dataset_version(demo, manifest):
    """Render the single Dataset_Version row from the committed manifest."""
    key = f"synthetic-demo-v{demo.GENERATOR_VERSION}"
    description = (
        "Synthetic demonstration dataset; counts and hash recorded in the "
        "committed manifest"
    )
    return [
        "INSERT IGNORE INTO `Dataset_Version` "
        "(`version_id`, `version_key`, `seed_hash`, `description`) VALUES "
        f"(1, {demo.sql_value(key)}, {demo.sql_value(manifest['sql_sha256'])}, "
        f"{demo.sql_value(description)});"
    ]


def render_backfill(demo, manifest, tables):
    """Render the complete backfill SQL text."""
    parts = [
        "-- SYNTHETIC DEMONSTRATION DATA. NOT EXPERIMENTAL RESULTS.",
        "-- Deterministic backfill for the migrated application tables; "
        "values match the committed seed.",
        "SET NAMES utf8mb4;",
        "START TRANSACTION;",
        *render_compositions(demo, tables),
        "UPDATE `Structure` s JOIN `Composition` c ON c.`canonical_formula` = s.`canonical_formula` SET s.`composition_id` = c.`composition_id` WHERE s.`source_database` = 'SYNTHETIC' AND s.`composition_id` IS NULL;",
        *render_normalized_properties(demo, tables),
        *render_dataset_version(demo, manifest),
        "COMMIT;",
        "",
    ]
    return "\n".join(parts)


def verify_determinism(demo, manifest):
    """Rebuild the dataset and compare its summary with the manifest."""
    counts = manifest["table_counts"]
    actual = (ROOT / 'db/demo/synthetic_demo.sql').read_bytes()
    if hashlib.sha256(actual).hexdigest() != manifest['sql_sha256']:
        raise ValueError('Committed seed hash differs from manifest')
    tables, summary = demo.build_dataset(
        counts["Structure"], counts["Measurement"], counts["Publication"],
        manifest["seed"],
    )
    if summary["table_counts"] != counts:
        raise ValueError("Rebuilt table counts differ from the committed manifest")
    if summary["composition_count"] != manifest["composition_count"]:
        raise ValueError("Rebuilt composition count differs from the committed manifest")
    regenerated = demo.render_sql(tables, demo.SCHEMA.read_text(), manifest['database'], manifest['seed'])
    if regenerated != actual:
        raise ValueError('Regenerated seed differs from committed SQL')
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="Verify determinism against the manifest without emitting SQL")
    parser.add_argument("--apply", action="store_true",
                        help="Pipe the SQL into the mysql client instead of printing")
    parser.add_argument("--mysql", default="mysql", help="mysql client executable")
    parser.add_argument("--database", default="rareeart_demo")
    parser.add_argument("--host")
    parser.add_argument("--port")
    parser.add_argument("--user")
    parser.add_argument("--socket")
    args = parser.parse_args()

    demo = load_generator()
    manifest = json.loads(MANIFEST.read_text())
    tables = verify_determinism(demo, manifest)
    if args.check:
        print("Backfill data matches the committed manifest.")
        return

    sql = render_backfill(demo, manifest, tables)
    if args.apply:
        sys.path.insert(0, str(ROOT / "scripts"))
        from mysql_client import build_command, run_sql
        command = build_command(
            args.mysql, args.database, args.host, args.port, args.user, args.socket
        )
        from mysql_client import query_rows
        marker = query_rows(command, 'SELECT seed_hash FROM Dataset_Version WHERE version_id = 1;')
        if marker:
            if marker[0][0] != manifest['sql_sha256']:
                raise SystemExit('Existing dataset hash differs; refusing backfill')
            print('Dataset already initialized; backfill skipped to preserve edits.')
            return
        run_sql(command, sql, "backfill apply")
        print("Backfill applied.")
        return

    sys.stdout.write(sql)


if __name__ == "__main__":
    main()
