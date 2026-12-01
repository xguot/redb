import test from "node:test";
import assert from "node:assert/strict";
import { createFractionalToCartesianMatrix, isRareEarth } from "./crystal.js";
import { paramsFor, k1Label } from "./api.js";
test("hexagonal lattice preserves 120 degree gamma", () => {
  const m = createFractionalToCartesianMatrix(5, 5, 4, 90, 90, 120);
  assert.ok(Math.abs(m[0][1] + 2.5) < 1e-10);
  assert.ok(Math.abs(m[1][1] - (5 * Math.sqrt(3)) / 2) < 1e-10);
  assert.ok(Math.abs(m[2][2] - 4) < 1e-10);
});
test("query strings preserve composition and omit inactive filters", () => {
  const p = paramsFor({
    elements: "Gd,Fe",
    usable: false,
    page: 1,
    q: "Nd2Fe14B",
    grade: "",
  });
  assert.equal(p.get("elements"), "Gd,Fe");
  assert.equal(p.has("usable"), false);
  assert.equal(p.has("grade"), false);
});
test("rare-earth viewer includes Sc and Y", () => {
  assert.equal(isRareEarth("Sc"), true);
  assert.equal(isRareEarth("Y"), true);
  assert.equal(isRareEarth("Fe"), false);
  assert.equal(k1Label(null), "—");
});
