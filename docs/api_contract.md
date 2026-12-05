# Public catalog API contract (#5, used by #6, #7, #11)

All routes are served by one FastAPI service under `/api`, from the same address as the React
build. Every record is **synthetic demonstration data**. Grades, values, structures and
references are fictional, and the reference IDs are not DOIs.

The examples below are trimmed real responses from the local `rareeart_demo` database,
loaded with `scripts/setup_demo.py`. Interactive docs are at `/docs` and the schema at
`/openapi.json`.

| Route | Purpose | Issue |
| --- | --- | --- |
| `GET /api/health/live` | Liveness check. Never touches the database. | #5 |
| `GET /api/health/ready` | Readiness check: database reachable, migrations applied, synthetic dataset marker present. | #5 |
| `GET /api/stats` | Catalog counts and chart data | #6 |
| `GET /api/materials` | Search with filters and pagination | #6 |
| `GET /api/materials/export.csv` | Same filters as search, every matching row, CSV | #6 |
| `GET /api/materials/export.json` | Same filters as search, every matching row, JSON | #6 |
| `GET /api/materials/{id}` | Material details: structures, viewer geometry, observations, crystal-field records | #7 |

The health checks are not at `/healthz` because Cloud Run reserves some URL paths that end
in `z`.

## Conventions

**Errors.** Every error response has the body `{"detail": "<string>"}`.

| Status | Meaning |
| --- | --- |
| 404 | Unknown material or unknown `/api` path |
| 422 | Invalid query value, e.g. `{"detail": "elements: Unknown element symbol: Xx"}` |
| 503 | Database unavailable, or readiness check failed |
| 500 | Unexpected server error |

Database and driver messages are never returned to the client or logged, because they can
contain connection details.

**Visibility.** Only measurements with `review_status = 'approved'` are visible anywhere in
this API. Pending and rejected submissions never are.

**IDs.** All IDs are stable, URL-safe strings.

| Record | Format | Example |
| --- | --- | --- |
| Material (one composition) | `comp-<Composition.composition_id>` | `comp-35` |
| Structure | `<Structure.source_code>` | `SYN-000123` |
| Measurement | `meas-<Measurement.measurement_id>` | `meas-97` |
| Crystal-field record | `cfp-<symmetry_data_combined.id>` | `cfp-21` |
| Reference | `synthetic:publication:NNNNNN` | Plain text only, never rendered as a DOI link |

**Units.**
- `k1` is in J/m³. The UI divides by 10⁶ to show MJ/m³.
- Temperatures are in kelvin.
- Lattice lengths are in Å, angles in degrees, and `volume` in Å³.

**Missing values.** A missing value is `null`; the API never fills one in.
- 1,126 seed observations deliberately have no normalized values. For those,
  `normalized_properties.k1_j_per_m3` is `null`, `status` is `"not_normalized"`, and the raw
  value stays in `raw_properties`.
- When a material's representative observation (defined under "Representative observation"
  below) is not normalized, its search row has `k1: null` and
  `normalization_status: "not_normalized"`.

**Representative observation.** For each material, this is the approved, usable (grade A, B
or C) observation with the best grade, with ties broken by the lowest measurement ID.
- `k1` and `temperature` always come from that same observation.
- The representative structure is that observation's structure. When the material has no
  usable observation, it is the material's lowest `structure_id`.
- The `crystal_system` of a search row, the crystal-system filter and the crystal-system
  chart all use the representative structure.

## `GET /api/stats`

Counts cover the whole catalog and ignore search filters. They are cached per server
process, and the cache is refreshed whenever `Dataset_Version.revision` changes. Database
triggers on `Measurement` increment the revision on every insert, update and delete, so all
Cloud Run instances refresh after any write.

```json
{
  "materials": 102,
  "structures": 3311,
  "measurements": 4648,
  "publications": 1232,
  "elements": {"Sc": 6, "Y": 6, "La": 6, "Ce": 6, "...": "one key per rare earth present"},
  "all_elements": {"B": 34, "Ce": 6, "Co": 17, "...": "every element present"},
  "crystal_systems": {"Cubic": 13, "Hexagonal": 14, "Monoclinic": 15, "Orthorhombic": 16,
                      "Tetragonal": 16, "Triclinic": 13, "Trigonal": 15},
  "grades": {"A": 775, "B": 775, "C": 2324, "Not usable": 774},
  "provenance": {"dataset": "SYNTHETIC DEMONSTRATION DATA", "synthetic": true,
                 "version_key": "synthetic-demo-v2", "seed_sha256": "e0c9ebff…",
                 "generated_at": "2026-11-10T19:00:26Z", "revision": 1}
}
```

What each field counts:
- `materials`: compositions.
- `measurements`: approved observations.
- `elements` and `all_elements`: compositions containing each element. `elements` lists
  rare earths only; `all_elements` covers every element.
