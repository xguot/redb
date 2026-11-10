import React from "react";
import {
  ArrowUpRight,
  Database,
  Layers3,
  Atom,
  Activity,
  BookOpen,
} from "lucide-react";
import { formatNumber } from "../lib/api";
const RARE = "Sc Y La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu".split(" ");
export default function DatabaseOverview({ stats, onFilter }) {
  const maximum = Math.max(1, ...Object.values(stats?.elements || {}));
  const systems = Object.entries(stats?.crystal_systems || {}).sort(
    (a, b) => b[1] - a[1],
  );
  const systemMax = Math.max(1, ...systems.map(([, n]) => n));
  const grades = ["A", "B", "C", "Not usable"].map((g) => [
    g,
    stats?.grades?.[g] || 0,
  ]);
  const gradeMax = Math.max(1, ...grades.map(([, n]) => n));
  return (
    <section className="database-overview" aria-label="Database overview">
      <div className="page-intro">
        <div>
          <div className="eyebrow">THE RARE-EARTH MATERIALS DATABASE</div>
          <h1>Structure. Properties. Evidence.</h1>
          <p>
            Explore rare-earth compositions, inspect crystal structures, and
            inspect synthetic demonstration observations.
          </p>
        </div>
        <span className="backend-pill">
          <Database size={14} />
          {stats ? "Synthetic catalog" : "Connecting…"}
        </span>
      </div>
      <div className="metric-grid">
        {[
          [Layers3, stats?.materials, "Compositions"],
          [Atom, stats?.structures, "Crystal structures"],
          [Activity, stats?.measurements, "Observations"],
          [BookOpen, stats?.publications, "Fictional references"],
        ].map(([Icon, n, label]) => (
          <div className="metric" key={label}>
            <span>
              <Icon size={17} />
              {label}
            </span>
            <strong>{n == null ? "—" : formatNumber(n, 0)}</strong>
          </div>
        ))}
      </div>
      <div className="chart-grid" aria-busy={!stats}>
        <article className="chart-card coverage-chart">
          <div className="chart-title">
            <h3>Rare-earth coverage</h3>
            <span>Compositions</span>
          </div>
          <div className="column-chart">
            {RARE.map((e) => (
              <button
                key={e}
                title={`${e}: ${(stats?.elements?.[e] || 0).toLocaleString()} compositions. Filter by ${e}.`}
                aria-label={`Filter ${e}, ${stats?.elements?.[e] || 0} compositions`}
                onClick={() => onFilter("elements", e)}
              >
                <span className="column-track">
                  <i
                    style={{
                      height: `${((stats?.elements?.[e] || 0) / maximum) * 100}%`,
                    }}
                  />
                </span>
                <strong>{e}</strong>
              </button>
            ))}
          </div>
          <p>
            Click an element to explore. Compositions can contain multiple rare
            earths.
          </p>
        </article>
        <article className="chart-card">
          <div className="chart-title">
            <h3>Crystal systems</h3>
            <span>Compositions</span>
          </div>
          <div className="bar-chart">
            {systems.length ? (
              systems.map(([name, n]) => (
                <button
                  key={name}
                  disabled={name === "Unknown"}
                  onClick={() => onFilter("crystal_system", name)}
                  title={`Filter ${name}`}
                >
                  <span>{name}</span>
                  <i>
                    <b style={{ width: `${(n / systemMax) * 100}%` }} />
                  </i>
                  <strong>{formatNumber(n, 0)}</strong>
                </button>
              ))
            ) : (
              <p className="chart-loading">Loading catalog statistics…</p>
            )}
          </div>
          <p>
            Representative phase per composition; unknown phases are retained.
          </p>
        </article>
        <article className="chart-card">
          <div className="chart-title">
            <h3>Evidence quality</h3>
            <span>Observations</span>
          </div>
          <div className="bar-chart grade-chart">
            {grades.map(([name, n], i) => (
              <button
                key={name}
                onClick={() => onFilter("grade", name)}
                title={`Filter compositions with ${name} observations`}
              >
                <span>{name === "Not usable" ? name : `Grade ${name}`}</span>
                <i>
                  <b
                    className={`chart-grade-${i}`}
                    style={{ width: `${(n / gradeMax) * 100}%` }}
                  />
                </i>
                <strong>{formatNumber(n, 0)}</strong>
              </button>
            ))}
          </div>
          <p>Fictional demo grades. Excluded observations remain traceable.</p>
          <a href="/api/stats" target="_blank" rel="noreferrer">
            View statistics API <ArrowUpRight size={12} />
          </a>
        </article>
      </div>
      <div className="overview-foot">
        <span>
          REDB collection ·{" "}
          {stats?.provenance?.generated_at
            ? `Imported ${new Date(stats.provenance.generated_at).toLocaleDateString()}`
            : "Awaiting catalog"}
        </span>
        <span>
          Counts reflect the full catalog, independent of search filters.
        </span>
      </div>
    </section>
  );
}
