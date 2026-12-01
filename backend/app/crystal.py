"""Crystallographic helpers computed from SQL rows only (no CIF files)."""

import math
import re

RARE_EARTHS = ("Sc", "Y", "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu",
               "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu")
CRYSTAL_SYSTEMS = ("Triclinic", "Monoclinic", "Orthorhombic", "Tetragonal",
                   "Trigonal", "Hexagonal", "Cubic")
# Upper bound of each crystal system's International Tables number range.
_SYSTEM_BOUNDS = ((2, "Triclinic"), (15, "Monoclinic"), (74, "Orthorhombic"),
                  (142, "Tetragonal"), (167, "Trigonal"), (194, "Hexagonal"),
                  (230, "Cubic"))
_TERM = re.compile(r"([+-]?)(\d+(?:\.\d+)?(?:/\d+)?|[xyz])")


def crystal_system(it_number):
    if it_number is None:
        return None
    for bound, name in _SYSTEM_BOUNDS:
        if 1 <= it_number <= bound:
            return name
    return None


def crystal_system_sql(column):
    """SQL CASE expression equivalent to crystal_system() for a column name."""
    cases = []
    low = 1
    for bound, name in _SYSTEM_BOUNDS:
        cases.append(f"WHEN {column} BETWEEN {low} AND {bound} THEN '{name}'")
        low = bound + 1
    return "CASE " + " ".join(cases) + " ELSE NULL END"


def cell_volume(a, b, c, alpha, beta, gamma):
    if None in (a, b, c, alpha, beta, gamma):
        return None
    ca, cb, cg = (math.cos(math.radians(x)) for x in (alpha, beta, gamma))
    inside = 1 - ca * ca - cb * cb - cg * cg + 2 * ca * cb * cg
    return round(a * b * c * math.sqrt(inside), 6) if inside > 0 else None


def parse_operation(xyz):
    """Parse 'x-y,-x,z+1/2' into three (coefficients, translation) rows."""
    parts = [p.strip().replace(" ", "").lower() for p in xyz.split(",")]
    if len(parts) != 3:
        raise ValueError(f"Invalid symmetry operation {xyz!r}")
    rows = []
    for part in parts:
        coefficients = {"x": 0.0, "y": 0.0, "z": 0.0}
        shift = 0.0
        position = 0
        for match in _TERM.finditer(part):
            if match.start() != position:
                raise ValueError(f"Invalid symmetry operation {xyz!r}")
            position = match.end()
            sign = -1.0 if match.group(1) == "-" else 1.0
            token = match.group(2)
            if token in coefficients:
                coefficients[token] += sign
            elif "/" in token:
                numerator, denominator = token.split("/")
                shift += sign * float(numerator) / float(denominator)
            else:
                shift += sign * float(token)
        if position != len(part) or not part:
            raise ValueError(f"Invalid symmetry operation {xyz!r}")
        rows.append(((coefficients["x"], coefficients["y"], coefficients["z"]), shift))
    return rows


def _wrap(value):
    value = round(value % 1.0, 6)
    return 0.0 if value >= 1.0 else value


def expand_sites(sites, operations):
    """Apply symmetry operations to asymmetric-unit sites inside one unit cell.

    Returns sites shaped like the input ({label, element, coords, occupancy}),
    with duplicate positions (same element, same wrapped coordinates) removed.
    """
    parsed = [parse_operation(op) for op in operations] or [parse_operation("x,y,z")]
    expanded = []
    seen = set()
    for site in sites:
        x, y, z = site["coords"]
        for rows in parsed:
            coords = tuple(_wrap(cx * x + cy * y + cz * z + shift)
                           for (cx, cy, cz), shift in rows)
            key = (site["element"], coords)
            if key in seen:
                continue
            seen.add(key)
            expanded.append({"label": site["label"], "element": site["element"],
                             "coords": list(coords), "occupancy": site["occupancy"]})
    return expanded