- `crystal_systems`: compositions, by representative structure. The baseline values add up
  to 102.
- `grades`: approved observations per grade.

## `GET /api/materials`

The search and export routes accept the same query parameters. The frontend omits any
parameter that is empty or `false`.

| Param | Values | Default | Meaning |
| --- | --- | --- | --- |
| `q` | Up to 100 characters | — | Literal formula substring, or an exact material ID such as `comp-5` |
| `elements` | Comma-separated symbols, up to 10 | — | Material contains every listed element |
| `element_mode` | `contains`, `exact` | `contains` | `exact`: the composition has only the listed elements |
| `crystal_system` | Cubic, Hexagonal, Tetragonal, Trigonal, Orthorhombic, Monoclinic, Triclinic | — | Crystal system of the representative structure |
| `space_group` | 1 to 230 | — | International Tables space-group number of the representative structure (the one whose `space_group` symbol is shown) |
| `grade` | `A`, `B`, `C`, `Not usable` | — | Material has at least one approved observation with this grade |
| `record_kind` | `measured`, `structure_only`, `parameters_only` | — | `measured`: has approved observations. `structure_only`: has structures but no observations (26 at baseline). `parameters_only`: no observations but has crystal-field records (0 in this seed). |
| `source` | `SYNTHETIC` | `SYNTHETIC` | Any other value returns 422 |
| `k1_min` | Number, J/m³ | — | Representative K₁ is at least this value. Materials with no representative K₁ are excluded. |
| `k1_max` | Number, J/m³ | — | Representative K₁ is at most this value. Same exclusion. `k1_min` greater than `k1_max` returns 422. |
| `usable` | `true` | — | Has at least one approved A, B or C observation |
| `has_structure` | `true` | — | Has at least one linked structure |
| `sort` | `relevance`, `formula`, `measurements`, `k1_desc` | `relevance` | `relevance`: most usable observations, then most observations. `k1_desc`: rows with no K₁ go last. Every sort ends with a tie-break on formula, then ID, so pages are stable. |
| `page` | 1 to 10000 | 1 | |
| `page_size` | 1 to 100 | 12 | |

```json
{
  "total": 6,
  "page": 1,
  "page_size": 1,
  "items": [{
    "_id": "comp-8",
    "formula": "BCoSm",
    "elements": ["B", "Co", "Sm"],
    "crystal_system": "Tetragonal",
    "space_group": "P4",
    "structure_id": "SYN-000025",
    "k1": 3311680.0,
    "temperature": 125.0,
    "normalization_status": null,
    "grade": "A",
    "measurement_count": 62,
    "usable_count": 52,
    "structure_count": 33,
    "volume": 321.812656,
    "synthetic": true
  }]
}
```

In each item:
- `grade` is the best approved grade among all of the material's observations, or `null` if
  it has none.
- `structure_id` and `volume` belong to the representative structure.

## Exports

`/api/materials/export.csv` and `/api/materials/export.json` use the same filter builder and
sort order as search, without pagination. Under identical filters, they return exactly the
same rows in the same order as search; a live test checks this.

**CSV columns:** `dataset, material_id, formula, elements, crystal_system, space_group,
representative_structure, k1_J_m3, k1_temperature_K, best_grade, measurement_count,
usable_count, structure_count`. Every row's `dataset` is `SYNTHETIC DEMONSTRATION DATA`, and
missing values are empty cells.

**JSON body:** `{dataset, synthetic: true, filters, total, items}`. `items` has the same shape
as search items.

## `GET /api/materials/{id}`

The response contains every search-item field plus the fields below. This example is
trimmed to one structure, two sites and two observations.

