#!/usr/bin/env python3
"""Reject original scientific data in staged files or a commit's history."""

import argparse
import hashlib
import json
from pathlib import PurePosixPath
import re
import subprocess
import sys


APPROVED_DATA = {"db/demo/synthetic_demo.sql", "db/demo/synthetic_demo.json"}
BLOCKED_PREFIXES = ("data/", "evidence/", ".local/", ".codewhale/", "docs/milestone2/", "docs/proposal/")
BLOCKED_NAMES = {"milestone2.sql", "rareeart_project.sql", "02_seed_staging.sql", "03_seed_curated.sql"}
DATA_EXTENSIONS = {".cif", ".csv", ".tsv", ".parquet", ".h5", ".hdf5", ".db", ".sqlite", ".sqlite3",
                   ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ppt", ".pptx", ".doc", ".docx",
                   ".xls", ".xlsx", ".zip", ".gz", ".tar", ".tgz", ".bundle"}
RECORD_KEYS = {"canonical_formula", "selected_icsd_code", "raw_properties", "expanded_sites", "atom_site_fract_x"}
LICENSE_MARKERS = re.compile(
    rb"this\s+copy\s+of\s+pearson.{0,12}crystal\s+data\s+is\s+licensed\s+to"
    rb"|copyright[^\r\n]{0,150}(?:asm\s+international|fiz\s+karlsruhe)"
    rb"|#\s*\(c\)[^\r\n]{0,100}fiz\s+karlsruhe"
    rb"|(?m:^_database_code_(?:pcd|icsd)\s)"
    rb"|(?:icsd|pcd)_[0-9]{4,}", re.IGNORECASE)


def git(*args):
    result = subprocess.run(["git", *args], capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout


def contains_record(document):
    if isinstance(document, dict):
        if RECORD_KEYS.intersection(document):
            return True
        return any(contains_record(value) for value in document.values())
    if isinstance(document, list):
        return any(contains_record(value) for value in document)
    return False


def inspect_file(path, content):
    """Return reasons without printing any file payload into logs."""
    name = PurePosixPath(path)
    reasons = []
    if path.startswith(BLOCKED_PREFIXES) or name.name.lower() in BLOCKED_NAMES:
        reasons.append("historical/source-data path is forbidden")
    if name.suffix.lower() in DATA_EXTENSIONS:
        reasons.append("data/binary artifact needs an explicit reviewed allowlist entry")
    if b"\0" in content:
        reasons.append("unreviewed binary content")
    if LICENSE_MARKERS.search(content):
        reasons.append("licensed-source notice or vendor record identifier")
    if name.suffix.lower() == ".sql" and path not in APPROVED_DATA:
        if re.search(rb"\bINSERT\s+INTO\b[\s\S]*?\bVALUES\b|\bLOAD\s+DATA\b", content, re.IGNORECASE):
            reasons.append("literal SQL data is permitted only in the reviewed synthetic seed")
    if name.suffix.lower() == ".json" and path not in APPROVED_DATA:
        try:
            if contains_record(json.loads(content)):
                reasons.append("scientific JSON records are permitted only in reviewed generated fixtures")
        except (ValueError, UnicodeDecodeError):
            reasons.append("invalid JSON")
    return reasons


def tree_entries(ref=None, staged=False):
    if staged:
        output = git("ls-files", "--stage", "-z")
    else:
        output = git("ls-tree", "-r", "-z", ref)
    entries = {}
    for row in output.split(b"\0"):
        if not row:
            continue
        metadata, path = row.split(b"\t", 1)
        fields = metadata.decode().split()
        mode = fields[0]
        oid = fields[1] if staged else fields[2]
        if staged and fields[2] != "0":
            raise ValueError("Resolve index conflicts before checking data")
        entries[path.decode()] = (mode, oid)
    return entries


def inspect_entries(entries, cache):
    errors = []

    def read(path):
        oid = entries[path][1]
        if oid not in cache:
            cache[oid] = git("cat-file", "blob", oid)
        return cache[oid]

    for path, (mode, _) in entries.items():
        if mode not in ("100644", "100755"):
            errors.append((path, "symlinks/submodules need explicit review"))
            continue
        errors.extend((path, reason) for reason in inspect_file(path, read(path)))
    missing = APPROVED_DATA - entries.keys()
    errors.extend((path, "approved synthetic fixture is missing") for path in sorted(missing))
    if not missing:
        try:
            manifest = json.loads(read("db/demo/synthetic_demo.json"))
            seed = read("db/demo/synthetic_demo.sql")
            schema = read("db/mysql/01_schema.sql")
            if manifest.get("synthetic") is not True:
                errors.append(("db/demo/synthetic_demo.json", "synthetic marker is missing"))
            for key, value in (("sql_sha256", hashlib.sha256(seed).hexdigest()),
                               ("sql_bytes", len(seed)),
                               ("schema_sha256", hashlib.sha256(schema).hexdigest())):
                if manifest.get(key) != value:
                    errors.append(("db/demo/synthetic_demo.json", key + " does not match tracked content"))
        except (ValueError, KeyError):
            errors.append(("db/demo/synthetic_demo.json", "fixture manifest or schema is invalid/missing"))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--ref", default="HEAD")
    args = parser.parse_args()
    if args.staged and args.history:
        parser.error("--staged and --history cannot be combined")
    if args.ref.startswith("-"):
        parser.error("Invalid ref")
    try:
        refs = [None] if args.staged else (
            git("rev-list", args.ref, "--").decode().splitlines() if args.history else [args.ref])
        cache = {}
        errors = []
        for ref in refs:
            entries = tree_entries(ref, staged=args.staged)
            errors.extend(("staged" if ref is None else ref[:12], path, reason)
                          for path, reason in inspect_entries(entries, cache))
    except (RuntimeError, ValueError) as error:
        print("Data policy check failed: " + str(error), file=sys.stderr)
        return 1
    if errors:
        for ref, path, reason in errors[:30]:
            print(f"REJECTED {ref}:{path}: {reason}", file=sys.stderr)
        if len(errors) > 30:
            print(f"... {len(errors) - 30} additional violations", file=sys.stderr)
        return 1
    print(f"Synthetic-only data policy passed for {len(refs)} tree(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
