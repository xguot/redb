# Researcher submissions API (#9, used by #10 and #12)

Signed-in researchers and curators manage their own synthetic measurements. Viewers get 403
and signed-out users get 401. Sign-in, CSRF and error conventions are in
[auth_contract.md](auth_contract.md). Every write needs the `X-CSRF-Token` header.

| Route | Purpose | Success |
| --- | --- | --- |
| `GET /api/submissions?page=1&page_size=25` | My submissions, newest first (max 100 per page) | 200 |
| `POST /api/submissions` | Create a submission. It starts **pending** with no grade. | 201 |
| `GET /api/submissions/{id}` | One of my submissions | 200 |
| `PATCH /api/submissions/{id}` | Change some fields. The record goes back to **pending**. | 200 |
| `DELETE /api/submissions/{id}` | Delete my submission. Its audit history is kept. | 204 |
| `GET /api/submissions/{id}/history` | Audit trail, still available after deletion | 200 |

Curator decisions are documented in [review_contract.md](review_contract.md) (#10).

IDs look like `meas-4658`. Someone else's ID and an unknown ID both return
`404 Submission not found`, so IDs reveal nothing. Seed examples are reference data and can't
be edited or deleted through the API.

## Create

```http
POST /api/submissions
Content-Type: application/json
X-CSRF-Token: <csrf_token>

{
  "structure_id": "SYN-000001",
  "publication": "synthetic:publication:000001",
  "k1": {"value": 4.25, "units": "MJ/m^3", "temperature_K": 300},
  "curie_temperature": {"value": 550, "units": "K"},
  "experimental": false
}
```

| Field | Rule |
| --- | --- |
| `structure_id` | An existing synthetic structure code, `SYN-NNNNNN`. Any material detail page lists them. |
| `publication` | An existing fictional reference, `synthetic:publication:NNNNNN`. Real DOIs are rejected. |
| `k1.value` | A finite number within ±1000 MJ/m³ once converted |
| `k1.units` | `MJ/m^3`, `kJ/m^3`, `J/m^3` or `erg/cm^3` |
| `k1.temperature_K` | Greater than 0 and at most 2000 |
| `curie_temperature` | Optional. `value` greater than 0 and at most 2000. Units are always `K`. |
| `experimental` | Optional, default `false` |

Anything else is rejected with 422, including `grade`, `review_status`, `submitted_by` and
raw JSON. The server builds the stored JSON itself, marks it `"synthetic": true`, and derives
the owner from the session. Only a curator can assign a grade or approve (#10).

## Edit

`PATCH` takes any subset of the create fields. Send `"curie_temperature": null` to remove it.
An empty body, or `null` for a required field, gets 422. Every successful edit:

- rebuilds the raw JSON and recomputes the normalized values (the JSON column and the typed
  `Normalized_Property` rows), the same way the seed generator does;
- sets `review_status` back to `pending` and clears `grade`, `reviewed_by` and `reviewed_at`,
  so an edited approved record leaves the public catalog until a curator reviews it again.

## Response

```json
{
  "_id": "meas-4658",
  "synthetic": true,
  "review_status": "pending",
  "grade": null,
  "not_usable_reason_code": null,
  "grade_reason": null,
  "submitted_by": "alice_demo",
  "reviewed_by": null,
  "structure": {"structure_id": "SYN-000001", "formula": "BFeSc", "material_id": "comp-23"},
  "publication": {"doi": "synthetic:publication:000001", "fictional": true},
  "experimental": false,
  "k1": {"value": 4.25, "units": "MJ/m^3", "temperature_K": 300.0},
  "curie_temperature": {"value": 550.0, "units": "K"},
  "normalized_properties": {"k1_j_per_m3": 4250000.0, "k1_temperature_k": 300.0,
                            "k1_energy_j_per_fu": 1.60953329725e-21, "status": null},
  "created_at": "2026-11-30T02:06:31Z",
  "updated_at": "2026-11-30T02:06:31Z",
  "reviewed_at": null
}
```

`GET /api/submissions` returns `{"total", "page", "page_size", "items": [<the shape above>]}`.

## History

```json
{
  "_id": "meas-4658",
  "entries": [
    {"action": "create", "changed_at": "...Z", "changed_by": "alice_demo",
     "review_status": {"before": null, "after": "pending"},
     "grade": {"before": null, "after": null},
     "before": null, "after": {"...full stored state...": "..."}},
    {"action": "delete", "changed_by": "alice_demo",
     "review_status": {"before": "pending", "after": null}, "...": "..."}
  ]
}
```

`before` and `after` are the complete stored rows, including the raw and normalized JSON.
Curators can read any record's history. Researchers can read only their own.

## Guarantees

| Guarantee | How |
| --- | --- |
| Researchers can't touch each other's rows | Every `UPDATE` and `DELETE` has `submitted_by = <session user>` in its `WHERE` clause. The row is also locked (`SELECT ... FOR UPDATE`) before it changes. |
| No partial writes | The data change, the normalized rows and the `Audit_Snapshot` row commit in one transaction. A validation, reference or permission failure writes nothing. |
| Audit survives deletion | `Audit_Snapshot` has no foreign key to `Measurement`. The database role lets the app insert audit rows but never update or delete them ([db_security.md](db_security.md)). |
| Other instances see changes | `Measurement` triggers increment `Dataset_Version.revision` in the same transaction. The stats cache on every Cloud Run instance checks it. |
| Pending stays private | Public catalog routes show only `approved` records |
| No uploads | No route accepts CIF files or starts imports |
