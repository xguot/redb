# Backend API

A FastAPI service that reads the synthetic MySQL demo database and serves `/api` and the
built React app (`frontend/dist`) from one address, which is the Cloud Run layout. The API
contract and example responses are in [../docs/api_contract.md](../docs/api_contract.md).

This code was written for this repository. It does not depend on the original rare-earth
backend, MongoDB, FireWorks, CIF files or any data directory. Everything comes from SQL.

## Layout

| File | Purpose |
| --- | --- |
| `app/main.py` | App factory, routes, `{detail}` error handlers, health checks, frontend serving |
| `app/config.py` | Settings read from environment variables |
| `app/db.py` | Bounded connection pool, `get_connection` dependency, `transaction()` helper for writes |
| `app/filters.py` | `SearchFilters` model, validation, and the parameterized WHERE builder |
| `app/repository.py` | SQL for stats, search, exports, details and readiness |
| `app/provenance.py` | Selected-phase synthetic metadata and fictional reference authors |
| `app/crystal.py` | Crystal-system lookup, cell volume, symmetry-operation parser, site expansion |
| `tests/test_api_unit.py` | Tests that need no database |
| `tests/test_api_live.py` | Tests against a migrated demo database. Skipped unless `REDB_API_TEST_DB` is set. |

## Run locally

Use Python 3.12 and MySQL 8.4. The complete setup, runtime credentials, and
account-provisioning steps are in [the run guide](../docs/final/RUN_PROJECT.txt).

1. **Install and start MySQL** (macOS with Homebrew):
   ```sh
   brew install mysql@8.4
   /opt/homebrew/opt/mysql@8.4/bin/mysql.server start
   ```
2. **Load the database** from the repo root. This runs only once; later runs detect the
   existing dataset and skip the import.
   ```sh
   python3 -B scripts/setup_demo.py --mysql /opt/homebrew/opt/mysql@8.4/bin/mysql \
     --host 127.0.0.1 --user root
   ```
3. **Install the API dependencies and start the API** on http://127.0.0.1:8000:
   ```sh
   make api-venv
   make api-dev
   ```
4. **Run the UI**, using either option:
   - Hot-reload frontend: run `npm --prefix frontend run dev` and open http://127.0.0.1:5173.
     Vite forwards `/api` to port 8000.
   - Single address, like Cloud Run: run `npm --prefix frontend run build`, then open
     http://127.0.0.1:8000.

### Environment variables

Never commit credential values.

| Variable | Default | Notes |
| --- | --- | --- |
| `DB_USER` | `root` | On Cloud Run, use a least-privilege runtime user |
| `DB_PASSWORD` | empty | On Cloud Run, inject it from Secret Manager |
| `DB_NAME` | `rareeart_demo` | Must end in `_demo` |
| `DB_HOST` / `DB_PORT` | `127.0.0.1` / `3306` | Used for TCP connections |
| `DB_SOCKET` | — | Cloud Run Cloud SQL socket `/cloudsql/PROJECT:REGION:INSTANCE`. Takes precedence over host/port. |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `2` | Keep `max_instances × (pool + overflow)` below the Cloud SQL connection limit |
| `DB_POOL_TIMEOUT` | `10` s | How long a request waits for a free connection |
| `STATIC_DIR` | `frontend/dist` | Leave the build out to serve only the API |
| `STATS_CACHE_SECONDS` | `30` | Maximum age of the stats cache. The cache is also refreshed whenever the dataset revision changes. |
| `SESSION_HOURS` | `12` | Sign-in session lifetime |
| `SESSION_COOKIE_SECURE` | `true` | Set `false` only for local HTTP development. Never on Cloud Run. |
| `PORT` | `8080` in the container | Set by Cloud Run |

## Tests

```sh
make api-test                              # unit tests only
make api-test API_TEST_DB=rareeart_demo    # plus live MySQL tests
```

CI runs both in the `api-mysql-84` job of `.github/workflows/synthetic-data.yml`. That job
imports the seed into a disposable MySQL 8.4 database first.

The live tests check:
- Stats match the seed manifest.
- Record-type counts are correct.
- Pagination is stable and complete under every sort.
- Contains and exact element matching.
- Exports match search results under the same filters.
- The representative K₁ and its temperature come from the same observation.
- Every field the frontend reads is present.
- No private paths or DOI links appear in responses.
- Pending submissions stay private.
- Unknown IDs return 404.

## Container and Cloud Run

From the repo root:

```sh
docker build -t redb-app .
docker run -p 8080:8080 -e DB_HOST=host.docker.internal -e DB_PASSWORD=... redb-app
```

- The Dockerfile builds the React app in a Node stage, then copies only `backend/app` and
  `frontend/dist` into a `python:3.12-slim` image that runs as a non-root user.
- `.dockerignore` only lets through the files the build needs. Git history, `db/`, docs,
  scripts and local data are excluded, as #13 requires.
- The image starts uvicorn on `0.0.0.0:$PORT`.
- The seed is never baked into the image. Import it once with `scripts/setup_demo.py`; the
  app never seeds or migrates on startup.

On Cloud Run, attach the Cloud SQL instance and set:
- `DB_SOCKET=/cloudsql/<PROJECT:REGION:INSTANCE>`
- `DB_USER` and `DB_NAME`
- `DB_PASSWORD`, from Secret Manager

For the readiness check, use `/api/health/ready`. It confirms the database connection, that
10 migrations are applied, and that the `synthetic-demo` dataset marker is present.

The final container was built with Cloud Build and deployed to Cloud Run.
The MySQL/API and frontend CI jobs passed, and the hosted app passed a two-user
CRUD rehearsal. See [final verification](../docs/final/VERIFICATION.txt) for
the application revision, image digest, and checks performed.

## Accounts and demo logins (#8)

Routes, cookies, CSRF and errors are in [../docs/auth_contract.md](../docs/auth_contract.md).
Locally, run the API with `SESSION_COOKIE_SECURE=false`. To create a usable curator, run
from `backend/`:

```sh
.venv/bin/python -m app.provision --username demo_curator --role curator --generate
```

The command prints only the generated password to stdout, so on GCP you can pipe it into
Secret Manager. See the contract for details.

## Contact form (#22)

Routes, limits and errors are in [../docs/contact_contract.md](../docs/contact_contract.md).
Anyone can post a message; only curators can read and close them.

| Route | Who |
| --- | --- |
| `POST /api/contact` | Anyone. At most 5 messages per email per hour. |
| `GET /api/review/messages?status=new` | Curators |
| `POST /api/review/messages/{id}` | Curators. Marks a message handled. |

The table needs migration `010_contact_message.sql`, and the readiness check expects 10
migrations. The runtime database role needs `INSERT` and `UPDATE` on `Contact_Message`, which
`db/security/roles.sql` grants.

## Adding routers (#8–#10)

1. Create `app/routers/<name>.py` with an `APIRouter`.
2. Include it in `create_app()` before the `/api/{rest:path}` catch-all. A router with fixed paths under
   `/api/review/` must come before `review.router`, whose `GET /api/review/{id}` matches any one segment.
3. Use `Depends(get_connection)` for reads and `with transaction() as conn:` for writes.
4. Protect routes with `require_user`, `require_writer` (adds the CSRF check) or
   `require_role(...)` from `app/auth.py`.
5. Raise `HTTPException(status, "message")` for errors.
