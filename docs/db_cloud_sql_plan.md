# Database workstream: issues #2, #3, #4

Implementation on `db/cloud-sql` builds on the existing migrations and scripts.
Local target-engine validation uses MySQL 8.4.13 in a disposable container.
The early Cloud SQL instance handoff is available in
[the Cloud SQL verification guide](cloud_sql_verify_restore.md). The synthetic
seed import, nine migrations (001–009), lookup backfill, and baseline verification passed
on Cloud SQL MySQL 8.4.13-google. No Cloud SQL backup/restore rehearsal or
application deployment is claimed.

## Setup and verification

Use the committed synthetic seed only. Provision an empty database ending in
`_demo`, or allow the setup account to create it. With a configured mysql client:

```sh
python3 -B scripts/setup_demo.py --database rareeart_demo
python3 -B scripts/run_migrations.py --database rareeart_demo --check
python3 -B scripts/verify_application_db.py --database rareeart_demo --baseline
```

All tools accept `--mysql`, `--host`, `--port`, `--user`, and `--socket`.
Use a protected mysql defaults file or injected environment for credentials.
Do not put passwords in command-line arguments or Git.

The first setup imports the hash-verified seed, applies migrations 001–010,
and populates lookups. Subsequent setup checks the dataset marker, applies only
pending migrations, and skips seed/backfill to preserve submissions and edits.
An unknown or partially initialized nonempty database is refused: inspect it
rather than automatically resetting or blindly retrying DDL. Run setup with a
single operator; do not run concurrent migration processes or web-startup setup.
MySQL DDL commits implicitly, so a failed migration may require manual repair.
Do not change a migration once it has been applied; add a later migration.

`--check` is read-only, reports missing migrations, and rejects checksum drift,
unknown versions, and missing predecessors. Both three- and four-digit migration
filenames work; the repository's actual files use three digits.

## Schema handoff for Roy and Jose

| Table or view | Contract |
| --- | --- |
| Composition | Unique canonical_formula, composition_id. element_count means total atoms per reduced formula, not distinct symbols. |
| Composition_Element | PK (composition_id, element_symbol), atomic_count. Exact-element matching compares membership cardinality, not Composition.element_count. |
| Structure | composition_id FK backfilled by synthetic formula; many artificial phases can share a composition. |
| Session | Unique SHA-256 token_hash, user_id, created_at, expires_at, revoked_at. Authenticate only unexpired, unrevoked tokens; delete/revoke for logout. |
| Measurement | Auto-increment ID; match_index_4648 and source_index nullable for new submissions. Explicit synthetic=true, review_status pending/approved/rejected, grade nullable while pending. |
| Review rules | Approved requires grade. Not usable requires #01–#11 reason; other/unassigned grades require NULL reason. Seed examples migrate as approved; future inserts default pending. Grade and review status are separate concepts. |
| Audit_Snapshot | table_name/record_id, action create/update/delete/review, before_state/after_state JSON, changed_by, changed_at. No FK to deleted measurement; snapshots survive deletion. |
| Contact_Message | Contact form inbox (#22). message_id, name, email (trimmed, lowercase), subject, body, status new/handled, created_at, optional user_id (signed-in sender) and handled_by (curator), handled_at. Both user FKs are ON DELETE SET NULL, so no CHECK mentions them. CHECKs: non-empty trimmed text, basic email shape, and status/handled_at agree. The runtime role can INSERT and UPDATE but not DELETE. |
| Reason_Code | Eleven independent synthetic scenario labels. No source reason catalog required. |
| Normalized_Property | Unique measurement_id/property_name; DOUBLE value and unit. JSON and typed rows must be updated together in the application transaction. |
| Dataset_Version | Singleton version_id=1; version_key, seed_hash, revision. Measurement insert/update/delete triggers increment revision transactionally. Cache using this shared revision across app instances. |
| benchmark_magnetic_properties | Approved A/B records only. Baseline 1,550. |
| usable_magnetic_properties | Approved A/B/C records only. Baseline 3,874. |
| schema_migrations | Applied filename/version/SHA-256 and applied_at. Ten versions after setup. |

Normalized property names/units: k1_J_m3 and k1_abs_J_m3 (J/m^3),
k1_temperature_K (K), k1_volume_per_fu_A3 (A^3), k1_energy_J_per_fu (J).
Absent values stay absent. The initial typed backfill has 17,610 values across
3,522 observations; compositions total 102. Base-table counts match the seed
manifest and additional application tables are counted separately.

API services must derive actor/owner from the session, enforce ownership in
write predicates, and insert audit snapshots in the same transaction as
mutations. Database CHECKs do not replace endpoint role enforcement. Services
must retain the synthetic marker in JSON for new records, avoid DOI links for
fictional references, and maintain lookups for user-created compositions.
The seed accounts remain disabled; Jose provisions real demo login hashes.

## Reproducible tests and evidence

```sh
make check
REDB_TEST_MYSQL=mysql REDB_TEST_MYSQLDUMP=mysqldump python3 -B -m unittest discover -s tests -p test_migrations.py -v
```

The live test uses unique temporary databases and deletes only those databases.
Configure both mysql and mysqldump through defaults/environment for the same
server. It verifies fresh import, ten migrations, backfill, baseline counts,
setup/migration reruns, retained edits and submissions, invalid JSON/grade/role/
references, transactional rollback of audit and revision changes, pending
visibility, durable audit on delete, and independent export/restore including
views and triggers. Supplying REDB_TEST_MYSQLDUMP enables the restore stage.
The MySQL 8.4 GitHub Actions job supplies both tools; ordinary offline tests
skip live integration if a configured server is unavailable.

MySQL 8.4.13 local verification passed with strict mode, ONLY_FULL_GROUP_BY, and
FK checks enabled. This is actual MySQL engine evidence, not Cloud SQL service
evidence. The committed seed and generated data remain unchanged.

## Cloud completion status

- #2: migrations, handoff contract, and local MySQL verification implemented.
- #3: repeatable hash-verified setup/import tooling implemented; live Cloud SQL
  seed import, migration, backfill, and baseline evidence passed on the #13
  instance. Cloud SQL backup/restore evidence remains pending.
- #4: negative-write, rollback, and independent MySQL export/restore tests
  implemented and exercised locally; repeat the export/restore rehearsal against
  Cloud SQL before closing.

See [Cloud SQL import/restore procedure](cloud_sql_verify_restore.md). Do not
mark the cloud acceptance criteria complete based only on local engine tests.
