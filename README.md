# RareEarth Database

CS4750 course project (UVA): a synthetic materials database targeting Google
Cloud Platform (GCP), with React/FastAPI on Cloud Run and MySQL on Cloud SQL.

**Final project handoff (December 5, 2026)**

The deployed application is available at
<https://redb-1076341018920.us-east4.run.app>. The complete local and GCP
deployment instructions are in [the final run guide](docs/final/RUN_PROJECT.txt).
[The final schema](docs/final/final_schema.sql) records all 28 deployed base
tables after migrations 001-010. Use `scripts/setup_demo.py` to install the
populated demo. Earlier planning documents describe the work at their dates.

All 19 tables from the earlier design now support the application, including
the Synthetic metadata tab and fictional reference authors. See the
[table usage map](docs/final/TABLE_USAGE.txt) and
[final verification](docs/final/VERIFICATION.txt) for the hosted two-user
rehearsal and read-only comparison against the fake-data generator.

**This repository contains only independently generated demonstration records.**
The sole initial dataset is [db/demo/synthetic_demo.sql](db/demo/synthetic_demo.sql).
It supplies all 19 base tables, 3,311 artificial structures, 4,648 synthetic
observations, 1,232 fictional references, atom coordinates, symmetry operations,
and disabled account fixtures. Exact file size, counts, and hashes are in
[the manifest](db/demo/synthetic_demo.json).

Every generated record is synthetic. No Pearson/ICSD dataset, original research
CSV, real-data dump, source-data screenshot, or experimental report is included.
The generated seed is suitable for the GCP demo. Pages and exports must clearly
say “Synthetic demonstration data”; fictional reference IDs are not real DOIs.

**Fresh clone required after history cleanup**

The previous Git history was replaced to remove restricted research data and
its derived artifacts. Existing clones must not be pulled, merged, or pushed
back into this repository. Save unrelated code work separately and clone fresh:

```sh
git clone https://github.com/xguot/redb.git redb-clean
cd redb-clean
git config core.hooksPath .githooks
```

The hooks reject source-data artifacts in staged files and outgoing history.
GitHub's [history-cleanup guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)
also explains why old clones and retained pull-request/cache references need
separate cleanup. Do not restore old branches or snapshots.

**Data policy**

The only approved scientific data artifacts are the generated SQL seed and its
manifest in `db/demo/`. Source CIFs/CSVs, historical dumps/seeds, scientific
record JSON, reports/screenshots, archives, and unreviewed binary artifacts
are rejected by the repository checks. Keep any original research data outside
this repository. Additional generated fixtures/assets require an explicit
policy review and allowlist update.

```sh
make check
```

This checks staged content, reachable branch history, reproducibility, geometry,
provenance, and the data-policy tests. GitHub Actions runs the same checks.
Do not bypass the hooks or use force-add to introduce ignored source files.

**Demo usage**

For the migrated application, use the controlled `scripts/setup_demo.py`
command and [database handoff](docs/db_cloud_sql_plan.md). It imports the seed,
applies versioned migrations, backfills lookups, and safely skips reseeding on
later runs. [Cloud SQL verification/restore](docs/cloud_sql_verify_restore.md)
documents the remaining instance-specific execution.

Import into a fresh demo database with a setup account:

```sh
mysql -u root -p < db/demo/synthetic_demo.sql
```

Configure the application for `rareeart_demo`. The seed intentionally stops if
its tables already exist; it does not drop data or disable foreign-key checks.
No external CIF/CSV files are required, including for viewer geometry. The
five fixture accounts have disabled passwords; provision usable accounts
through the planned application setup flow.

```sh
python3 scripts/build_synthetic_demo.py --check
python3 -B -m unittest discover -s tests -p 'test_*.py'
# Regenerate only after intentional generator/schema changes:
python3 scripts/build_synthetic_demo.py
```

See [the demo guide](db/demo/README.md), [the GCP team plan](docs/sql_gcp_team_plan.md),
and [the 12 assigned implementation issues](docs/sql_gcp_issues.md).
The generator reads table definitions only. Do not hand-edit generated rows.

**Deployment plan**

| Component | Planned service |
| --- | --- |
| React and FastAPI on one HTTPS origin | Cloud Run |
| `rareeart_demo` | Cloud SQL for MySQL; planned target 8.4 |
| Reviewed application image | Artifact Registry |
| Runtime credentials | Secret Manager |
| Optional single-seed import staging | Restricted Cloud Storage |

Build from an allowlisted application directory. Upload only reviewed code and
the synthetic seed as needed; exclude Git metadata/history, credentials, local
archives, and any external research-data directories. Use the supported
[Cloud Run/Cloud SQL connection](https://docs.cloud.google.com/sql/docs/mysql/connect-run)
and the [course-approved supported MySQL version](https://docs.cloud.google.com/sql/docs/mysql/db-versions).
XAMPP/MariaDB is optional for local development.

The seed has passed an isolated XAMPP MariaDB import/export/restore. The
deployed app uses Cloud SQL MySQL 8.4 and serves the React frontend and FastAPI
from Cloud Run. On December 5, live readiness, seed counts, ten migrations,
and the runtime grants were checked. Automated backups were disabled on the
observed instance. See the final run guide for deployment and recovery limits.

**Repository layout**

- `frontend/` — [React source handoff for #11](frontend/README.md), Vite config,
  dependency lockfile, viewer helpers, and attribution.
- `backend/` — [FastAPI service](backend/README.md) (#5): SQL repository,
  search/stats/exports/details routes, health checks, and tests.
- `Dockerfile`, `.dockerignore` — single Cloud Run image (React build + API)
  from an allowlisted build context.
- `docs/api_contract.md` — API routes, IDs, filters, and example responses.
- `CHANGELOG.md` — record of changes by branch/issue.
- `db/demo/` — the sole approved generated dataset, manifest, and guide.
- `db/mysql/01_schema.sql` — schema definitions only; input to the generator.
- `db/security/roles.sql`: database roles, GRANT and REVOKE for the app, developers,
  and read-only users; see [the database security guide](docs/db_security.md).
- `scripts/build_synthetic_demo.py` — independent deterministic generator.
- `scripts/check_repository_data.py` — staged/history data policy and hash checks.
- `tests/` — generator/geometry/integrity and data-policy checks.
- `docs/sql_gcp_*.md` — team plan and GitHub issue assignments.
- `docs/er_diagram/er_diagram.tex` — schema-only diagram source.
- `.githooks/` and `.github/workflows/` — local and CI prevention checks.

**Conventions**

- Keep scientific demo data synthetic and prominently labeled.
- Regenerate SQL/manifest from the generator; preserve referential integrity.
- Never commit source datasets, generated reports, credentials, or local state.
- Use imperative commit summaries up to 50 characters, with bodies wrapped at 72.