```json
{
  "_id": "comp-35",
  "formula": "CeCo",
  "...": "all search-item fields",
  "dataset": "SYNTHETIC DEMONSTRATION DATA",
  "rare_earths": ["Ce"],
  "publication_count": 62,
  "structure_id": "SYN-000123",
  "structures": [{
    "_id": "SYN-000021",
    "status": null,
    "database_source": "SYNTHETIC",
    "database_code": "SYN-000021",
    "synthetic": true,
    "composition": {"canonical_formula": "CeCo", "structural_formula": "CeCo"},
    "phase": {"crystal_system": "Cubic", "space_group_number": 195,
              "space_group_hm": "P23", "prototype_structure": "SYNTHETIC Cubic"},
    "lattice": {"a": 6.231133, "b": 6.231133, "c": 6.231133,
                "alpha": 90.0, "beta": 90.0, "gamma": 90.0, "volume": 241.936316},
    "sites": [{"label": "Ce1", "element": "Ce",
               "coords": [0.964894684, 0.470411234, 0.098294885], "occupancy": 1.0}],
    "expanded_sites": [
      {"label": "Ce1", "element": "Ce", "coords": [0.964895, 0.470411, 0.098295], "occupancy": 1.0},
      {"label": "Ce1", "element": "Ce", "coords": [0.964895, 0.529589, 0.901705], "occupancy": 1.0}],
    "symmetry_operations": ["x,y,z", "x,-y,-z"],
    "source_warnings": []
  }],
  "measurements": [{
    "_id": "meas-97",
    "experimental": false,
    "synthetic": true,
    "structure_ref": {"structure_id": "SYN-000123", "available": true, "is_surrogate": false},
    "quality": {"assigned_grade": "A", "grade_reason": null, "not_usable_reason_code": null},
    "raw_properties": {
      "k1": {"units": "MJ/m^3", "value": 9.83927, "temperature": 197.0},
      "curie_temperature": {"units": "K", "value": 397}},
    "normalized_properties": {"k1_j_per_m3": 9839270.0, "k1_temperature_k": 197.0, "status": null},
    "publication": {"doi": "synthetic:publication:000097", "fictional": true}
  }, {
    "_id": "meas-2652",
    "quality": {"assigned_grade": "Not usable", "grade_reason": "Synthetic reason 02",
                "not_usable_reason_code": "#02"},
    "normalized_properties": {"k1_j_per_m3": null, "k1_temperature_k": null,
                              "status": "not_normalized"},
    "...": "same shape as above"
  }],
  "crystal_field_parameters": [{
    "_id": "cfp-21", "reported_formula": "CeCo", "u_value": 3.0, "point_group": "23",
    "structure_id": "SYN-000021", "link_status": "linked", "source_cif_id": 21,
    "A_terms": {"A20": -0.85316, "A22": -0.15388, "...": "..."},
    "B_terms": {"B20": 0.072142, "B22": 0.379344, "...": "..."}
  }]
}
```

### `structures`

- `structures` lists every structure of the composition (32–33 in the seed), ordered by
  `structure_id`.
- `structure_id` at the top level is the representative structure, which the viewer opens
  first.
- `sites` is the asymmetric unit, taken directly from `atom_site_data`.
- `expanded_sites` applies the structure's `symmetry_operations` to `sites`, wraps the
  coordinates into the unit cell, and removes duplicates. For all 3,311 seed structures, the
  number of expanded sites matches the sum of the site multiplicities.
- A structure with no sites or no lattice gets `status: "metadata_only"` and
  `source_warnings: ["missing_geometry"]`. The viewer then shows its no-geometry fallback.

### `measurements`

- Only approved observations are included, ordered by grade (A first) and then by ID.
- `raw_properties` drops the seed's bookkeeping keys (`dataset`, `synthetic`, `experimental`,
  `material_name`, `canonical_formula`) and renames `temperature_K` to `temperature`.
- `raw_properties.k1` is always present. When nothing was reported, it is
  `{"value": null, "units": null}`.
- `grade_reason` is the `Reason_Code` label. It is set only for `Not usable` observations.
- Every seed observation has `experimental: false`, so the UI shows its "Non-experimental
  source" tag on all of them.

### What is never returned

`cif_path`, filesystem paths, credentials, password hashes and DOI URLs.

## Integration points for #8–#12

Accounts, sessions, CSRF and role checks are documented in
[auth_contract.md](auth_contract.md). Researcher submissions are in
[submissions_contract.md](submissions_contract.md), and curator review in
[review_contract.md](review_contract.md). The public contact form and the curator inbox are in
[contact_contract.md](contact_contract.md).

- **Writes:** use `app.db.transaction()`. It commits on success and rolls back on error, so a
  data change and its `Audit_Snapshot` row commit together. Measurement triggers increment
  `Dataset_Version.revision` in the same transaction, which refreshes the statistics cache on
  every instance.
- **New routers:** register them in `app/main.py` before the `/api/{rest:path}` catch-all,
  e.g. `app.include_router(auth.router, prefix="/api/auth")`.
- **Errors:** raise `HTTPException(status, "message")`; the body is always
  `{"detail": "message"}`.

## Synthetic structure metadata

Material-detail structures include `synthetic_metadata`, keyed to that structure's
`cif_id`. It contains `synthetic: true`, `cell`, `symmetry`, `experiment`,
`refinement`, `citation`, and fictional `authors` with `name` and `affiliation`.
Optional absent values remain null. The public fields are explicitly selected
in `app/provenance.py`; source file paths and account information are excluded.
Material observation references also include an `authors` list from
`Publication_Authors`. All reference IDs and author records are fictional.

The Synthetic metadata tab follows the selected linked structure. Metadata and
authors are queried in batches for the composition rather than per structure or
observation. See `final/TABLE_USAGE.txt` for all 28 tables' application uses and
`final/VERIFICATION.txt` for the deployed test and synthetic-data audit results.
