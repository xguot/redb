**Synthetic RareEarth demo dataset**

`synthetic_demo.sql` is a self-contained MySQL/MariaDB seed for the separate
`rareeart_demo` database. It includes the existing 19 table definitions and
independently generated data:

- 3,311 artificial structures across seven crystal systems.
- 4,648 synthetic magnetic observations, with grades, rejection codes, and
  deliberately missing normalized values.
- 1,232 fictional references and their fictional authors.
- Five disabled account fixtures spanning curator, researcher, and viewer roles.
- Atomic sites, symmetry operations, cell parameters, and toy crystal-field
  coefficients for testing joins and the crystal viewer.

**This is the only initial dataset needed for the GCP demo.** The independently
generated seed is suitable to commit to GitHub and use on GCP; no Pearson/ICSD
files, original CSV, or historical SQL dump is required. The planned hosted stack
is React/FastAPI on Cloud Run and MySQL on Cloud SQL. XAMPP remains optional for
local development. See the [GCP team plan](../../docs/sql_gcp_team_plan.md).

**Every record is demonstration data. These are not experimental results or
validated material structures.** Chemical compositions can occur naturally;
their generated geometry and properties here make no scientific claim.

The generator reads only the repository-owned table definitions in
`db/mysql/01_schema.sql`. It never reads the source CSV, CIF directories, legacy
SQL dump, or Milestone 2 data. Symmetry operations are constructed mathematically,
and coordinates are generated independently. Structure source IDs use
`SYNTHETIC` / `SYN-...`; private file paths and vendor database codes are NULL.

**Import into a fresh demo database**

For native XAMPP on macOS, start its database and run from the repository root:

```sh
/Applications/XAMPP/xamppfiles/bin/mysql -u root -p < db/demo/synthetic_demo.sql
```

With a MySQL/MariaDB client on your PATH:

```sh
mysql -u root -p < db/demo/synthetic_demo.sql
```

In phpMyAdmin, use Import to select `synthetic_demo.sql` with an account allowed
to create the demo database. Configure the application to use `rareeart_demo`.
The file creates its tables and intentionally fails if those tables already
exist; it does not drop tables or disable foreign-key checks. The historical source-data loaders have been removed; only this synthetic
fixture is part of the repository.

This seed uses the repository's 19-table base schema. Sessions, pending-review fields,
and other planned application migrations are separate implementation tasks.
The disabled account fixtures are not login credentials; provision actual demo
accounts through the future application's registration or curator setup flow.

**Regenerate or verify**

Python 3.10 or newer is sufficient; the generator uses the standard library.

```sh
python3 scripts/build_synthetic_demo.py
python3 scripts/build_synthetic_demo.py --check
python3 -B -m unittest discover -s tests -p 'test_synthetic_demo.py'
```

The fixed seed is `4750`. `synthetic_demo.json` records table counts, grade and
crystal-system counts, schema and output SHA-256 hashes, and exact SQL size.
Output contains no generation timestamp, so the same inputs are reproducible.
Derived cell volumes are rounded to six decimal places before decimal energy
conversion, keeping generated numeric output stable across local and CI systems.

For a smaller separate fixture:

```sh
python3 scripts/build_synthetic_demo.py --structures 50 --measurements 200 --publications 30 --database small_demo --output /tmp/synthetic_small.sql
```

All database names must end in `_demo`. No individual CIF files are needed:
the database holds the generated lattice, asymmetric-unit sites, and symmetry
operations. A viewer adapter can expand those sites using its normal geometry
code. Repeated compositions intentionally represent multiple artificial phases;
some structures intentionally have no observations.

**Validation**

The committed seed was imported into an isolated XAMPP MariaDB 10.4.28 server
with foreign-key checks, strict mode, and `ONLY_FULL_GROUP_BY` enabled. All 19
table counts matched the manifest. Invalid JSON, roles, grades, foreign keys,
duplicate source IDs, and deletion of referenced structures were rejected.
Reimporting stopped without replacing rows. A DBMS export restored into a second
database with matching counts and data checks. The synthetic-generator tests
also cover independent generation, mathematical geometry consistency, disabled
account fixtures, reproducibility, and stale-output detection. The live import
verification used MariaDB; it was not run against Oracle MySQL.

**Application display and deployment**

Show a prominent “Synthetic demonstration data” label in the UI and exports.
Reference IDs such as `synthetic:publication:000001` are placeholders in the
existing required `doi` column, not real DOIs; do not render them as DOI links.
The toy crystal-field coefficients use arbitrary demo units.

For Cloud SQL, import this seed into a fresh `rareeart_demo` database, then apply
the application migrations as a controlled setup step. Record the actual MySQL
version and verify the manifest counts before users create submissions. Do not
reseed on each Cloud Run startup. The target-MySQL verification and cloud rollout
remain tracked implementation work; only the MariaDB validation above has been
performed so far.

For a demo deployment, package this seed and the application code explicitly.
Original research data, derived dumps, reports, and screenshots have been
removed from the repository and its rewritten branch history. Do not reintroduce
them. Keep all external original research material out of builds, imports, and
public downloads. The synthetic seed requires no external data.
Use a clean application-file allowlist for cloud uploads and container builds,
excluding Git history as well. A `.dockerignore` alone does not prevent a source
upload from retrieving files outside the approved application context. Run
`make check` and enable `.githooks` before contributing; use a fresh clone after
the history cleanup.
