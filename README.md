# RareEarth Database

CS 4750 course project at UVA. A React/FastAPI materials explorer backed by
MySQL 8.4, with persistent accounts, researcher submissions, and curator review.

- Website: <https://redb-1076341018920.us-east4.run.app>
- Source: <https://github.com/xguot/redb>
- [Complete local and GCP run instructions](docs/final/RUN_PROJECT.txt)
- [Table-to-feature mapping](docs/final/TABLE_USAGE.txt)
- [Deployment and synthetic-data verification](docs/final/VERIFICATION.txt)

## Synthetic data

All scientific records are independently generated demonstration data. The
initial dataset contains 102 compositions, 3,311 artificial structures, 4,648
observations, and 1,232 fictional references. Geometry, properties, author names,
and grades are fictional and do not represent experimental results.

The only initial scientific dataset is
[db/demo/synthetic_demo.sql](db/demo/synthetic_demo.sql). Its
[manifest](db/demo/synthetic_demo.json) records counts and SHA-256 hashes.
The generator uses seed 4750 and reads only the repository's schema definitions.
No research CSV, source CIF, real-data dump, or external geometry file is required.
Fictional reference IDs must not become DOI hyperlinks.

The five seed account fixtures have disabled passwords. Website registration
creates researchers; the operator provisioning command creates usable curators
and viewers. Live accounts, sessions, and contact records are not part of the seed.

## Run the project

Use Python 3.12, Node.js 22, and MySQL 8.4. Follow the
[run guide](docs/final/RUN_PROJECT.txt) to configure credentials, install
dependencies, initialize the database, and start the app.

Initialize an empty demo database with a setup account configured in a protected
MySQL client defaults file:

```sh
python3 -B scripts/setup_demo.py --database rareeart_demo
python3 -B scripts/run_migrations.py --database rareeart_demo --check
python3 -B scripts/verify_application_db.py --database rareeart_demo --baseline
```

Setup verifies the synthetic seed, imports it once, applies migrations 001-010,
and backfills composition membership and normalized properties. Later runs
preserve user changes. The app does not seed or migrate at web startup.

Apply [database roles](db/security/roles.sql) and provision the runtime password
as described in the run guide. Keep credentials out of Git. The
[final schema](docs/final/final_schema.sql) records all 28 deployed base tables;
use `setup_demo.py`, rather than the schema-only files, for a populated install.

## Website features

Visitors can search by formula or elements, filter and sort the catalog, inspect
synthetic crystal models, compare materials, and export filtered CSV or JSON.
The Synthetic metadata tab follows the selected crystal phase and displays
generated cell parameters, symmetry, fictional references, and fictional authors.
All 19 tables from the earlier design have an application use.

Researchers can create, edit, delete, and view the history of their own synthetic
observations. New and edited submissions stay pending until another curator
approves them. Curators also have a contact-message inbox. Sessions and audit
history persist in the shared MySQL database.

## Hosting and security

| Component | Deployment |
| --- | --- |
| React frontend and FastAPI | One HTTPS origin on Cloud Run |
| `rareeart_demo` | Cloud SQL for MySQL 8.4 |
| Application image | Artifact Registry |
| Runtime database password | Secret Manager |

The Dockerfile builds the frontend and API into a non-root container. The build
context excludes database records, credentials, reports, and Git history. The
runtime uses a Cloud SQL Unix socket and a restricted database role. See the
[database security guide](docs/db_security.md) and
[authentication contract](docs/auth_contract.md).

The final verification records passing MySQL/API and frontend CI, a hosted
two-user CRUD rehearsal, and a read-only comparison of the scientific records
against the fake-data generator. Recovery procedures and their limits are in
[the Cloud SQL guide](docs/cloud_sql_verify_restore.md).

## Checks

```sh
git config core.hooksPath .githooks
make check
npm --prefix frontend test
npm --prefix frontend run build
make api-test
```

`make check` verifies the data policy, reachable history, deterministic seed,
geometry, and integrity tests. Install the backend test environment first with
`make api-venv`. Live suites require a disposable test database; follow the run
guide before enabling them. Never run privilege tests against the shared cloud instance.

## Repository layout

| Path | Contents |
| --- | --- |
| `backend/` | FastAPI service, SQL queries, auth/CRUD/review routes, and tests |
| `frontend/` | React UI, crystal viewer, dependency lockfile, and attribution |
| `db/demo/` | Generated synthetic seed, manifest, and dataset guide |
| `db/mysql/01_schema.sql` | Base definitions used by the generator |
| `db/migrations/` | Immutable versioned application migrations |
| `db/security/` | MySQL roles and privilege commands |
| `scripts/` | Seed generation, setup, migration, and verification tools |
| `docs/final/` | Run guide, final schema, current Mermaid E-R sources, and verification |
| `docs/*_contract.md` | API and application workflow contracts |
| `.github/workflows/`, `.githooks/` | CI and source-data prevention checks |

## Data policy

Only the reviewed synthetic SQL seed and manifest may contain initial scientific
records. Do not commit research datasets, exports, credentials, generated reports,
or archives. The hooks and CI enforce this policy.

Repository history was previously cleaned to remove restricted research data.
If a checkout predates that cleanup, clone fresh rather than merging old history
or restoring old snapshots. Current checkouts can pull normally.
