// Adapted from the cpanel viewer's fractional-cell and spatial-hash routines.
// Symmetry expansion is supplied by the synthetic SQL API, never evaluated as code.
import {
  createFractionalToCartesianMatrix,
  getMaxBondDistance,
  getCovalentRadius,
} from "./crystal.js";
export function prepareAtoms(structure, centerSite = null, limit = 1200) {
  const { a, b, c, alpha, beta, gamma } = structure.lattice;
  const matrix = createFractionalToCartesianMatrix(a, b, c, alpha, beta, gamma);
  const cartesian = (f) =>
    matrix.map((row) => row.reduce((sum, n, i) => sum + n * f[i], 0));
  const source = structure.expanded_sites?.length
    ? structure.expanded_sites
    : structure.sites;
  const base = [],
    seen = new Set();
  for (const site of source) {
    const coords = site.coords.map((n) => {
      const x = ((n % 1) + 1) % 1;
      return x < 1e-5 || x > 1 - 1e-5 ? 0 : x;
    });
    const key = `${site.element}:${coords.map((n) => n.toFixed(5)).join(",")}`;
    if (seen.has(key)) continue;
    seen.add(key);
    base.push({ ...site, coords, siteIndex: base.length });
  }
  const center = base[centerSite];
  const atoms = [];
  for (const site of base) {
    const shifts = center
      ? site.coords.map((n, i) => {
          const d = n - center.coords[i];
          return [d - Math.round(d)];
        })
      : site.coords.map((n) => (n === 0 ? [0, 1] : [n]));
    for (const x of shifts[0])
      for (const y of shifts[1])
        for (const z of shifts[2]) {
          const [cx, cy, cz] = cartesian(
            center ? [x, y, z] : [x - 0.5, y - 0.5, z - 0.5],
          );
          atoms.push({ ...site, x: cx, y: cy, z: cz });
        }
  }
  const corners = Array.from({ length: 8 }, (_, i) =>
    cartesian([i & 1 ? 0.5 : -0.5, i & 2 ? 0.5 : -0.5, i & 4 ? 0.5 : -0.5]),
  );
  const edges = [];
  for (let i = 0; i < 8; i++)
    for (const bit of [1, 2, 4])
      if (!(i & bit)) edges.push([corners[i], corners[i | bit]]);
  return {
    atoms: atoms.slice(0, limit),
    edges,
    total: atoms.length,
    uniqueSites: base.length,
    truncated: atoms.length > limit,
  };
}
class SpatialHash {
  constructor(cellSize) {
    this.cellSize = cellSize;
    this.grid = new Map();
  }
  key(x, y, z) {
    return [x, y, z].map((n) => Math.floor(n / this.cellSize)).join(",");
  }
  insert(atom, index) {
    const k = this.key(atom.x, atom.y, atom.z);
    if (!this.grid.has(k)) this.grid.set(k, []);
    this.grid.get(k).push({ atom, index });
  }
  getNearby(x, y, z) {
    const neighbors = [];
    for (let dx = -1; dx <= 1; dx++)
      for (let dy = -1; dy <= 1; dy++)
        for (let dz = -1; dz <= 1; dz++) {
          const k = this.key(
            x + dx * this.cellSize,
            y + dy * this.cellSize,
            z + dz * this.cellSize,
          );
          if (this.grid.has(k)) neighbors.push(...this.grid.get(k));
        }
    return neighbors;
  }
}
export function calculateBonds(atoms, custom = {}) {
  const maximum = Math.max(3.5, ...Object.values(custom)),
    hash = new SpatialHash(maximum * 1.1),
    bonds = [];
  atoms.forEach((a, i) => hash.insert(a, i));
  for (let i = 0; i < atoms.length; i++)
    for (const { atom: other, index: j } of hash.getNearby(
      atoms[i].x,
      atoms[i].y,
      atoms[i].z,
    )) {
      if (j <= i) continue;
      const atom = atoms[i],
        distance = Math.hypot(
          atom.x - other.x,
          atom.y - other.y,
          atom.z - other.z,
        ),
        cutoff = getMaxBondDistance(atom.element, other.element, custom);
      const ratio =
        distance /
        (getCovalentRadius(atom.element) + getCovalentRadius(other.element));
      const overridden =
        custom[atom.element] !== undefined ||
        custom[other.element] !== undefined;
      if (
        distance > 0.5 &&
        distance < cutoff &&
        distance < maximum &&
        (overridden || (ratio > 0.55 && ratio < 1.18))
      )
        bonds.push({ atom1Index: i, atom2Index: j, distance });
      if (bonds.length >= 20000) return bonds;
    }
  return bonds;
}
