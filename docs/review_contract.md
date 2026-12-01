# Curator review API (#10, used by #12)

**This is demo curation of synthetic data, not scientific validation.** Every review response
carries that sentence in a `notice` field. Show it in the UI next to review controls and
review history.

Only signed-in curators can use these routes. Signed-out users get 401, and researchers and
viewers get 403. Every write needs the `X-CSRF-Token` header ([auth_contract.md](auth_contract.md)).
Submissions use the shape documented in [submissions_contract.md](submissions_contract.md).
Contact form messages sent to curators have their own routes under `/api/review/messages`, in
[contact_contract.md](contact_contract.md).

| Route | Purpose |
| --- | --- |
| `GET /api/review/queue?status=pending&page=1&page_size=25` | Researcher submissions in one state (`pending` by default, or `approved`/`rejected`), oldest change first |
| `GET /api/review/{id}` | One submission, whoever owns it |
| `POST /api/review/{id}` | Approve with a grade, or reject |
| `GET /api/submissions/{id}/history` | Audit trail. Curators can read any record's history. |

## Decisions

```http
POST /api/review/meas-4658
Content-Type: application/json
X-CSRF-Token: <csrf_token>

{"decision": "approve", "grade": "B"}
{"decision": "approve", "grade": "Not usable", "reason_code": "#03"}
{"decision": "reject"}
```

| Decision | Allowed from | Result |
| --- | --- | --- |
| `approve` + `grade` | `pending`, `rejected`, or `approved` (re-grade) | `approved`, public in search, details, exports and stats |
| `reject` | `pending`, or `approved` (retract) | `rejected`, no grade, hidden from the public catalog |

- `grade` is `A`, `B`, `C` or `Not usable`.
- `Not usable` requires a `reason_code` from `#01` to `#11` (labels in `Reason_Code`), and the
  other grades must not have one.
- A rejection takes no grade or reason code. **Rejected** is a review status (kept out of the
  catalog). **Not usable** is a quality grade on an approved, public record. They are separate
  things.
- When a researcher edits any submission, it goes back to `pending` and returns to the queue.

The response is the updated submission plus `notice`:

```json
{"_id": "meas-4658", "review_status": "approved", "grade": "Not usable",
 "not_usable_reason_code": "#03", "grade_reason": "Synthetic reason 03",
 "reviewed_by": "demo_curator", "reviewed_at": "2026-11-30T02:11:16Z", "...": "...",
 "notice": "Demo curation of synthetic data, not scientific validation."}
```

## Errors

| Status | `detail` | When |
| --- | --- | --- |
| 401 | `Sign in required` | Signed out |
| 403 | `This action requires the curator role` | Researcher or viewer |
| 403 | `Curators cannot review their own submissions` | A curator reviewing their own data |
| 403 | `Missing or invalid CSRF token` | No `X-CSRF-Token` |
| 404 | `Submission not found` | Unknown ID or a seed example. Seed examples are reference data. |
| 409 | `Cannot reject a submission that is rejected` | Transition not allowed (also `Cannot approve ...`) |
| 422 | `body: approving requires a grade` | Missing grade |
| 422 | `body: a reason code is required for the Not usable grade, and only for it` | Reason code mismatch |
| 422 | `body: a rejection takes no grade or reason code` | Grade sent with a rejection |

## Guarantees

- Each decision locks the row, checks the transition, updates `review_status`, `grade`,
  `not_usable_reason_code`, `reviewed_by` and `reviewed_at`, and inserts an `Audit_Snapshot`
  (`action = 'review'`) with the full before and after state, all in one transaction. A
  rejected request changes nothing.
- The `Measurement` triggers bump `Dataset_Version.revision` in the same transaction, so stats
  caches on every Cloud Run instance refresh. Search, details, exports and stats change
  together.
- Review state, sessions and audit history live in Cloud SQL. A restart or a new instance sees
  the same state.
