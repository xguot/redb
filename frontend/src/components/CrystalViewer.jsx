import React, {
  useMemo,
  useState,
  useEffect,
  Suspense,
  Component,
} from "react";
import { Canvas } from "@react-three/fiber";
import {
  OrbitControls,
  Bounds,
  Line,
  Html,
  GizmoHelper,
  GizmoViewport,
} from "@react-three/drei";
import { RotateCcw, Box, Settings2, Crosshair } from "lucide-react";
import { AtomGroup, BondLines, HighlightedBonds } from "./CpanelScene";
import { elementColors, elementSizes, isRareEarth } from "../lib/crystal";
import { prepareAtoms, calculateBonds } from "../lib/crystal-model";
class ViewerBoundary extends Component {
  state = { error: false };
  static getDerivedStateFromError() {
    return { error: true };
  }
  render() {
    return this.state.error ? (
      <div className="viewer-empty">
        3D rendering is unavailable in this browser. Lattice parameters and
        atomic coordinates remain available below.
      </div>
    ) : (
      this.props.children
    );
  }
}
function Scene({
  data,
  bonds,
  cell,
  labels,
  colors,
  selected,
  onSelect,
  appearance,
}) {
  const sizes = useMemo(
    () =>
      data.atoms.map((a) =>
        isRareEarth(a.element)
          ? elementSizes.rareEarth
          : elementSizes[a.element] || elementSizes.default,
      ),
    [data],
  );
  const palette = useMemo(
    () =>
      data.atoms.map(
        (a) =>
          colors[a.element] ||
          elementColors[a.element] ||
          elementColors.default,
      ),
    [data, colors],
  );
  const positions = useMemo(
    () => data.atoms.map((a) => [a.x, a.y, a.z]),
    [data],
  );
  return (
    <>
      <ambientLight intensity={1.7} />
      <directionalLight position={[8, 12, 10]} intensity={2} />
      <directionalLight position={[-8, -3, 5]} intensity={0.7} />
      <Bounds fit clip observe margin={1.35}>
        <group>
          {cell &&
            data.edges.map((edge, i) => (
              <Line
                key={i}
                points={edge}
                color={appearance.ink}
                transparent
                opacity={0.85}
                lineWidth={1}
              />
            ))}
          <BondLines
            bonds={bonds}
            atomPositions={positions}
            color={appearance.ink}
          />
          <HighlightedBonds
            bonds={bonds}
            atomPositions={positions}
            centerAtomIndex={selected}
            highlightColor={appearance.highlight}
          />
          <AtomGroup
            atoms={data.atoms}
            colors={palette}
            sizes={sizes}
            centerAtomIndex={selected}
            highlightColor={appearance.highlight}
            onAtomClick={onSelect}
          />
          {labels &&
            data.atoms.length <= 90 &&
            data.atoms.map((a, i) => (
              <Html
                key={i}
                position={[a.x, a.y, a.z]}
                center
                distanceFactor={18}
                style={{ pointerEvents: "none" }}
              >
                <span className="atom-label">{a.element}</span>
              </Html>
            ))}
        </group>
      </Bounds>
      <OrbitControls
        makeDefault
        enableDamping
        minDistance={2}
        maxDistance={180}
      />
      <GizmoHelper alignment="bottom-right" margin={[48, 48]}>
        <GizmoViewport
          axisColors={appearance.axes}
          labelColor={appearance.label}
          hideNegativeAxes
        />
      </GizmoHelper>
    </>
  );
}
export default function CrystalViewer({ structure }) {
  const [showBonds, setShowBonds] = useState(true),
    [cell, setCell] = useState(true),
    [labels, setLabels] = useState(false),
    [settings, setSettings] = useState(false),
    [colors, setColors] = useState({}),
    [cutoffs, setCutoffs] = useState({}),
    [selected, setSelected] = useState(null),
    [centerSite, setCenterSite] = useState(null),
    [reset, setReset] = useState(0),
    [appearance, setAppearance] = useState({
      ink: "#595959",
      highlight: "#0031a9",
      axes: ["#a60000", "#006800", "#0031a9"],
      label: "#ffffff",
    });
  const ready = !!structure?.sites?.length;
  const data = useMemo(
    () => (ready ? prepareAtoms(structure, centerSite) : null),
    [structure, centerSite, ready],
  );
  const bonds = useMemo(
    () => (data && showBonds ? calculateBonds(data.atoms, cutoffs) : []),
    [data, showBonds, cutoffs],
  );
  useEffect(() => {
    const refresh = () => {
      const css = getComputedStyle(document.documentElement);
      const value = (name) => css.getPropertyValue(name).trim();
      setAppearance({
        ink: value("--muted"),
        highlight: value("--accent"),
        axes: [value("--danger"), value("--success"), value("--accent")],
        label: value("--on-accent"),
      });
    };
    refresh();
    const media = matchMedia("(prefers-color-scheme: dark)");
    window.addEventListener("themechange", refresh);
    media.addEventListener("change", refresh);
    return () => {
      window.removeEventListener("themechange", refresh);
      media.removeEventListener("change", refresh);
    };
  }, []);
  if (!ready)
    return (
      <div className="viewer-empty">
        <Box size={30} />
        <p>
          {structure
            ? "Atomic coordinates unavailable in the source"
            : "No linked rare-earth structure"}
        </p>
        <small>Source metadata and observations remain available.</small>
      </div>
    );
  const activeIndex =
    selected ??
    (centerSite !== null
      ? data.atoms.findIndex((a) => a.siteIndex === centerSite)
      : null);
  const atom = data.atoms[activeIndex],
    elements = [...new Set(data.atoms.map((a) => a.element))];
  function restore() {
    setColors({});
    setCutoffs({});
    setSelected(null);
    setCenterSite(null);
    setCell(true);
    setLabels(false);
    setShowBonds(true);
    setReset((n) => n + 1);
  }
  return (
    <div className="crystal-viewer">
      <div className="viewer-heading">
        <span>
          <Box size={14} /> Crystal structure
        </span>
        <span>{data.uniqueSites} unique sites</span>
      </div>
      <div className="viewer-toolbar">
        <label>
          <input
            type="checkbox"
            checked={cell}
            onChange={(e) => setCell(e.target.checked)}
          />
          Cell
        </label>
        <label>
          <input
            type="checkbox"
            checked={showBonds}
            onChange={(e) => setShowBonds(e.target.checked)}
          />
          Bonds
        </label>
        <label>
          <input
            type="checkbox"
            checked={labels}
            onChange={(e) => setLabels(e.target.checked)}
          />
          Labels
        </label>
        <button aria-expanded={settings} onClick={() => setSettings(!settings)}>
          <Settings2 size={14} />
          Settings
        </button>
        <button onClick={restore} aria-label="Reset crystal viewer">
          <RotateCcw size={14} />
        </button>
      </div>
      <div className="canvas-wrap">
        <ViewerBoundary key={`${structure._id}-${reset}`}>
          <Suspense
            fallback={
              <div className="viewer-empty">Loading crystal viewer…</div>
            }
          >
            <Canvas
              key={`${structure._id}-${reset}-${centerSite}`}
              camera={{ position: [13, 10, 15], fov: 38 }}
              dpr={[1, 2]}
              gl={{ antialias: true, alpha: true }}
              aria-label={`Interactive crystal structure ${structure.composition.structural_formula || structure.composition.canonical_formula}`}
            >
              <Scene
                data={data}
                bonds={bonds}
                cell={cell}
                labels={labels}
                colors={colors}
                selected={activeIndex}
                onSelect={setSelected}
                appearance={appearance}
              />
            </Canvas>
          </Suspense>
        </ViewerBoundary>
      </div>
      <div className="viewer-legend">
        {elements.map((e) => (
          <span key={e}>
            <i
              style={{
                background:
                  colors[e] || elementColors[e] || elementColors.default,
              }}
            />
            {e}
          </span>
        ))}
      </div>
      {atom && (
        <div className="atom-inspector">
          <strong>
            {atom.label || atom.element} · {atom.element}
          </strong>
          <span>
            Fractional {atom.coords.map((n) => n.toFixed(3)).join(" / ")} ·
            occupancy {atom.occupancy ?? 1}
          </span>
          <button
            onClick={() => {
              setCenterSite(atom.siteIndex);
              setSelected(null);
            }}
          >
            <Crosshair size={13} />
            Center on atom
          </button>
        </div>
      )}
      {centerSite !== null && (
        <button
          className="restore-cell"
          onClick={() => {
            setCenterSite(null);
            setSelected(null);
          }}
        >
          Return to unit cell
        </button>
      )}
      {settings && (
        <div className="viewer-settings">
          <div className="settings-title">
            <strong>Display settings</strong>
            <button
              onClick={() => {
                setColors({});
                setCutoffs({});
              }}
            >
              Reset styles
            </button>
          </div>
          <div className="settings-columns">
            <span>Element</span>
            <span>Color</span>
            <span>Bond cutoff (Å)</span>
          </div>
          {elements.map((e) => (
            <div className="settings-columns" key={e}>
              <strong>{e}</strong>
              <input
                aria-label={`${e} atom color`}
                type="color"
                value={colors[e] || elementColors[e] || elementColors.default}
                onChange={(event) =>
                  setColors({ ...colors, [e]: event.target.value })
                }
              />
              <input
                type="number"
                min="0"
                max="6"
                step="0.1"
                placeholder="Auto"
                aria-label={`${e} bond cutoff in angstroms`}
                value={cutoffs[e] ?? ""}
                onChange={(event) => {
                  const next = { ...cutoffs };
                  if (event.target.value === "") delete next[e];
                  else
                    next[e] = Math.max(
                      0,
                      Math.min(6, Number(event.target.value)),
                    );
                  setCutoffs(next);
                }}
              />
            </div>
          ))}
          <p>
            Automatic cutoffs use the cpanel covalent-radius model. Set 0 to
            hide bonds for an element. Bonds are a visual guide.
          </p>
        </div>
      )}
      <div className="viewer-help">
        Drag to rotate · scroll to zoom · right-drag to pan · click an atom to
        inspect
      </div>
      {(data.truncated ||
        (labels && data.atoms.length > 90) ||
        bonds.length >= 20000) && (
        <p className="source-warning">
          {data.truncated
            ? `Showing the first 1,200 of ${data.total} display atoms. `
            : ""}
          {labels && data.atoms.length > 90
            ? "Labels are limited to structures with 90 display atoms or fewer. "
            : ""}
          {bonds.length >= 20000
            ? "Bond display is limited to 20,000 connections."
            : ""}
        </p>
      )}
      <div className="viewer-credit">
        Adapted from rareearthdb_cpanel · Cartesian XYZ axes
      </div>
    </div>
  );
}
