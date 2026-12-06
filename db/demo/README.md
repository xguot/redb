# Synthetic demonstration dataset

`synthetic_demo.sql` initializes the separate `rareeart_demo` database with
19 base table definitions and independently generated records:

- 3,311 artificial structures across seven crystal systems.
- 4,648 synthetic magnetic observations with demonstration grades and missing values.
- 1,232 fictional references and their fictional authors.
- Five disabled account fixtures.
- Generated atomic sites, cell parameters, symmetry operations and crystal-field coefficients.

All scientific records are demonstration inputs, not experimental results or
validated material structures. Compositions can occur naturally; their generated
geometry and properties here make no scientific claim. Vendor codes and source
file paths are NULL, and references are fictional IDs rather than real DOIs.

## Application setup

From the repository root, with a setup account configured in the MySQL client:

```sh
python3 -B scripts/setup_demo.py --database rareeart_demo
python3 -B scripts/run_migrations.py --database rareeart_demo --check
python3 -B scripts/verify_application_db.py --database rareeart_demo --baseline
```

This imports the seed once, applies migrations 001-010, and backfills composition
membership and normalized properties. Later setup runs preserve user changes.
The raw SQL alone creates only the base tables; use the setup command for the
complete application. No CSV, CIF download, research dump, or external geometry
file is needed. See the [run guide](../../docs/final/RUN_PROJECT.txt) for runtime
credentials, database roles, account provisioning, and GCP deployment.

The five seed accounts cannot sign in. Registration creates a researcher;
`backend/app/provision.py` deliberately provisions curator or viewer accounts.
Live accounts and sessions are not included in this fixture.

## Generation and integrity

The generator reads only `db/mysql/01_schema.sql` and uses fixed seed `4750`.
Symmetry and coordinates are constructed mathematically. The manifest records
counts, grade and crystal-system distributions, file size, and SHA-256 hashes.

```sh
python3 scripts/build_synthetic_demo.py --check
python3 -B -m unittest discover -s tests -p 'test_synthetic_demo.py'
```

Regenerate only after an intentional generator/schema change:

```sh
python3 scripts/build_synthetic_demo.py
```

The final audit compared all 18 seeded scientific tables against the generator
and checked metadata across 102 materials and 3,311 structures. MySQL 8.4 CI
verified import, migration reruns, constraints, permissions, and logical restore.
See [verification](../../docs/final/VERIFICATION.txt) for the recorded deployment
and tests. Account data in `User` is operational data, not scientific evidence.

Keep original research files, exports, credentials, and live account/session
state outside Git. The only approved initial scientific artifacts are this SQL
seed and its manifest. The application image excludes the seed and imports it
separately through controlled setup. Web startup never resets the database.
