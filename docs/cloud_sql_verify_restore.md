# Cloud SQL import and restore procedure

Use after Isaac provides the GCP project, region, MySQL 8.4 instance connection
name, setup identity, and approved connection path. These are procedures, not
evidence of a performed cloud deployment. The local MySQL rehearsal is recorded
in [the database handoff](db_cloud_sql_plan.md).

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
