# Cloud SQL import and restore procedure

## Verified early handoff (2026-11-28)

The early Cloud SQL setup for #13 and #5 is provisioned. The values below are
resource identifiers and configuration names; no credential values belong in
this file.

| Item | Verified value |
| --- | --- |
| GCP project | `redb-cloud-sql-demo-20261128` |
| Region / zone | `us-east4` / `us-east4-b` |
| Cloud SQL instance | `redb-mysql-demo` |
| Connection name | `redb-cloud-sql-demo-20261128:us-east4:redb-mysql-demo` |
| Engine / tier | MySQL `8.4.13-google`, Enterprise, `db-f1-micro`, single-zone |
| Instance state | `RUNNABLE` |
| Application database | `rareeart_demo` |
| Runtime database user | `redb_app` |
| Runtime password secret | `redb-app-db-password`, version 1 enabled |
| Setup password secret | `redb-db-admin-password` |
| Cloud Run service account | `redb-cloud-run@redb-cloud-sql-demo-20261128.iam.gserviceaccount.com` |
| Runtime IAM | `roles/cloudsql.client` on the project; `roles/secretmanager.secretAccessor` on `redb-app-db-password` only |

The project is billed through the active education billing account. The
provisioning account did not expose a UVA organization, so the project has no
organization parent. The instance is left running for the #5–#7 integration
checks; stop it after those checks if it is no longer needed to limit charges.

When deploying the Cloud Run service, attach the instance above and set:

```text
DB_NAME=rareeart_demo
DB_USER=redb_app
DB_PASSWORD=<Secret Manager: redb-app-db-password>
DB_SOCKET=/cloudsql/redb-cloud-sql-demo-20261128:us-east4:redb-mysql-demo
```

The app service account cannot access the separate setup password secret. The
Cloud Run service and API image are not deployed yet; this is the early database
handoff. The monthly cost estimate, application deployment, and Cloud SQL
backup/restore rehearsal remain part of #13.

**Cloud verification:** `scripts/setup_demo.py` imported the synthetic seed,
`scripts/run_migrations.py` applied migrations 001–009,
`scripts/backfill_app_lookups.py --apply` completed, and
`scripts/verify_application_db.py --baseline` passed on MySQL `8.4.13-google`.
The fixture counts matched `db/demo/synthetic_demo.json`. The pinned PyMySQL
1.2.4 driver also connected as `redb_app` over the Unix socket. No passwords or
account tokens are recorded here.

The remaining sections describe repeatable import and restore procedures. The
local MySQL rehearsal is recorded in [the database handoff](db_cloud_sql_plan.md).

## Controlled import

1. Run `make check`. Check the seed SHA-256 against
   `db/demo/synthetic_demo.json`. Upload only this SQL file and manifest if using
   Cloud Storage; never upload the repository root or external source datasets.
2. Connect using the project's approved Cloud SQL Auth Proxy/connector path and
   a setup account. For a proxy listening locally, for example:

   ```sh
   python3 -B scripts/setup_demo.py --host 127.0.0.1 --port 3306 --user demo_setup
   python3 -B scripts/run_migrations.py --host 127.0.0.1 --port 3306 --user demo_setup --check
   python3 -B scripts/verify_application_db.py --host 127.0.0.1 --port 3306 --user demo_setup --baseline
   ```

   Configure credentials through a protected mysql defaults file or injected
   environment. The setup command imports only into an empty target, applies
   migrations, and records the synthetic hash/version. A matching initialized
   target skips reseeding. Baseline checks are for pre-user setup; ordinary
   verification omits `--baseline` so legitimate additions do not fail counts.
3. If instead using managed Cloud SQL import, stage just the synthetic SQL in a
   restricted bucket and grant the instance's import identity scoped access:

   ```sh
   gcloud sql import sql INSTANCE gs://BUCKET/synthetic_demo.sql --project PROJECT
   ```

   Replace the uppercase placeholders. Then run migrations, backfill with
   `scripts/backfill_app_lookups.py --apply`, and baseline verification. The SQL
   contains CREATE DATABASE/USE for `rareeart_demo`; do not redirect it casually
   to a different database. The command-line setup tool handles alternate demo
   names explicitly. Follow the instance's current import permission guidance.
4. Record the actual VERSION(), seed hash, applied migration checksums, baseline
   output, and test date in the handoff. Do not store passwords or account tokens
   in evidence. Run the live integration tests on a disposable database using
   the same engine; their setup account needs CREATE/DROP DATABASE permission.

## Export and independent restore

Use an isolated rehearsal database/instance rather than overwriting the demo:

```sh
mysqldump --host 127.0.0.1 --port 3306 --user demo_setup --single-transaction --routines --triggers --set-gtid-purged=OFF --no-tablespaces rareeart_demo > /tmp/redb-demo-export.sql
mysql --host 127.0.0.1 --port 3306 --user demo_setup -e 'CREATE DATABASE rareeart_restore_demo;'
mysql --host 127.0.0.1 --port 3306 --user demo_setup rareeart_restore_demo < /tmp/redb-demo-export.sql
python3 -B scripts/run_migrations.py --host 127.0.0.1 --port 3306 --user demo_setup --database rareeart_restore_demo --check
python3 -B scripts/verify_application_db.py --host 127.0.0.1 --port 3306 --user demo_setup --database rareeart_restore_demo --baseline
```

Use a MySQL 8.4-compatible dump client and coordinate DEFINER privileges for
views/triggers with the restore account. The automated test exercises restoration
using one setup identity. For a database with user changes, omit `--baseline`
and additionally compare all source/restore table counts and application state;
the fixture manifest describes initial records only. Keep exports outside the
repository; never commit dumps or account/session state.

Cloud SQL managed backup/restore is a separate service operation. Enable the
project-approved backup/retention policy, record a backup identifier, restore to
a disposable instance, and run the same integrity and migration checks before
relying on recovery. Do not treat a successful logical SQL export as evidence
that the managed-backup policy has been configured.

Runtime identity: Cloud SQL connection permission plus only required application
SELECT/INSERT/UPDATE/DELETE privileges (including views, sessions, audit, and
version state); no schema changes, seeding, or database resets. Use a separate
setup identity for schema/import/restore, inject secrets, and revoke temporary
staging/import access when finished. Provision usable demo accounts through
Jose's setup flow; the synthetic fixture accounts have disabled passwords.

Official references: [Cloud Run connection](https://docs.cloud.google.com/sql/docs/mysql/connect-run),
[SQL import/export](https://docs.cloud.google.com/sql/docs/mysql/import-export/import-export-sql),
[backups](https://docs.cloud.google.com/sql/docs/mysql/backup-recovery/backups).
