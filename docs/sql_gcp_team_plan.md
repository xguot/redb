**RareEarth synthetic SQL demo on Google Cloud Platform**

The team will deliver the materials explorer using synthetic data on Google
Cloud Platform (GCP). Tommy owns the database and its integrity, Roy the
SQL-backed APIs, Jose authentication and editing, and Isaac the UI and cloud
integration. Each owner tests and documents their component.

The [12 GitHub issues](sql_gcp_issues.md) are the implementation tracker. This
plan supersedes the earlier XAMPP deployment plan. The SQL schema and the current synthetic-demo documents are the design
references. Original research records and derived artifacts have been removed.
History was restarted; contributors must use fresh clones.
This update changes the plan; it does not provision cloud resources or claim
that the application is already deployed.

**One initial dataset**

The only initial scientific dataset is
[`db/demo/synthetic_demo.sql`](../db/demo/synthetic_demo.sql). It contains the
existing 19 table definitions and independent artificial records. Its generator
reads only repository-owned schema definitions; it does not read the original
CSV, CIF directories, historical SQL dumps, or real-data snapshots.

| Baseline | Value |
| --- | ---: |
| SQL size and hashes | See the committed manifest |
| Artificial structures | 3,311 |
| Synthetic measurements | 4,648 |
| Fictional references | 1,232 |
| Compositions | 102 |
| Crystal systems | 7 |
| Grades A / B / C / Not usable | 775 / 775 / 2,324 / 774 |
| Measurements with normalized values | 3,522 |
| Structure-only structures / compositions | 832 / 26 |

The [manifest](../db/demo/synthetic_demo.json) is the baseline count/hash
reference. All values are demonstration data. `SYNTHETIC` / `SYN-...` source IDs
are independent, vendor codes and CIF paths are NULL, and
`synthetic:publication:...` values are fictional placeholders in the existing
required DOI column. They must not become DOI links. The five seed user fixtures
have disabled passwords; working demo accounts are provisioned separately.

This synthetic seed is suitable for the GitHub/GCP demo. That statement applies
to the generated seed. The repository no longer includes original datasets or
their reports/dumps. Do not reintroduce CIFs/CSV, historical real-data seeds,
snapshots, source-data reports/assets, or old Git history. No additional
scientific data source or individual CIF file is needed.

**Cloud architecture**

```mermaid
flowchart LR
    Browser[Browser over HTTPS] --> Run[Cloud Run: React build and FastAPI]
    Run --> SQL[(Cloud SQL for MySQL: rareeart_demo)]
    Secrets[Secret Manager] --> Run
    Image[Artifact Registry: reviewed application image] --> Run
    Seed[Synthetic SQL seed only] --> Import[Controlled database import and migrations]
    Import --> SQL
```

