# React frontend handoff for #11

Reusable explorer source is now in this repository. No access to the original
`rare-earth` repository or `../../Work/rare-earth` directory is required.
This is a source handoff for Isaac to continue #11, not completed SQL integration.

## Run locally

Use Node.js 22 or newer and npm, then run from the repository root:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open the local URL printed by Vite. The shell and layout render without a
backend; search, statistics, and details require a compatible API. Without one,
the UI displays connection errors. No sample catalog is bundled or silently
substituted for API results.

The Vite proxy sends `/api`, `/docs`, and `/openapi.json` to
`http://127.0.0.1:8000`. Hosted requests use the same origin. No database
credentials or external source-data paths are needed in frontend configuration.

```sh
npm --prefix frontend test
npm --prefix frontend run build
```

Build output is `frontend/dist/`, which is ignored by Git. Coordinate with Roy
in #5 to serve this directory from FastAPI for the single-origin Cloud Run app.

## Where to start

| Source | Purpose |
| --- | --- |
| `src/App.jsx` | Search/filter state, results, pagination, details modal, comparison |
| `src/lib/api.js` | Same-origin API requests, query serialization, value formatting |
| `src/components/PeriodicSearch.jsx` | Element search controls |
| `src/components/DatabaseOverview.jsx` | Catalog counts and charts |
| `src/components/CrystalViewer.jsx` | Crystal viewer and unavailable-geometry fallback |
| `src/components/ThemeControl.jsx`, `src/themes.css`, `src/styles.css` | Shared theme/layout |
| `NOTICE.md` | Attribution for reused frontend code and palettes |

## Integration work remaining

The inherited response shapes are a starting point, not the final SQL contract.
Agree on DTOs and IDs with Roy through #5 before wiring #6/#7. In particular:

- Current calls are `GET /api/stats`, `GET /api/materials?...`,
  `GET /api/materials/:id`, and `GET /api/materials/export.csv?...`.
  Detail IDs are URL-encoded; confirm routing once #5 establishes their format.
- Search expects `items` and `total`; pagination is held in UI state. Records
  currently use `_id`; details expect `structures`, `measurements`, and nested
  lattice/phase/property fields. Update these bindings to the SQL contract.
- Align filter names, stable composition/structure/measurement IDs, counting
  units, approved visibility, missing values, and geometry with #6/#7. The
  inherited record-type and property fields also need review.
- The default source filter is `SYNTHETIC`. Keep the synthetic-data label on
  explorer/details/exports; grades and values are fictional demo inputs.
- References render as plain fictional IDs, without DOI links. Align the
  reference field with #5's `synthetic:publication:...` convention.
- Complete CSV/JSON exports with the same active filters and demo labeling.
  Only the inherited CSV link is present in this starter.
- Share the app shell and API client early for #12's account, submission, and
  curator screens; coordinate cookie/CSRF/error contracts with Jose.
- Complete browser verification on desktop/mobile after live integration.
  A passing source build alone does not establish #11's acceptance criteria.

The sole initial catalog is `../db/demo/synthetic_demo.sql`; setup instructions
are in `../db/demo/README.md`. No original CIFs, CSVs, snapshots, or licensed
data examples were copied. The viewer's tests use small mathematical inputs,
not source database records. Dependencies and build output stay local.
