import React from "react";
import { X, ChevronDown } from "lucide-react";
import { elements } from "../lib/elements";
import { isRareEarth } from "../lib/crystal";
export default function PeriodicSearch({
  selected,
  mode,
  counts,
  onToggle,
  onMode,
  onClear,
}) {
  const chosen = selected.split(",").filter(Boolean);
  return (
    <div className="periodic-panel">
      <div className="periodic-heading">
        <div>
          <h3>Search by composition</h3>
          <p>Combine elements with a formula or material ID below.</p>
        </div>
        <label>
          Match{" "}
          <select
            aria-label="Element matching mode"
            value={mode}
            onChange={(e) => onMode(e.target.value)}
          >
            <option value="contains">Contains all selected</option>
            <option value="exact">Only selected elements</option>
          </select>
        </label>
      </div>
      <details className="periodic-disclosure" open>
        <summary>
          Periodic table <span>17 rare-earth elements highlighted</span>
          <ChevronDown size={15} />
        </summary>
        <div className="periodic-scroll">
          <div
            className="periodic-table"
            aria-label="Periodic table element filters"
          >
            <div className="periodic-key">
              <span>
                <i className="key-rare" />
                Rare earth
              </span>
              <span>
                <i />
                Other element
              </span>
              <small>Numbers show compositions in the full catalog.</small>
            </div>
            <span className="series-gap" style={{ gridRow: 6, gridColumn: 3 }}>
              57–71
            </span>
            <span className="series-gap" style={{ gridRow: 7, gridColumn: 3 }}>
              89–103
            </span>
            <span
              className="series-label"
              style={{ gridRow: 9, gridColumn: "1 / 3" }}
            >
              Lanthanides
            </span>
            <span
              className="series-label"
              style={{ gridRow: 10, gridColumn: "1 / 3" }}
            >
              Actinides
            </span>
            {elements.map((e) => {
              const active = chosen.includes(e.symbol),
                count = counts?.[e.symbol] || 0;
              return (
                <button
                  key={e.symbol}
                  style={{ gridRow: e.row, gridColumn: e.col }}
                  className={`periodic-element ${isRareEarth(e.symbol) ? "rare-element" : ""} ${active ? "selected" : ""} ${counts && !count ? "no-data" : ""}`}
                  aria-pressed={active}
                  aria-label={`${e.name} (${e.symbol}), ${count.toLocaleString()} compositions`}
                  title={`${e.number} · ${e.name} · ${count.toLocaleString()} compositions`}
                  onClick={() => onToggle(e.symbol)}
                >
                  <small>{e.number}</small>
                  <strong>{e.symbol}</strong>
                  <span>{count ? count.toLocaleString() : "—"}</span>
                </button>
              );
            })}
          </div>
        </div>
      </details>
      <div className="selection-row">
        <span className="selection-label">Selected</span>
        {chosen.length ? (
          chosen.map((e) => (
            <button
              className="element-chip"
              key={e}
              onClick={() => onToggle(e)}
              aria-label={`Remove ${e}`}
            >
              {e}
              <X size={12} />
            </button>
          ))
        ) : (
          <span className="selection-hint">Any rare-earth composition</span>
        )}
        {chosen.length > 0 && (
          <button className="clear-elements" onClick={onClear}>
            Clear selection
          </button>
        )}
        <small>
          {mode === "exact"
            ? "All and only these elements; any stoichiometry."
            : "Additional elements are allowed."}
        </small>
      </div>
    </div>
  );
}