Cloud Run serves the frontend and `/api` on one origin; no Apache/XAMPP server
is needed in the hosted stack. The process follows Cloud Run's
[runtime contract](https://docs.cloud.google.com/run/docs/container-contract),
listening on `0.0.0.0` and the injected `PORT`. The planned database target is
MySQL 8.4, subject to the course's required version and the
[Cloud SQL version policy](https://docs.cloud.google.com/sql/docs/mysql/db-versions).

Use the supported [Cloud Run/Cloud SQL connection](https://docs.cloud.google.com/sql/docs/mysql/connect-run),
scoped runtime credentials, and [Secret Manager configuration](https://docs.cloud.google.com/run/docs/configuring/services/secrets).
Bound connection pools and Cloud Run instance counts for the chosen database.
Sessions, submissions, reviews, audit history, and shared dataset/version state
live in MySQL, so restarts and multiple instances preserve behavior.

Import the single seed and run migrations as a controlled operation. A web
instance must not reset or seed the database at startup. If Cloud Storage is
used for SQL import staging, upload only the synthetic SQL and manifest with
scoped access. A schema/data export and restore must be tested on the actual
MySQL target; the current fixture has been verified on XAMPP MariaDB 10.4.28.

Build from a clean allowlisted application directory. Enable the repository hooks and run the data-policy checks before committing.
A local image build can
push only the resulting image to Artifact Registry; a cloud source build can
receive only the clean directory. Do not upload the repository root or attach
the original repository to a cloud build trigger that fetches its licensed
files/history. `.gcloudignore` and `.dockerignore` are additional controls, not
a replacement for the clean source boundary. See Google's
[source-upload filtering reference](https://docs.cloud.google.com/sdk/gcloud/reference/topic/gcloudignore).

**Four-person division**

| Owner | Issues | Deliverables |
| --- | --- | --- |
| Tommy Guo | #2, #3, #4 | Application migrations, synthetic seed import, MySQL verification and restore evidence |
| Roy Alcala | #5, #6, #7 | Cloud SQL repository, API/runtime contract, search/stats/exports, synthetic detail/geometry APIs |
| Jose Herrera | #8, #9, #10 | Persistent auth/sessions, owner-scoped CRUD, durable audit, demo curation and permission checks |
| Isaac You | #11, #12, #13 | React explorer/forms, synthetic labeling, clean build, GCP deployment and complete demo rehearsal |

Tommy starts from the current 19-table seed rather than rebuilding research
imports. Versioned migrations add composition/element membership, sessions,
review fields, timestamps, audit snapshots, a synthetic reason-code lookup,
typed normalized properties, and dataset/version metadata. New submissions use
an auto-increment ID and a nullable source index. Imported grades and synthetic
provenance remain traceable. There is no real CSV archive requirement.

Roy replaces MongoDB query dictionaries with shared typed SQL filters and keeps
stable HTTP response shapes. Element-set semantics, representative-observation
selection, K1 thresholds, pagination, and exports must agree. Representative K1
and temperature come from the same approved usable observation. Statistics count
compositions, structures, and observations separately. A SQL-backed version key
keeps per-instance caches consistent after writes. Viewer geometry is expanded
from the synthetic SQL sites, lattice, and operations; the runtime reads no CIF.

Jose uses real password hashes and SQL sessions rather than the disabled user
fixtures. A controlled setup command provisions a usable curator. Researcher
ownership is enforced in SQL; grade and approval changes require a curator.
Submissions, normalization, audit snapshots, and shared-version changes are
transactional. Review status and quality grade remain distinct. Cookies/CSRF
must work over the hosted HTTPS origin and after instance restart.

Isaac reuses React code and attribution without copying data/snapshots. Screens
and exports prominently say “Synthetic demonstration data”; fictional references
stay fictional. He builds the explorer, accounts, submissions, and review UI
against shared examples, then integrates live APIs. He also owns the early GCP
configuration/build handoffs and final rollout guide. Raw CIF/legacy-download
controls and MongoDB/FireWorks workflow panels are outside the hosted demo.

**Dependencies and early handoffs**

The linked issues contain the detailed dependency reasons. #2 and #5 start in
parallel: Roy can prepare the backend and API examples while Tommy publishes
the first schema. #5 needs that schema for final readiness integration.

#13 has two stages. Infrastructure/build planning and the Cloud SQL connection
handoff start early, unblocking #3, #5, and #8. Final deployment/rehearsal depends
on the finished application. The final deployment issue must not prevent the
database and API work from starting.

#11 can build from #5's examples while #6/#7 are developed. #12 needs #11's
initial React scaffolding/API client, then both UI tasks progress together.
The required-completion dependency graph has no cycles.

**Shared HTTP contract**

| Routes | Owner |
| --- | --- |
| Stats, material search/detail, structure detail, quality-reason lookup | Roy |
| Filtered CSV/JSON exports and liveness/readiness | Roy |
| Registration/login/logout/current-user | Jose |
| My submissions and measurement create/edit/delete | Jose |
| Curator queue and review | Jose |

Keep search responses `{items, total, page, page_size}` and errors
`{detail: string}`. Agree on synthetic reference fields, stable IDs, null values,
session/CSRF behavior, and review-state transitions before separate
implementations diverge. Synthetic public browsing and authenticated application
writes do not expose database administration or provisioning endpoints.

**Suggested ten-working-day sequence**

| Time | Shared result |
| --- | --- |
| Day 1 | Freeze synthetic scope, MySQL version, data/API contracts, and clean-build rules; begin #2/#5 and #13's early handoffs. |
| Days 2–3 | Seed import and first migrations, Cloud SQL connection, SQL sessions, and React scaffolding. |
| Days 4–6 | Search/detail/exports, CRUD/review, and UI integration using synthetic data. |
| Days 7–8 | Target-MySQL, cross-user, restart/cache, geometry, and export consistency checks. |
| Days 9–10 | Clean image/source inspection, GCP rollout, independent restore, complete HTTPS demo, and report evidence. |

**Release acceptance**

A fresh seed/migration setup and independent restore must work on the selected
MySQL version. Search, details, exports, and statistics must agree; roles and
ownership must hold under direct API calls; restarts must preserve sessions and
data. The upload context, image, staging artifacts, and database must contain
only approved application material and the synthetic dataset. Document the
deployed URL, image revision, seed hash, migrations, tested engine version,
resource/cost configuration, and cleanup/rollback steps. XAMPP remains an
optional local convenience and is not required by the GCP runtime.
