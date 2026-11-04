# Database and Cloud SQL plan (issues #2, #3, #4)

Status: draft on branch `db/cloud-sql`. Owner: Tommy Guo (@xguot).
Covers the Database and Cloud SQL workstream from
[sql_gcp_team_plan.md](sql_gcp_team_plan.md): versioned migrations (#2),
synthetic Cloud SQL import (#3), and MySQL verification/restore (#4).

## Goal

Deliver the workstream outcomes listed in the team plan:

- #2 Schema/migrations: versioned application migrations on the 19-table seed.
- #3 Synthetic Cloud SQL import: controlled import of the seed and manifest.
- #4 MySQL verification/restore: export, independent restore, and evidence.

## Current state (verified against the repository)

- Seed `db/demo/synthetic_demo.sql` creates `rareeart_demo` with the 19 base
  tables; `db/demo/synthetic_demo.json` records counts, hashes, and size
  (`sql_sha256` starts `e0c9eb...`). Validated only on XAMPP MariaDB 10.4.28
  with FK checks, strict mode, and `ONLY_FULL_GROUP_BY`; not yet on MySQL.
- Base schema `db/mysql/01_schema.sql` already has: `User` with role CHECK and
  `password_hash`, `Structure` with `source_database`/`source_code`,
  `Publication` and `Publication_Authors`, and `Measurement` with auto-increment
  `measurement_id`, `raw_properties`/`normalized_properties` JSON,
  `not_usable_reason_code`, and a grade CHECK. Staging tables hang off
  `cif_metadata`.
- Tooling is stdlib-only: generator, policy checks, `make check`, active
  `.githooks` (pre-commit/pre-push), GitHub Actions running the same checks.
- Planned target: MySQL 8.4 (course-approved version still to confirm),
  Cloud SQL + Cloud Run per the team plan architecture.

## Constraints

- Synthetic-only. Never reintroduce original research data; only the generated
  seed and manifest may be uploaded to cloud staging.
- Migrations are versioned and additive; no data drops, no reseeding at web
  startup. Import and migration are controlled setup operations.
- Keep MariaDB (local) and MySQL 8.4 (target) compatibility where possible;
  the schema already uses `utf8mb4_unicode_ci` for that reason.
- Never commit or stage credentials; runtime secrets live in Secret Manager.
- Dependency contract: #3 needs #2, #4 needs #2 and #3. #2's early schema
  handoff unblocks Roy's #5 and Jose's #8; Isaac's #13 early
  instance/connection handoff unblocks #3.

## Ordered steps

### Phase A: contract freeze and migration tooling

1. Freeze with Roy and Jose (team plan Day 1): session columns, review-status
   values distinct from grade, audit snapshot shape, reason-code lookup keys,
   typed normalized-property columns, and dataset/version key semantics.
2. Add `db/migrations/NNNN_name.sql` plus `scripts/run_migrations.py`
   (stdlib-only, drives the `mysql` client): apply files in order, record them
   in a `schema_migrations` table, refuse partial or out-of-order state, never
   drop data.
3. Add `tests/test_migrations.py`: apply to a freshly seeded database, re-apply
   is a no-op, missing predecessor fails cleanly, base table counts unchanged.

### Phase B: #2 migrations

Planned files, in dependency order (content per team plan):

4. `001_composition_membership.sql` composition/element membership.
5. `002_sessions.sql` SQL-backed sessions.
6. `003_measurement_review.sql` review fields and timestamps on `Measurement`
   (review status separate from grade, reviewer, reviewed-at, created/updated).
7. `004_audit_snapshots.sql` durable audit snapshots.
8. `005_reason_code_lookup.sql` synthetic reason-code lookup.
9. `006_normalized_properties.sql` typed normalized properties.
10. `007_dataset_version.sql` dataset/version metadata.
11. `008_submission_source_index.sql` nullable source index for new submissions
    (`measurement_id` is already auto-increment).
12. Publish the schema handoff (draft DDL and field list) to Roy (#5) and Jose
    (#8) as soon as the shapes in steps 4-10 are frozen; do not wait for all
    migrations to land.
13. Verify locally: fresh MariaDB seed, apply all migrations, run `make check`.

### Phase C: #3 Cloud SQL import

Prerequisite is Isaac's #13 early handoff (not yet provisioned):

14. Receive from Isaac: Cloud SQL MySQL instance, empty `rareeart_demo`
    database, restricted service account, Cloud SQL proxy/connector path, and
    Secret Manager entries. Credentials never enter this repository.
15. Controlled staging: upload only the seed SQL and manifest to a restricted
    Cloud Storage bucket, then import into Cloud SQL (`gcloud sql import sql`).
    No repository root upload, no Git history in the upload context.
16. Apply migrations with the runner against the Cloud SQL target.
17. Run `scripts/verify_manifest_sql.py` against Cloud SQL: table counts equal
    the manifest, seed hash matches, and the actual MySQL version is recorded.

### Phase D: #4 verification and restore

18. Export schema and data from Cloud SQL (`mysqldump` or Cloud SQL export);
    restore into a second independent database or instance.
19. Re-run the manifest checks on the restored database. Negative checks:
    re-import stops when tables exist, FK checks are enforced, strict mode and
    `ONLY_FULL_GROUP_BY` hold on the target engine.
20. Write `docs/cloud_sql_verify_restore.md` with the procedure, exact
    commands, engine version, counts, hashes, and restore evidence.
21. Hand off schema/restore notes to Roy and Jose for API integration, and
    rollout evidence to Isaac for the #13 final rehearsal.

## Verification per step

- Every commit: `make check` passes with hooks active (policy, history,
  generator, and unit tests).
- Migrations: applying to a fresh seed leaves the 19 base-table counts intact
  and adds only the expected tables; `schema_migrations` rows are correct;
  re-apply is a no-op; a missing predecessor fails without partial state.
- Import: queried counts match `synthetic_demo.json` exactly; imported seed
  hash matches the manifest.
- Restore: restored counts and hashes match the source; the procedure is
  repeatable from the evidence document.
- Policy: staged and uploaded content contains only approved application
  files, the seed, and the manifest.

## Risks and open questions

- MySQL 8.4 has not been exercised yet. CHECK, JSON, FK, and group-by behavior
  differs from MariaDB 10.4.28 in places; step 17 must run on the real target.
  This offline workspace cannot reach GCP, so cloud steps are procedure-first
  and execute once the instance exists.
- Cloud provisioning belongs to Isaac's #13 early stage; nothing is provisioned
  yet. Blockers there delay Phase C, not Phases A and B.
- Migration column names must match Roy's and Jose's API contracts; the Day 1
  freeze must happen before finalizing DDL to avoid rework.
- Secrets must never appear in the repository or the upload context; use
  Secret Manager and the `.gcloudignore`/`.dockerignore` allowlist controls.
- The course-approved MySQL version (docs say 8.4 planned) needs confirmation
  before final target verification.

Next step: review this plan; implementation starts on approval, beginning with
Phase A (contract freeze and the migration runner).
