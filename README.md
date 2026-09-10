# RareEarth Database

CS4750 course project (UVA): a materials-magnetism database for rare-earth
compounds. It links 4,648 curated magnetic-anisotropy measurements to crystal
structures from the ICSD and Pearson's Crystal Data, with a relational MySQL
design and a MongoDB document design.

## Repository layout

- `docs/proposal/` — project proposal (LaTeX source + built PDF + screenshots)
- `docs/design_rationale.org` — MongoDB document architecture and design rationale
- `db/schema.json` — MongoDB schema, validators, indexes, and aggregation views
- `data/` — datasets and structure files (see below)
- `Makefile` — build targets for the proposal

## Editing the proposal

1. Edit `docs/proposal/RareEarth_proposal.tex`.
2. Build the PDF:
   - `make proposal` (runs `pdflatex` twice in `docs/proposal/`)
   - or manually: `cd docs/proposal && pdflatex RareEarth_proposal.tex` twice.
3. Commit both the `.tex` and the regenerated `RareEarth_proposal.pdf`.

Screenshots live in `docs/proposal/assets/` and are referenced relative to the
`.tex` file (`\includegraphics{assets/...}`), so the document stays
self-contained. LaTeX build artifacts (`*.aux`, `*.log`, `*.out`) are ignored.

Requires a TeX Live distribution with `mhchem`, `siunitx`, `booktabs`,
`tabularx`, `enumitem`, `listings`, and `fancyhdr`.

## Editing the design rationale

`docs/design_rationale.org` is an Emacs org-mode document. Edit and export
with Emacs (`C-c C-e`). Keep the collection-topology diagrams in sync with
`db/schema.json`.

## Editing the MongoDB schema

`db/schema.json` defines the `rare_earth_db` collections, JSON Schema
validators, index specs, and aggregation views. After editing, validate the
JSON:

```sh
python3 -m json.tool db/schema.json > /dev/null
```

If a collection or field changes, mirror the change in
`docs/design_rationale.org`.

## Editing the data

- `data/magnetic_anisotropy_4648.csv` — the 4,648-row curated measurement
  snapshot. The `assigned_grade` column is `A`, `B`, `C`, or `Not usable`;
  every `Not usable` row carries a reason code defined in
  `data/assigned_grade_not_usable_reason_categories.txt`. If you change grades
  or add reason codes, update that catalog in the same commit.
- `data/rareeart_project.sql` — MySQL 8.0 dump (phpMyAdmin) of the relational
  `rareeart_project` database, schema plus rows. Re-import with
  `mysql -u root rareeart_project < data/rareeart_project.sql` or via
  phpMyAdmin.
- `data/canonical_icsd_cifs/` — 3,311 ICSD CIF files, one per ICSD code.
- `data/CIF_run/` — the Gd–X screening batch of CIF files.
- `data/Data_obtained_method.pptx` — slides describing how the dataset was
  obtained and graded.

Note: the `cif_path` column in the CSV records the extraction machine's
original file paths (e.g. `C:\Users\...`). It is provenance metadata, not a
portable path; the canonical location is `data/canonical_icsd_cifs/`.

## Conventions

- Commit messages: imperative mood, no colon, 50-character summary line,
  72-column body.
- Data files are the source of truth. Never hand-edit the CSV or SQL dump to
  "fix" a single row without regenerating the file from its pipeline; instead
  update the pipeline and re-export.
- Do not commit LaTeX build artifacts, editor state, or local tool state (see
  `.gitignore`).
