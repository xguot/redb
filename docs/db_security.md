# Database-level security: roles, GRANT and REVOKE

[`db/security/roles.sql`](../db/security/roles.sql) gives every database account exactly the
privileges its job needs. MySQL 8.4 roles group the privileges. Accounts get a role instead of
direct grants, so changing what developers or the app may do is a one-line change in one
place.

This is separate from the application's own login roles (`researcher`, `curator`, `viewer` in
the `User` table; see [auth_contract.md](auth_contract.md)). Those decide what a person may
do through the website. The database roles decide what each connection to MySQL may do,
whatever the website code does. If the application had a bug or an injection flaw, the
database would still refuse anything outside the runtime role.

## Who gets what

| Account | Role | Who uses it | Can | Cannot |
| --- | --- | --- | --- | --- |
| `redb_app` | `redb_app_runtime` | The API on Cloud Run, acting for every end user | `SELECT` everything. Insert/update `User`. Insert/update/delete `Session`, `Measurement`, `Normalized_Property`. **Insert only** on `Audit_Snapshot`. Insert/update `Contact_Message` (contact form messages). | Change the schema, delete accounts, delete contact messages, edit catalog tables (`Structure`, `Publication`, ...), or edit or erase audit history |
| `redb_dev_tommy`, `redb_dev_roy`, `redb_dev_jose`, `redb_dev_isaac` | `redb_developer` | Team members | Query and change data. `CREATE`, `ALTER`, indexes, views, triggers and routines in this database | `DROP` tables, `GRANT` access to anyone, touch other databases, the `mysql` schema or server settings |
| `redb_reader` | `redb_readonly` | Graders, reports, screenshots | `SELECT` and `SHOW VIEW` on everything | Change anything |

The setup/admin identity (secret `redb-db-admin-password`) is the only account that imports
the seed, runs migrations and runs `roles.sql`. The app's service account cannot read that
secret.

## Where GRANT and REVOKE appear

1. `CREATE ROLE`, then `GRANT <privileges> ON ... TO <role>` for each role. Table-level grants
   keep the runtime role narrow. For example, `GRANT INSERT ON Audit_Snapshot` without
   `UPDATE` or `DELETE` makes the audit trail append-only.
2. `REVOKE ALL PRIVILEGES ON *` and `REVOKE GRANT OPTION ON *` (both `FROM <accounts>`) strip
   anything an account was given directly on the selected database. They are scoped to that
   database on purpose: the global `REVOKE ALL PRIVILEGES, GRANT OPTION FROM <accounts>` also
   walks the protected system schemas (`mysql`, `sys`, `performance_schema`), where Cloud
   SQL's admin role has no privileges, so Cloud SQL refuses it. Cloud SQL also grants the broad
   `cloudsqlsuperuser` role to users created with `gcloud` or the console, so
   `REVOKE 'cloudsqlsuperuser' FROM <accounts>` removes that too. The script grants these
   accounts nothing globally, so it has no global revoke. Direct grants on other databases or
   on single tables are not touched.
3. `GRANT <role> TO <account>` and `SET DEFAULT ROLE ALL`, so the role is active at login.

The `Measurement` triggers that bump `Dataset_Version.revision` run with their definer's
privileges, so the runtime role needs no grant on `Dataset_Version`.

## Apply it to Cloud SQL

You need `roles/cloudsql.client` on the project and the setup password. Start the
[Cloud SQL Auth Proxy](https://cloud.google.com/sql/docs/mysql/sql-proxy) in one terminal:

```sh
cloud-sql-proxy redb-cloud-sql-demo-20261128:us-east4:redb-mysql-demo --port 3307
```

In another terminal, from the repository root:

```sh
mysql --host 127.0.0.1 --port 3307 --user <setup user> -p rareeart_demo < db/security/roles.sql
```

The script needs only account and role management plus full rights on the target database,
which a Cloud SQL admin has, so it is meant to run there as checked in. `roles.sql` never
sets a password. `CREATE USER IF NOT EXISTS` leaves an existing account
alone, so `redb_app` keeps its Secret Manager password and stays unlocked. A new account
starts locked. To give a developer a login, store a generated password in Secret Manager and
unlock the account. `printf` is a shell builtin, so the password never shows up in the
process list:

```sh
PW=$(openssl rand -base64 24)
printf %s "$PW" | gcloud secrets create redb-dev-jose-password --data-file=- \
  --project redb-cloud-sql-demo-20261128
printf "ALTER USER 'redb_dev_jose'@'%%' IDENTIFIED BY '%s' ACCOUNT UNLOCK;\n" "$PW" \
  | mysql --host 127.0.0.1 --port 3307 --user <setup user> -p
unset PW
```

`roles.sql` rebuilds the roles, which briefly removes the app's privileges. Run it during
setup, not during the demo.

## Check it

```sql
SHOW GRANTS FOR 'redb_app'@'%' USING 'redb_app_runtime';
SHOW GRANTS FOR 'redb_dev_jose'@'%' USING 'redb_developer';
SELECT user, account_locked FROM mysql.user WHERE user LIKE 'redb%';
```

Signed in as `redb_app`, the database refuses, for example:

```text
mysql> DELETE FROM Audit_Snapshot;
ERROR 1142 (42000): DELETE command denied to user 'redb_app'@'...' for table 'Audit_Snapshot'
```

`tests/test_db_security.py` checks the whole matrix above on a disposable MySQL 8.4 server.
It imports the seed into a temporary database, applies `roles.sql`, logs in as the runtime,
reader and a developer account, and confirms each allowed statement runs and each forbidden
one fails with a privilege error. It also runs the script as a temporary admin with no
privileges on the system schemas, like Cloud SQL's. CI runs it in the `mysql-84` job. It changes server-wide
accounts, so it only runs when `REDB_TEST_DB_SECURITY=1`. Never set that against Cloud SQL
or a database you care about.

The whole API test suite also passes when the API connects as `redb_app` with only this
role. The one exception is the test cleanup, which correctly gets
`DELETE command denied ... for table 'User'` and `... for table 'Contact_Message'`, so test
accounts and messages stay until an admin removes them.
