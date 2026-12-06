# React frontend

The materials explorer uses the FastAPI/MySQL service in `../backend/`. No
external source repository, research data directory, or fallback catalog is needed.

## Run locally

Use Node.js 22 and npm. From the repository root:

```sh
npm --prefix frontend ci --ignore-scripts
npm --prefix frontend run dev
```

Open the URL printed by Vite. Start the backend on port 8000 using the
[complete run guide](../docs/final/RUN_PROJECT.txt). The Vite proxy forwards
`/api`, `/docs`, and `/openapi.json` to `http://127.0.0.1:8000`. Hosted requests
use the same origin. The frontend never needs database credentials.

```sh
npm --prefix frontend test
npm --prefix frontend run build
```

The build goes to `frontend/dist/`, which is ignored by Git. FastAPI serves
that directory with the API, and the root Dockerfile builds both into the
Cloud Run image.

## Components

| Source | Purpose |
| --- | --- |
| `src/App.jsx` | Search, filters, results, pagination, details, comparison, and exports |
| `src/lib/api.js` | API requests, query serialization, and value formatting |
| `src/components/PeriodicSearch.jsx` | Periodic-table element filters |
| `src/components/DatabaseOverview.jsx` | Catalog statistics and charts |
| `src/components/CrystalViewer.jsx` | Crystal models and geometry controls |
| `src/components/SyntheticMetadata.jsx` | Selected-phase metadata and fictional authors |
| `src/components/AccountPanel.jsx` | Registration, sign-in/out, and current session |
| `src/components/AccountWorkspace.jsx` | Owner CRUD, audit history, and curator review |
| `src/components/ContactPage.jsx` | Contact form and curator inbox |
| `src/components/ThemeControl.jsx`, `src/themes.css`, `src/styles.css` | Theme and layout |

All scientific screens and exports identify the data as synthetic. Fictional
reference IDs appear as plain text. The API contract is in
[docs/api_contract.md](../docs/api_contract.md); frontend reuse and dependency
attribution remain in [NOTICE.md](NOTICE.md).
