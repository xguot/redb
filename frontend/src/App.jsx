import React, { useState, useEffect, useRef, lazy, Suspense } from "react";
import {
  Search,
  ArrowUpRight,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  SlidersHorizontal,
  Download,
  X,
  Layers3,
  Activity,
  FlaskConical,
  Database,
  Code2,
  Check,
  CircleHelp,
} from "lucide-react";
import { getJSON, paramsFor, formatNumber, k1Label } from "./lib/api";
import ThemeControl from "./components/ThemeControl";
import DatabaseOverview from "./components/DatabaseOverview";
import PeriodicSearch from "./components/PeriodicSearch";
import AccountPanel from "./components/AccountPanel";
import SyntheticMetadata from "./components/SyntheticMetadata";
const CrystalViewer = lazy(() => import("./components/CrystalViewer"));
const INITIAL = {
  q: "",
  elements: "",
  element_mode: "contains",
  crystal_system: "",
  grade: "",
  record_kind: "",
  source: "SYNTHETIC",
  usable: false,
  has_structure: false,
  sort: "relevance",
  page: 1,
  page_size: 12,
};
function startingFilters() {
  const params = new URLSearchParams(location.search);
  const f = { ...INITIAL };
  for (const key of Object.keys(f)) {
    if (params.has(key)) {
      const v = params.get(key);
      f[key] =
        typeof f[key] === "boolean"
          ? v === "true"
          : typeof f[key] === "number"
            ? Math.max(1, Number(v) || 1)
            : v;
    }
  }
  f.source = "SYNTHETIC";
  return f;
}
function Formula({ value }) {
  return (
    <span className="formula">
      {String(value || "")
        .split(/(\d+(?:\.\d+)?)/)
        .map((x, i) =>
          /^\d/.test(x) ? (
            <sub key={i}>{x}</sub>
          ) : (
            <React.Fragment key={i}>{x}</React.Fragment>
          ),
        )}
    </span>
  );
}
function Grade({ grade }) {
  if (!grade) return <span className="grade">No measurements</span>;
  return (
    <span className={`grade grade-${grade === "Not usable" ? "N" : grade}`}>
      {grade === "Not usable" ? "Not usable" : `Grade ${grade}`}
    </span>
  );
}
function ErrorBox({ message }) {
  return (
    <div className="error-box" role="alert">
      {message}
    </div>
  );
}
function App() {
  const [tab, setTab] = useState("explore"),
    [filters, setFilters] = useState(startingFilters),
    [input, setInput] = useState(filters.q),
    [stats, setStats] = useState(null),
    [catalogRevision, setCatalogRevision] = useState(0),
    [result, setResult] = useState(null),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [selected, setSelected] = useState(null),
    [detail, setDetail] = useState(null),
    [detailError, setDetailError] = useState(""),
    [mobile, setMobile] = useState(false),
    [compare, setCompare] = useState([]),
    [comparison, setComparison] = useState(false);
  const dialogRef = useRef(null),
    returnFocus = useRef(null),
    searchRef = useRef(null);
  useEffect(() => {
    const focusSearch = (e) => {
      if (
        e.key === "/" &&
        !["INPUT", "TEXTAREA", "SELECT"].includes(
          document.activeElement?.tagName,
        ) &&
        !selected &&
        !comparison
      ) {
        e.preventDefault();
        setTab("explore");
        searchRef.current?.focus();
      }
    };
    document.addEventListener("keydown", focusSearch);
    return () => document.removeEventListener("keydown", focusSearch);
  }, [selected, comparison]);
  useEffect(() => {
    const timer = setTimeout(
      () => setFilters((f) => ({ ...f, q: input, page: 1 })),
      260,
    );
    return () => clearTimeout(timer);
  }, [input]);
  useEffect(() => {
    const abort = new AbortController();
    getJSON("/stats", abort.signal)
      .then(setStats)
      .catch((e) => {
        if (!abort.signal.aborted) setError(e.message);
      });
    return () => abort.abort();
  }, [catalogRevision]);
  useEffect(() => {
    const abort = new AbortController();
    setLoading(true);
    setError("");
    const qs = paramsFor(filters);
    history.replaceState(null, "", `${location.pathname}?${qs}`);
    getJSON(`/materials?${qs}`, abort.signal)
      .then(setResult)
      .catch((e) => {
        if (e.name !== "AbortError") setError(e.message);
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [filters, catalogRevision]);
  useEffect(() => {
    if (!selected) {
      setDetail(null);
      return;
    }
    const abort = new AbortController();
    setDetail(null);
    setDetailError("");
    getJSON(`/materials/${encodeURIComponent(selected)}`, abort.signal)
      .then(setDetail)
      .catch((e) => {
        if (e.name !== "AbortError") setDetailError(e.message);
      });
    return () => abort.abort();
  }, [selected]);
  const isDialog = Boolean(selected || comparison);
  useEffect(() => {
    if (!isDialog) return;
    returnFocus.current = document.activeElement;
    dialogRef.current?.focus();
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const handler = (e) => {
      if (e.key === "Escape") {
        setSelected(null);
        setComparison(false);
      }
      if (e.key === "Tab") {
        const nodes = dialogRef.current?.querySelectorAll(
          'button,a[href],select,input,[tabindex="0"]',
        );
        if (!nodes?.length) return;
        const first = nodes[0],
          last = nodes[nodes.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", handler);
    return () => {
      document.body.style.overflow = previous;
      document.removeEventListener("keydown", handler);
      returnFocus.current?.focus();
    };
  }, [isDialog]);
  function update(key, value) {
    setFilters((f) => ({ ...f, [key]: value, page: 1 }));
  }
  function toggleElement(e) {
    const list = filters.elements.split(",").filter(Boolean);
    update(
      "elements",
      (list.includes(e) ? list.filter((x) => x !== e) : [...list, e]).join(","),
    );
  }
  function reset() {
    setInput("");
    setFilters({ ...INITIAL });
  }
  function toggleCompare(m) {
    setCompare((items) =>
      items.some((x) => x._id === m._id)
        ? items.filter((x) => x._id !== m._id)
        : items.length < 3
          ? [...items, m]
          : items,
    );
  }
  return (
    <>
      <header className="topbar">
        <a href="/" className="brand" aria-label="Rare Earth home">
          <span className="brand-symbol">
            RE<span>17 ELEMENTS</span>
          </span>
          <span>
            Rare Earth<span className="brand-caption">MATERIALS DATABASE</span>
          </span>
        </a>
        <nav aria-label="Main navigation">
          {[
            ["explore", "Explore materials"],
            ["about", "About the data"],
            ["contact", "Contact"],
          ].map(([id, label]) => (
            <button
              key={id}
              className={tab === id ? "nav-active" : ""}
              onClick={() => {
                setTab(id);
                setError("");
              }}
            >
              {label}
            </button>
          ))}
        </nav>
        <ThemeControl />
        <a className="api-link" href="/docs" target="_blank" rel="noreferrer">
          <Code2 size={15} /> API docs <ArrowUpRight size={14} />
        </a>
      </header>
      <main>
        <p className="synthetic-banner">
          <strong>Synthetic demonstration data</strong> — Values, structures,
          references, and grades are fictional demo inputs.
        </p>
        <AccountPanel
          showContact={tab === "contact"}
          onCatalogChange={() => setCatalogRevision((n) => n + 1)}
        />
        {tab === "explore" && (
          <DatabaseOverview
            stats={stats}
            onFilter={(key, value) => {
              setFilters({ ...INITIAL, [key]: value });
              setInput("");
              document
                .getElementById("materials-search")
                ?.scrollIntoView({ behavior: "smooth", block: "start" });
            }}
          />
        )}
        {tab === "explore" && (
          <section className="explorer" id="materials-search">
            <div className="section-title">
              <div>
                <div className="eyebrow muted">THE MATERIALS EXPLORER</div>
                <h2>Explore materials.</h2>
              </div>
              <p>Combine composition, structure, and evidence filters.</p>
            </div>
            <PeriodicSearch
              selected={filters.elements}
              mode={filters.element_mode}
              counts={stats?.all_elements}
              onToggle={toggleElement}
              onMode={(value) => update("element_mode", value)}
              onClear={() => update("elements", "")}
            />
            <div className="search-row">
              <div className="search-box">
                <Search size={19} />
                <input
                  ref={searchRef}
                  aria-keyshortcuts="/"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Search formula or material ID, e.g. Nd2Fe14B…"
                  aria-label="Search materials"
                />
                {input && (
                  <button
                    onClick={() => setInput("")}
                    aria-label="Clear search"
                  >
                    <X size={16} />
                  </button>
                )}
                <kbd>/</kbd>
              </div>
              <button
                className="filter-mobile"
                onClick={() => setMobile(!mobile)}
              >
                <SlidersHorizontal size={16} /> Filters
              </button>
              <a
                className="button secondary export-button"
                href={`/api/materials/export.csv?${paramsFor(filters)}`}
              >
                <Download size={15} /> Export CSV
              </a>
              <a
                className="button secondary export-button"
                href={`/api/materials/export.json?${paramsFor(filters)}`}
                download="redb-synthetic-materials.json"
              >
                <Download size={15} /> Export JSON
              </a>
            </div>
            <div className="results-layout">
              <aside className={`filters ${mobile ? "filters-open" : ""}`}>
                <div className="filter-title">
                  <span>
                    <SlidersHorizontal size={14} /> Refine results
                  </span>
                  <button onClick={reset}>Reset</button>
                </div>
                <label className="filter-label">
                  Crystal system
                  <select
                    value={filters.crystal_system}
                    onChange={(e) => update("crystal_system", e.target.value)}
                  >
                    <option value="">All crystal systems</option>
                    {[
                      "Cubic",
                      "Hexagonal",
                      "Tetragonal",
                      "Trigonal",
                      "Orthorhombic",
                      "Monoclinic",
                      "Triclinic",
                    ].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                <label className="filter-label">
                  Record type
                  <select
                    value={filters.record_kind}
                    onChange={(e) => update("record_kind", e.target.value)}
                  >
                    <option value="">All records</option>
                    <option value="measured">With measurements</option>
                    <option value="structure_only">Structures only</option>
                    <option value="parameters_only">Parameters only</option>
                  </select>
                </label>
                <label className="filter-label">
                  Structure source
                  <select
                    value={filters.source}
                    onChange={(e) => update("source", e.target.value)}
                  >
                    <option value="SYNTHETIC">
                      Synthetic demonstration data
                    </option>
                  </select>
                </label>
                <label className="filter-label">
                  Measurement grade
                  <select
                    value={filters.grade}
                    onChange={(e) => update("grade", e.target.value)}
                  >
                    <option value="">Any grade</option>
                    {["A", "B", "C", "Not usable"].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                <div className="filter-divider" />
                <span className="filter-label">Data availability</span>
                <label className="checkbox">
                  <input
                    type="checkbox"
                    checked={filters.usable}
                    onChange={(e) => update("usable", e.target.checked)}
                  />{" "}
                  Usable observations <small>A–C</small>
                </label>
                <label className="checkbox">
                  <input
                    type="checkbox"
                    checked={filters.has_structure}
                    onChange={(e) => update("has_structure", e.target.checked)}
                  />{" "}
                  Crystal structure
                </label>
                <div className="filter-note">
                  <CircleHelp size={16} />
                  <p>
                    Grades describe observations. A composition can have
                    multiple grades and crystal phases.
                    <button onClick={() => setTab("about")}>
                      Understand the data <ArrowUpRight size={12} />
                    </button>
                  </p>
                </div>
                <div className="collection-card">
                  <Database size={20} />
                  <strong>Built on evidence.</strong>
                  <p>
                    Synthetic observations, fictional references, and demo
                    crystal structures.
                  </p>
                  <button onClick={() => setTab("about")}>
                    Meet the collection <ArrowRight size={14} />
                  </button>
                </div>
              </aside>
              <div className="results">
                <div className="results-toolbar">
                  <span>
                    <strong>
                      {result ? formatNumber(result.total, 0) : "—"}
                    </strong>{" "}
                    materials{" "}
                    <span className="results-context">
                      {filters.elements
                        ? `${filters.element_mode === "exact" ? "only" : "containing"} ${filters.elements.split(",").join(" + ")}`
                        : "in the rare-earth collection"}
                    </span>
                  </span>
                  <label>
                    Sort by{" "}
                    <select
                      aria-label="Sort materials"
                      value={filters.sort}
                      onChange={(e) => update("sort", e.target.value)}
                    >
                      <option value="relevance">Evidence coverage</option>
                      <option value="formula">Formula A–Z</option>
                      <option value="measurements">Most observations</option>
                      <option value="k1_desc">Highest reported K₁</option>
                    </select>
                  </label>
                </div>
                {error ? (
                  <ErrorBox message={error} />
                ) : (
                  <div
                    className={`table-wrap ${loading ? "loading" : ""}`}
                    aria-busy={loading}
                  >
                    <table className="materials-table">
                      <thead>
                        <tr>
                          <th aria-label="Compare" />
                          <th>MATERIAL</th>
                          <th>CRYSTAL SYSTEM</th>
                          <th>
                            REPORTED K₁{" "}
                            <span title="Representative observation, not a predicted value">
                              ⓘ
                            </span>
                          </th>
                          <th>EVIDENCE</th>
                          <th />
                        </tr>
                      </thead>
                      <tbody>
                        {result?.items.map((m) => (
                          <tr key={m._id}>
                            <td>
                              <input
                                type="checkbox"
                                aria-label={`Compare ${m.formula}`}
                                checked={compare.some((x) => x._id === m._id)}
                                disabled={
                                  compare.length >= 3 &&
                                  !compare.some((x) => x._id === m._id)
                                }
                                onChange={() => toggleCompare(m)}
                              />
                            </td>
                            <td>
                              <button
                                className="material-link"
                                onClick={() => setSelected(m._id)}
                              >
                                <Formula value={m.formula} />
                                <small>{m._id}</small>
                              </button>
                            </td>
                            <td>
                              <span className="system-label">
                                {m.crystal_system || "Unlinked"}
                              </span>
                              <small>
                                {m.space_group || "No rare-earth structure"}
                              </small>
                            </td>
                            <td>
                              <span className="k-value">{k1Label(m.k1)}</span>
                              <small>
                                {m.temperature != null
                                  ? `at ${formatNumber(m.temperature)} K`
                                  : "Temperature unreported"}
                                {m.normalization_status?.includes(
                                  "unit_warning",
                                )
                                  ? " · unit warning"
                                  : ""}
                              </small>
                            </td>
                            <td>
                              <Grade grade={m.grade} />
                              <small>
                                {m.measurement_count} observation
                                {m.measurement_count === 1 ? "" : "s"}
                              </small>
                            </td>
                            <td>
                              <button
                                className="open-material"
                                aria-label={`Open ${m.formula}`}
                                onClick={() => setSelected(m._id)}
                              >
                                <ArrowUpRight size={18} />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {!loading && result?.total === 0 && (
                      <div className="empty-state">
                        <Search size={28} />
                        <h3>No materials match these filters.</h3>
                        <p>Try another composition or clear an element.</p>
                        <button className="button primary" onClick={reset}>
                          Reset filters
                        </button>
                      </div>
                    )}
                    {!result && loading && (
                      <div className="empty-state">
                        Loading the REDB collection…
                      </div>
                    )}
                  </div>
                )}
                {result && (
                  <div className="pagination">
                    <span>
                      {result.total
                        ? `${(filters.page - 1) * filters.page_size + 1}–${Math.min(filters.page * filters.page_size, result.total)}`
                        : "0"}{" "}
                      of {formatNumber(result.total, 0)} materials
                    </span>
                    <div>
                      <button
                        aria-label="Previous page"
                        disabled={filters.page <= 1 || loading}
                        onClick={() =>
                          setFilters((f) => ({ ...f, page: f.page - 1 }))
                        }
                      >
                        <ChevronLeft size={16} />
                      </button>
                      <span>
                        Page {filters.page} of{" "}
                        {Math.max(
                          1,
                          Math.ceil(result.total / filters.page_size),
                        )}
                      </span>
                      <button
                        aria-label="Next page"
                        disabled={
                          filters.page * filters.page_size >= result.total ||
                          loading
                        }
                        onClick={() =>
                          setFilters((f) => ({ ...f, page: f.page + 1 }))
                        }
                      >
                        <ChevronRight size={16} />
                      </button>
                    </div>
                  </div>
                )}
                <p className="table-footnote">
                  K₁ is taken from a representative source observation. Check
                  its grade, temperature, and normalization flags before
                  comparing values.
                </p>
              </div>
            </div>
          </section>
        )}
        {tab === "about" && (
          <section className="info-section">
            <div className="eyebrow muted">SYNTHETIC DEMONSTRATION DATA</div>
            <h2>Explore a synthetic materials catalog.</h2>
            <p className="lead">
              All structures, observations, references, and grades are fictional
              demonstration inputs. They are not experimental findings or
              scientific validation. Fictional reference IDs are not real DOIs.
            </p>
            <p>
              Compositions, structures, and observations are distinct counting
              units. Missing values remain unavailable. Geometry is supplied by
              the synthetic SQL API; no original source files are needed.
            </p>
          </section>
        )}
      </main>
      <footer>
        <span className="footer-brand">
          RE <span>Rare Earth</span>
        </span>
        <p>Synthetic demonstration data for the Rare Earth database.</p>
        <span>Explore. Compare. Learn.</span>
      </footer>
      {compare.length > 0 && (
        <div className="compare-bar">
          <span>
            <Check size={16} /> {compare.length} selected
          </span>
          {compare.map((m) => (
            <button key={m._id} onClick={() => toggleCompare(m)}>
              <Formula value={m.formula} />
              <X size={12} />
            </button>
          ))}
          <button
            className="button primary"
            disabled={compare.length < 2}
            onClick={() => setComparison(true)}
          >
            Compare materials <ArrowRight size={14} />
          </button>
          <button
            className="icon-button"
            onClick={() => setCompare([])}
            aria-label="Clear comparison"
          >
            <X size={16} />
          </button>
        </div>
      )}
      {isDialog && (
        <div
          className="modal-backdrop"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) {
              setSelected(null);
              setComparison(false);
            }
          }}
        >
          <section
            className={`detail-modal ${comparison ? "comparison-modal" : ""}`}
            role="dialog"
            aria-modal="true"
            aria-label={comparison ? "Compare materials" : "Material details"}
            tabIndex={-1}
            ref={dialogRef}
          >
            <button
              className="modal-close"
              onClick={() => {
                setSelected(null);
                setComparison(false);
              }}
              aria-label="Close details"
            >
              <X size={21} />
            </button>
            {comparison ? (
              <Comparison materials={compare} />
            ) : detail ? (
              <MaterialDetail key={detail._id} material={detail} />
            ) : detailError ? (
              <ErrorBox message={detailError} />
            ) : (
              <div className="empty-state">Loading material evidence…</div>
            )}
          </section>
        </div>
      )}
    </>
  );
}
function MaterialDetail({ material: m }) {
  const [structureId, setStructureId] = useState(m.structure_id),
    [section, setSection] = useState("observations");
  const structure = m.structures.find((s) => s?._id === structureId);
  const linked = m.measurements.filter(
    (x) => x.structure_ref.structure_id === structureId,
  );
  return (
    <>
      <div className="detail-heading">
        <div className="eyebrow muted">
          SYNTHETIC DEMONSTRATION DATA · {m._id}
        </div>
        <h2>
          <Formula value={m.formula} />
        </h2>
        <div className="detail-chips">
          {m.rare_earths.map((e) => (
            <span key={e} className="pill">
              {e}
            </span>
          ))}
          <Grade grade={m.grade} />
          <span>
            {m.measurement_count} observations · {m.publication_count}{" "}
            publications · {m.structure_count || m.structures.length} structures
          </span>
        </div>
      </div>
      <div className="detail-grid">
        <div>
          <Suspense
            fallback={<div className="viewer-empty">Loading 3D viewer…</div>}
          >
            <CrystalViewer key={structureId} structure={structure} />
          </Suspense>
          {m.structures.length > 1 && (
            <label className="structure-select">
              Linked structure
              <select
                value={structureId || ""}
                onChange={(e) => setStructureId(e.target.value)}
              >
                {m.structures.map((s) => (
                  <option key={s._id} value={s._id}>
                    {s._id} ·{" "}
                    {s.status === "metadata_only" ? "METADATA ONLY · " : ""}{" "}
                    {s.composition.structural_formula ||
                      s.composition.canonical_formula}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <div className="structure-info">
          <h3>Crystal structure</h3>
          <p className="detail-note">
            Synthetic geometry and grades demonstrate the interface. They do not
            represent experimentally validated structures or properties.
          </p>
          {structure ? (
            <>
              <dl>
                {[
                  [
                    "Source",
                    `${structure.database_source} ${structure.database_code}`,
                  ],
                  ["Dataset", "Synthetic demonstration data"],
                  ["Record status", structure.status || "Source structure"],
                  [
                    "Structure formula",
                    structure.composition.structural_formula ||
                      structure.composition.canonical_formula,
                  ],
                  ["Crystal system", structure.phase.crystal_system],
                  ["Space group", structure.phase.space_group_hm],
                  [
                    "Prototype",
                    structure.phase.prototype_structure || "Unreported",
                  ],
                  [
                    "Unit-cell volume",
                    `${formatNumber(structure.lattice.volume)} Å³`,
                  ],
                  [
                    "Lattice a / b / c",
                    `${formatNumber(structure.lattice.a, 3)} / ${formatNumber(structure.lattice.b, 3)} / ${formatNumber(structure.lattice.c, 3)} Å`,
                  ],
                  [
                    "Angles α / β / γ",
                    `${formatNumber(structure.lattice.alpha)} / ${formatNumber(structure.lattice.beta)} / ${formatNumber(structure.lattice.gamma)}°`,
                  ],
                ].map(([key, val]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>{val}</dd>
                  </div>
                ))}
              </dl>
              <small>
                {linked.length} observations linked to this structure
              </small>
              {structure.source_warnings?.length > 0 && (
                <p className="source-warning">
                  Source flags:{" "}
                  {structure.source_warnings
                    .map((x) => x.replaceAll("_", " "))
                    .join(" · ")}
                </p>
              )}
            </>
          ) : (
            <p>
              No rare-earth crystal structure is linked to these observations.
            </p>
          )}
        </div>
      </div>
      <div className="detail-tabs">
        <button
          className={section === "observations" ? "active" : ""}
          onClick={() => setSection("observations")}
        >
          Synthetic observations <span>{m.measurement_count}</span>
        </button>
        {m.crystal_field_parameters?.length > 0 && (
          <button
            className={section === "crystal_fields" ? "active" : ""}
            onClick={() => setSection("crystal_fields")}
          >
            Crystal-field parameters{" "}
            <span>{m.crystal_field_parameters.length}</span>
          </button>
        )}
        <button
          className={section === "sites" ? "active" : ""}
          onClick={() => setSection("sites")}
        >
          Atomic sites
        </button>
        <button
          className={section === "metadata" ? "active" : ""}
          onClick={() => setSection("metadata")}
        >
          Synthetic metadata
        </button>
      </div>
      {section === "metadata" ? (
        <SyntheticMetadata structure={structure} />
      ) : section === "crystal_fields" ? (
        <CrystalFieldRecords records={m.crystal_field_parameters || []} />
      ) : section === "observations" ? (
        <div className="observation-list">
          {!m.measurements.length && (
            <p className="detail-note">
              This composition has no curated magnetic observations. Its source
              structures and parameters remain available.
            </p>
          )}
          {m.measurements.map((x) => (
            <article className="observation" key={x._id}>
              <div className="observation-top">
                <Grade grade={x.quality.assigned_grade} />
                <span>{x._id}</span>
                {x.experimental === false && (
                  <span className="warning-tag">Non-experimental source</span>
                )}
                {x.structure_ref.is_surrogate && (
                  <span className="warning-tag">Surrogate structure</span>
                )}
                <strong>{k1Label(x.normalized_properties.k1_j_per_m3)}</strong>
              </div>
              <div className="observation-values">
                <span>
                  Reported K₁:{" "}
                  <strong>
                    {x.raw_properties.k1.value || "Unreported"}{" "}
                    {x.raw_properties.k1.units || ""}
                  </strong>
                </span>
                <span>
                  Temperature:{" "}
                  <strong>
                    {x.normalized_properties.k1_temperature_k != null
                      ? `${formatNumber(x.normalized_properties.k1_temperature_k)} K`
                      : "Unreported"}
                  </strong>
                </span>
                <span>
                  Structure:{" "}
                  <strong>
                    {x.structure_ref.structure_id || "Unlinked"}
                    {!x.structure_ref.available ? " · unavailable" : ""}
                  </strong>
                </span>
              </div>
              <p className="curation-reason">
                {x.quality.grade_reason?.replaceAll("_", " ") ||
                  "No curation reason supplied."}
                {x.quality.not_usable_reason_code
                  ? ` · ${x.quality.not_usable_reason_code}`
                  : ""}
              </p>
              {x.normalized_properties.status && (
                <small className="normalization-flags">
                  Normalization:{" "}
                  {x.normalized_properties.status.split(";").join(" · ")}
                </small>
              )}
              <details className="reported-properties">
                <summary>All reported properties</summary>
                <dl>
                  {Object.entries(x.raw_properties)
                    .filter(
                      ([, v]) =>
                        v != null && (typeof v !== "object" || v.value != null),
                    )
                    .map(([key, v]) => (
                      <div key={key}>
                        <dt>{key.replaceAll("_", " ")}</dt>
                        <dd>
                          {typeof v === "object"
                            ? [v.value, v.units, v.temperature]
                                .filter(Boolean)
                                .join(" · ")
                            : v}
                        </dd>
                      </div>
                    ))}
                </dl>
              </details>
              {x.publication?.doi && (
                <div>
                  <span>Fictional reference ID: {x.publication.doi}</span>
                  {x.publication.authors?.length > 0 && (
                    <p>Fictional authors: {x.publication.authors.join(", ")}</p>
                  )}
                </div>
              )}
            </article>
          ))}
        </div>
      ) : structure ? (
        <div className="sites-table">
          <p>
            Asymmetric unit sites from the synthetic SQL API. The API supplies
            symmetry-expanded sites to the viewer.
          </p>
          <table>
            <thead>
              <tr>
                <th>Label</th>
                <th>Element</th>
                <th>x</th>
                <th>y</th>
                <th>z</th>
                <th>Occupancy</th>
              </tr>
            </thead>
            <tbody>
              {structure.sites.map((s, i) => (
                <tr key={i}>
                  <td>{s.label}</td>
                  <td>{s.element}</td>
                  {s.coords.map((x, j) => (
                    <td key={j}>{formatNumber(x, 5)}</td>
                  ))}
                  <td>{s.occupancy}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No structure sites available.</p>
      )}
    </>
  );
}
function CrystalFieldRecords({ records }) {
  return (
    <div className="crystal-field-records">
      <p className="detail-note">
        A/B coefficients are preserved as reported. The SQL source does not
        declare units; U values are retained without assigning units. A
        composition match does not establish a phase match.
      </p>
      {records.map((record) => (
        <article className="observation" key={record._id}>
          <div className="observation-top">
            <strong>{record.reported_formula}</strong>
            <span>U = {record.u_value ?? "Unreported"}</span>
            <span>{record.point_group || "Point group unreported"}</span>
          </div>
          <p className={record.structure_id ? "detail-note" : "source-warning"}>
            {record.structure_id
              ? `Verified source composition reference: ${record.structure_id}`
              : `Unresolved structure link: ${record.link_status.replaceAll("_", " ")}. Original cif_id: ${record.source_cif_id}.`}
          </p>
          <table>
            <thead>
              <tr>
                <th>Term</th>
                <th>A coefficient</th>
                <th>B coefficient</th>
              </tr>
            </thead>
            <tbody>
              {[
                ...new Set([
                  ...Object.keys(record.A_terms),
                  ...Object.keys(record.B_terms),
                ]),
              ].map((term) => (
                <tr key={term}>
                  <td>{term}</td>
                  <td>{record.A_terms[term] ?? "—"}</td>
                  <td>{record.B_terms[term] ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </article>
      ))}
    </div>
  );
}
function Comparison({ materials }) {
  return (
    <>
      <div className="eyebrow muted">SIDE BY SIDE</div>
      <h2>Compare materials.</h2>
      <p className="detail-note">
        Synthetic demonstration data. Values and grades are fictional;
        measurement conditions can differ.
      </p>
      <div className="comparison-scroll">
        <table className="comparison-table">
          <thead>
            <tr>
              <th>Property</th>
              {materials.map((m) => (
                <th key={m._id}>
                  <Formula value={m.formula} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[
              ["Crystal system", (m) => m.crystal_system || "Unlinked"],
              ["Space group", (m) => m.space_group || "—"],
              ["Best source grade", (m) => <Grade grade={m.grade} />],
              ["Representative K₁", (m) => k1Label(m.k1)],
              [
                "Temperature",
                (m) =>
                  m.temperature != null
                    ? `${formatNumber(m.temperature)} K`
                    : "Unreported",
              ],
              [
                "Normalization flags",
                (m) => m.normalization_status?.split(";").join(" · ") || "—",
              ],
              ["Observations", (m) => m.measurement_count],
              ["Usable observations", (m) => m.usable_count],
              [
                "Unit-cell volume",
                (m) => (m.volume ? `${formatNumber(m.volume)} Å³` : "—"),
              ],
            ].map(([key, fn]) => (
              <tr key={key}>
                <th>{key}</th>
                {materials.map((m) => (
                  <td key={m._id}>{fn(m)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
export default App;
