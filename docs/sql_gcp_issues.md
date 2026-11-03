**Synthetic SQL demo on GCP: GitHub issue assignments**

The 12 existing issues keep their numbers and team ownership. They now target
Cloud Run and Cloud SQL for MySQL using only
[`db/demo/synthetic_demo.sql`](../db/demo/synthetic_demo.sql). XAMPP is optional
for local development. Each issue includes tasks, acceptance criteria,
dependency reasons, early handoffs, and the synthetic-only deployment boundary.

| Owner | Workstream | Issues |
| --- | --- | --- |
| Tommy Guo (@xguot) | Database and Cloud SQL | [#2 Schema/migrations](https://github.com/xguot/redb/issues/2), [#3 Synthetic Cloud SQL import](https://github.com/xguot/redb/issues/3), [#4 MySQL verification/restore](https://github.com/xguot/redb/issues/4) |
| Roy Alcala (@royalcala05) | SQL-backed APIs | [#5 Backend/runtime contract](https://github.com/xguot/redb/issues/5), [#6 Search/stats/exports](https://github.com/xguot/redb/issues/6), [#7 Synthetic details/geometry](https://github.com/xguot/redb/issues/7) |
| Jose Herrera (@hejoric) | Authentication and editing | [#8 Persistent accounts/sessions](https://github.com/xguot/redb/issues/8), [#9 CRUD/audit](https://github.com/xguot/redb/issues/9), [#10 Demo curation/permissions](https://github.com/xguot/redb/issues/10) |
| Isaac You (@isaacyou0604) | UI and GCP integration | [#11 Explorer UI](https://github.com/xguot/redb/issues/11), [#12 Account/submission/review UI](https://github.com/xguot/redb/issues/12), [#13 Cloud Run/Cloud SQL deployment](https://github.com/xguot/redb/issues/13) |

**Required inputs for completion**

| Issue | Required issue inputs |
| --- | --- |
| #2 | None |
| #3 | #2 |
| #4 | #2, #3 |
| #5 | #2's early schema handoff; scaffolding starts immediately |
| #6 | #2, #3, #5 |
| #7 | #2, #3, #5 |
| #8 | #2, #5 |
| #9 | #2, #5, #8 |
| #10 | #9, #6 |
| #11 | #6, #7; use #5's examples early |
| #12 | #8, #9, #10, and #11's initial React scaffolding only |
| #13 | #4, #6, #7, #10, #11, #12 for final rollout/rehearsal |

The completion graph has no cycles. These links do not mean that all work must
wait for a predecessor issue to close. #2 and #5 begin together; UI work begins
with sample responses. #13's early project/instance/connection, secrets, and
clean-build handoffs unblock #3/#5/#8 before final website deployment.

**Dataset and cloud scope**

Use the committed manifest's synthetic baseline. Original research snapshots, source parsing, and CSV archives have been
removed; the demo must not reintroduce them. The seed is already generated and committed; the remaining work is cloud
import, application migrations, APIs/UI, usable accounts, and deployment.

No task requires source CIFs/CSV/dumps or a source-data filesystem mount.
Use fresh clones after the history cleanup and enable the repository hooks.
Cloud uploads must use an explicit application allowlist and the single
synthetic seed, excluding Git history. All screens/exports identify the data as
synthetic and fictional reference IDs stay unlinked to DOI services.

See the [GCP team plan](sql_gcp_team_plan.md) for architecture, scope, and release
checks, and [the demo guide](../db/demo/README.md) for seed usage and generation.
