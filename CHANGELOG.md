# Changelog

Notable changes by branch and issue. Newest first. Each entry says what changed, why, and
how it was verified.

## 2026-12-06 — Repository cleanup

- Removed superseded planning/handoff documents, the draft security report,
  and the old milestone E-R source. The final schema and Mermaid diagrams remain
  in `docs/final/`.
- Updated the project, frontend, backend, dataset, and Cloud SQL guides to describe
  the deployed application. Removed the obsolete LaTeX Makefile target.
- Removed local ZIP packages and their packaging notes/checksums. Source code
  remains directly available through the public GitHub repository.
- Preserved the synthetic seed, generator input schema, migrations, tests,
  dependency lockfile, attribution, security configuration, and final deliverables.
- Verified local documentation links and ran the repository data/integrity checks.

## 2026-12-01 — `api/search-k1-spacegroup`, PR #32 (#6)

### Added
- **Search filters `space_group`, `k1_min` and `k1_max`** on `/api/materials` and both exports.
  They complete the filter list in #6. `space_group` is an International Tables number
  (1–230); the K₁ thresholds are in J/m³. Both apply to the representative structure and
  observation already shown in results, so search, sorting and exports stay consistent.
  Materials with no representative K₁ never match a threshold. Invalid, non-finite or
  inverted ranges return 422.

### Verified
- Offline unit tests cover parsing, rejection and bound parameters.
- Live MySQL tests in CI (`api-mysql-84`) check threshold results against the
  representative K₁ values, the space-group filter against each material's structure, and
  search/export agreement under the new filters.

## 2026-11-10 — `api/backend-contract`, PR #15 (#5; partial #6 and #7)

Branched from `feat/react-ui-handoff`, so it includes the frontend handoff for #11.

### Added
- **`backend/`: new FastAPI service.** It was written from scratch because the original
  rare-earth backend is not available in this repository.
  - **Configuration:** settings come from environment variables (`DB_*`, `STATIC_DIR`,
    `STATS_CACHE_SECONDS`). Cloud SQL Unix-socket connections are supported. The service
    refuses to start against a database whose name does not end in `_demo`.
  - **Connection pool:** a bounded SQLAlchemy pool over PyMySQL, opened lazily. No connection
    is made at startup, and the app never seeds or migrates the database.
  - **Search filters:** a typed `SearchFilters` model and a WHERE builder where every user
    value is a bound parameter.
  - **Routes:**
    - `/api/stats`
    - `/api/materials`
    - `/api/materials/{id}`
    - `/api/materials/export.csv`
    - `/api/materials/export.json`
    - `/api/health/live`
    - `/api/health/ready`
  - **Errors:** every error body is `{"detail": string}`. Database errors return 503 and log
    only the exception class name.
  - **Frontend serving:** serves `frontend/dist` with SPA fallback on the same origin as the
    API.
  - **Stats cache:** keyed on `Dataset_Version.revision`, so all instances refresh after
    writes.
  - **Symmetry expansion:** computes `expanded_sites` for the 3D viewer from
    `symmetry_positions`.
  - **Write helper:** a `transaction()` helper for the upcoming auth, CRUD and review
    routers.
- **`backend/tests/`:** 11 unit tests that need no database, and 12 live MySQL tests that run
  when `REDB_API_TEST_DB` is set.
- **`docs/api_contract.md`:** routes, ID formats, filters, units, missing-value rules, and
  trimmed real example responses.
- **`Dockerfile` and `.dockerignore`:** a two-stage image (Node build, then Python 3.12
  slim, run as a non-root user) built from an allowlisted context. It listens on
  `0.0.0.0:$PORT`.
- **`Makefile`:** `api-venv`, `api-dev` and `api-test` targets.
- **CI:** an `api-mysql-84` job imports the seed into MySQL 8.4 and runs the API tests.
- **`CHANGELOG.md`:** this file.

### Changed
- **`README.md`:** the deployment-status paragraph and repository layout now cover the
  backend, the Dockerfile, the API contract and the changelog.
- **`frontend/README.md`:** setup now points to the backend; the integration section links
  to the contract and marks the items #5 completed.
- **`.gitignore`:** ignores `backend/.venv/`.

### Decisions recorded in the contract
- **ID formats:** materials are `comp-<composition_id>`, structures `SYN-NNNNNN`,
  measurements `meas-<id>`, and crystal-field records `cfp-<id>`.
- **Representative observation:** the approved A/B/C observation with the best grade, ties
  broken by lowest ID. K₁ and its temperature both come from it. A search row's crystal
  system comes from that observation's structure.
- **Health paths:** `/api/health/*` instead of `/healthz`, because Cloud Run reserves some
  paths ending in `z`.
- **Normalized field names:** the API renames them to the names the UI reads
  (`k1_j_per_m3`, `k1_temperature_k`). `raw_properties` drops the seed's bookkeeping keys,
  and `raw_properties.k1` is always present.

### Verified
- Local MySQL 8.4.13: `scripts/setup_demo.py` ran, and
  `scripts/verify_application_db.py --baseline` passed.
- `make api-test API_TEST_DB=rareeart_demo`: 23 of 23 tests pass.
- `expanded_sites` counts match the summed site multiplicities for all 3,311 structures.
- The UI was checked in a browser against the local API: dashboard, search table, details
  popup and 3D viewer, with no console errors.
- `npm --prefix frontend test` and `npm --prefix frontend run build` pass.

### Not done yet
- **#5:**
  - The Cloud SQL connection has not been checked against a real instance; that needs the
    #13 handoff.
  - The Docker image has not been built, because Docker isn't available locally and CI
    doesn't build it.
- **#6:**
  - Export and search agreement has been checked only against the baseline data, not after
    application writes.
  - The test run on Cloud SQL itself is still to do.
- **#7:**
  - Geometry for non-orthogonal cells relies on the frontend's existing conversion code.
  - The no-geometry fallback for structures is implemented, but this seed has no structure
    that triggers it, so it hasn't been exercised.
- **Not started (owned by others):** auth, CRUD and review routers (#8–#10, Jose) and the
  deployment itself (#13).
