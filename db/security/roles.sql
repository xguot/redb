-- Database-level security for the RareEarth demo: roles, accounts, GRANT and
-- REVOKE. See docs/db_security.md for the reasoning and how to run it.
--
-- Run as the setup/admin identity, with the demo database selected:
--   mysql --host 127.0.0.1 --user <setup user> rareeart_demo < db/security/roles.sql
--
-- "ON *" means "every table in the selected database", so the same file works
-- for any *_demo database. It is safe to rerun. It rebuilds the three roles
-- from scratch and reattaches them, so run it during setup, not mid-demo.
--
-- No password appears here. A missing account is created LOCKED with no
-- password, so this file can never create a usable login. Passwords are set
-- separately from Secret Manager (see the doc).

-- ---------------------------------------------------------------------------
-- 1. Roles: one per kind of database user.
-- ---------------------------------------------------------------------------
DROP ROLE IF EXISTS 'redb_app_runtime', 'redb_developer', 'redb_readonly';
CREATE ROLE 'redb_app_runtime', 'redb_developer', 'redb_readonly';

-- Read-only: graders, reporting, and screenshots. Can look at everything,
-- change nothing.
GRANT SELECT, SHOW VIEW ON * TO 'redb_readonly';

-- End users, through the API on Cloud Run. Reads everything; writes only the
-- tables the application changes. No schema changes, no deletes outside the
-- user's own submission data, and Audit_Snapshot is append-only: the app can
-- add audit history but never edit or erase it.
GRANT SELECT ON * TO 'redb_app_runtime';
GRANT INSERT, UPDATE ON `User` TO 'redb_app_runtime';
GRANT INSERT, UPDATE, DELETE ON `Session` TO 'redb_app_runtime';
GRANT INSERT, UPDATE, DELETE ON `Measurement` TO 'redb_app_runtime';
GRANT INSERT, UPDATE, DELETE ON `Normalized_Property` TO 'redb_app_runtime';
GRANT INSERT ON `Audit_Snapshot` TO 'redb_app_runtime';
-- Contact messages (#22) are sent and marked handled, never deleted.
GRANT INSERT, UPDATE ON `Contact_Message` TO 'redb_app_runtime';
-- Dataset_Version.revision is bumped by Measurement triggers, which run with
-- their definer's privileges, so the runtime needs no direct grant on it.

-- Developers (team members). Can query and change data and evolve the schema
-- of this one database, but cannot DROP tables, grant access to anyone else,
-- or touch other databases or server settings.
GRANT SELECT, INSERT, UPDATE, DELETE,
      CREATE, ALTER, INDEX, REFERENCES,
      CREATE VIEW, SHOW VIEW, TRIGGER,
      CREATE ROUTINE, ALTER ROUTINE, EXECUTE,
      CREATE TEMPORARY TABLES, LOCK TABLES
  ON * TO 'redb_developer';

-- ---------------------------------------------------------------------------
-- 2. Accounts. IF NOT EXISTS leaves existing accounts and passwords alone.
-- ---------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'redb_app'@'%' ACCOUNT LOCK;
CREATE USER IF NOT EXISTS 'redb_reader'@'%' ACCOUNT LOCK;
CREATE USER IF NOT EXISTS 'redb_dev_tommy'@'%' ACCOUNT LOCK;
CREATE USER IF NOT EXISTS 'redb_dev_roy'@'%' ACCOUNT LOCK;
CREATE USER IF NOT EXISTS 'redb_dev_jose'@'%' ACCOUNT LOCK;
CREATE USER IF NOT EXISTS 'redb_dev_isaac'@'%' ACCOUNT LOCK;

-- ---------------------------------------------------------------------------
-- 3. REVOKE everything these accounts hold directly on the selected database,
--    so each one ends up with exactly its role. Cloud SQL gives accounts
--    created with gcloud or the console the broad cloudsqlsuperuser role, so
--    that is revoked too (a warning, not an error, where the role does not
--    exist).
--
--    The revokes are scoped to the selected database on purpose. The global
--    form, REVOKE ALL PRIVILEGES, GRANT OPTION FROM <accounts>, also walks
--    every schema, and on Cloud SQL the admin role (cloudsqlsuperuser) has no
--    privileges on the protected system schemas (mysql, sys,
--    performance_schema), so the server refuses it (for example ERROR 3879
--    with partial revokes enabled). These statements need only the admin's
--    own rights on this database. No global revoke is needed: this script
--    grants these accounts nothing globally, and the global privileges Cloud
--    SQL adds come through cloudsqlsuperuser, which is revoked below.
-- ---------------------------------------------------------------------------
REVOKE IF EXISTS ALL PRIVILEGES ON *
  FROM 'redb_app'@'%', 'redb_reader'@'%', 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%',
       'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';
REVOKE IF EXISTS GRANT OPTION ON *
  FROM 'redb_app'@'%', 'redb_reader'@'%', 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%',
       'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';
REVOKE IF EXISTS 'cloudsqlsuperuser'
  FROM 'redb_app'@'%', 'redb_reader'@'%', 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%',
       'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';

-- ---------------------------------------------------------------------------
-- 4. GRANT each account its role and make the role active at login.
-- ---------------------------------------------------------------------------
GRANT 'redb_app_runtime' TO 'redb_app'@'%';
GRANT 'redb_readonly' TO 'redb_reader'@'%';
GRANT 'redb_developer'
  TO 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%', 'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';
SET DEFAULT ROLE ALL
  TO 'redb_app'@'%', 'redb_reader'@'%', 'redb_dev_tommy'@'%', 'redb_dev_roy'@'%',
     'redb_dev_jose'@'%', 'redb_dev_isaac'@'%';

-- Check any account with, for example:
--   SHOW GRANTS FOR 'redb_app'@'%' USING 'redb_app_runtime';
