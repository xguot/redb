import test from "node:test";
import assert from "node:assert/strict";
import { elements } from "./elements.js";
import { prepareAtoms, calculateBonds } from "./crystal-model.js";
const lattice = { a: 4, b: 4, c: 4, alpha: 90, beta: 90, gamma: 90 };
const site = (element, coords) => ({ element, coords, occupancy: 1 });
test("cpanel layout covers all 118 elements without overlapping cells", () => {
  assert.equal(elements.length, 118);
  assert.equal(new Set(elements.map((e) => e.number)).size, 118);
  assert.equal(new Set(elements.map((e) => `${e.row}:${e.col}`)).size, 118);
  assert.deepEqual(
    elements.filter((e) => e.row === 9).map((e) => e.symbol),
    "La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu".split(" "),
  );
});
test("periodic duplicates and boundary images collapse when centered on an atom", () => {
  const structure = {
    lattice,
    sites: [site("Gd", [0, 0, 0]), site("Fe", [0.5, 0.5, 0.5])],
    expanded_sites: [
      site("Gd", [0, 0, 0]),
      site("Gd", [1, 0, 0]),
      site("Fe", [0.5, 0.5, 0.5]),
    ],
  };
  const cell = prepareAtoms(structure);
  assert.equal(cell.uniqueSites, 2);
  assert.equal(cell.atoms.length, 9);
  assert.equal(cell.edges.length, 12);
  const centered = prepareAtoms(structure, 0);
  assert.equal(centered.atoms.length, 2);
  assert.deepEqual(
    [centered.atoms[0].x, centered.atoms[0].y, centered.atoms[0].z],
    [0, 0, 0],
  );
  assert.ok(
    Math.abs(
      Math.hypot(
        centered.atoms[1].x,
        centered.atoms[1].y,
        centered.atoms[1].z,
      ) - Math.sqrt(12),
    ) < 1e-10,
  );
});
test("spatial bond calculation honors custom thresholds and disabled elements", () => {
  const atoms = [
    { element: "Gd", x: 0, y: 0, z: 0 },
    { element: "Fe", x: 2, y: 0, z: 0 },
    { element: "Fe", x: 5.1, y: 0, z: 0 },
  ];
  assert.equal(calculateBonds(atoms).length, 1);
  assert.equal(calculateBonds(atoms, { Gd: 0, Fe: 0 }).length, 0);
  assert.equal(calculateBonds(atoms, { Fe: 3.2 }).length, 2);
  assert.equal(calculateBonds(atoms, { Gd: 1, Fe: 1 }).length, 0);
});
test("triclinic cell centering preserves crystallographic distances and render bounds", () => {
  const structure = {
    lattice: { a: 5, b: 6, c: 7, alpha: 76, beta: 85, gamma: 112 },
    sites: [site("Sm", [0.9, 0.1, 0.3]), site("Co", [0.1, 0.1, 0.3])],
  };
  const data = prepareAtoms(structure, 0);
  assert.ok(
    Math.abs(
      Math.hypot(data.atoms[1].x, data.atoms[1].y, data.atoms[1].z) - 1,
    ) < 1e-10,
  );
  const limited = prepareAtoms(
    { lattice, sites: [site("Gd", [0, 0, 0])] },
    null,
    3,
  );
  assert.equal(limited.total, 8);
  assert.equal(limited.atoms.length, 3);
  assert.equal(limited.truncated, true);
});
