// Adapted from rareearthdb_cpanel/frontend/src/components/ThreeViewer.jsx.
// Element colors for common elements
const elementColors = {
  // Rare earths (already Vesta‑matched)
  La: "#70A0E0",
  Ce: "#FFD700",
  Pr: "#A0D0A0",
  Nd: "#C0C0C0",
  Pm: "#A0D0A0",
  Sm: "#A0D0A0",
  Eu: "#A0D0A0",
  Gd: "#A0D0A0",
  Tb: "#A0D0A0",
  Dy: "#A0D0A0",
  Ho: "#A0D0A0",
  Er: "#A0D0A0",
  Tm: "#A0D0A0",
  Yb: "#A0D0A0",
  Lu: "#A0D0A0",

  // Common elements (Jmol / Vesta default colors)
  H: "#FFFFFF", // white
  He: "#D9FFFF", // cyan
  Li: "#CC80FF", // violet
  Be: "#C2FF00", // dark green
  B: "#FFB5B5", // salmon
  C: "#909090", // dark grey
  N: "#3050F8", // blue
  O: "#FF0D0D", // red
  F: "#90E050", // light green
  Ne: "#B3E3F5", // light blue
  Na: "#AB5CF2", // purple
  Mg: "#8AFF00", // bright green
  Al: "#BFA6A6", // light grey-pink
  Si: "#F0C8A0", // beige
  P: "#FF8000", // orange
  S: "#FFFF30", // yellow
  Cl: "#1FF01F", // green
  Ar: "#80D1E3", // light turquoise
  K: "#8F40D4", // violet
  Ca: "#3DFF00", // dark green
  Sc: "#E6E6E6", // silver
  Ti: "#BFC2C7", // grey
  V: "#A6A6AB", // grey
  Cr: "#8A99C7", // steel blue
  Mn: "#9C7AC7", // violet
  Fe: "#E06633", // orange-brown
  Co: "#F090A0", // light red
  Ni: "#50D050", // green
  Cu: "#C88033", // brown
  Zn: "#7D80B0", // slate blue
  Ga: "#C28F8F", // light brown
  Ge: "#668F8F", // dark grey-blue
  As: "#BD80E3", // purple
  Se: "#FFA100", // orange
  Br: "#A62929", // brown
  Kr: "#5CB8D1", // light blue
  Rb: "#702EB0", // dark violet
  Sr: "#00FF00", // bright green
  Y: "#94FFFF", // cyan
  Zr: "#94E0E0", // light teal
  Nb: "#73C2C9", // turquoise
  Mo: "#54B5B5", // teal
  Tc: "#3B9E9E", // dark teal
  Ru: "#248F8F", // dark green-blue
  Rh: "#0A7D8C", // dark teal
  Pd: "#006985", // dark teal
  Ag: "#C0C0C0", // silver
  Cd: "#FFD98F", // light yellow
  In: "#A67573", // brown
  Sn: "#668080", // dark grey-blue
  Sb: "#9E63B5", // purple
  Te: "#D47A00", // orange-brown
  I: "#940094", // dark purple
  Xe: "#429EB0", // dark cyan
  Cs: "#57178F", // deep violet
  Ba: "#00C900", // dark green

  // Default fallback
  default: "#888888",
};

// Atom sizes based on element
const elementSizes = {
  rareEarth: 0.5,
  C: 0.3,
  N: 0.3,
  O: 0.25,
  H: 0.15,
  Al: 0.35,
  Ni: 0.3,
  Ge: 0.3,
  default: 0.35,
};

// Function to determine if an element is a rare earth
function isRareEarth(element) {
  const rareEarths = [
    "Sc",
    "Y",
    "La",
    "Ce",
    "Pr",
    "Nd",
    "Pm",
    "Sm",
    "Eu",
    "Gd",
    "Tb",
    "Dy",
    "Ho",
    "Er",
    "Tm",
    "Yb",
    "Lu",
  ];
  return rareEarths.includes(element);
}

// Determine if an element is typically metallic
function isMetal(element) {
  const metals = new Set([
    "Li",
    "Na",
    "K",
    "Rb",
    "Cs",
    "Fr",
    "Be",
    "Mg",
    "Ca",
    "Sr",
    "Ba",
    "Ra",
    "Al",
    "Ga",
    "In",
    "Sn",
    "Tl",
    "Pb",
    "Bi",
    "Sc",
    "Ti",
    "V",
    "Cr",
    "Mn",
    "Fe",
    "Co",
    "Ni",
    "Cu",
    "Zn",
    "Y",
    "Zr",
    "Nb",
    "Mo",
    "Tc",
    "Ru",
    "Rh",
    "Pd",
    "Ag",
    "Cd",
    "Hf",
    "Ta",
    "W",
    "Re",
    "Os",
    "Ir",
    "Pt",
    "Au",
    "Hg",
    "La",
    "Ce",
    "Pr",
    "Nd",
    "Pm",
    "Sm",
    "Eu",
    "Gd",
    "Tb",
    "Dy",
    "Ho",
    "Er",
    "Tm",
    "Yb",
    "Lu",
    "Ac",
    "Th",
    "Pa",
    "U",
    "Np",
    "Pu",
    "Am",
    "Cm",
  ]);
  return metals.has(element);
}

// More accurate covalent radii (in Angstroms)
function getCovalentRadius(element) {
  const radii = {
    H: 0.31,
    C: 0.76,
    N: 0.71,
    O: 0.66,
    F: 0.57,
    Si: 1.11,
    P: 1.07,
    S: 1.05,
    Cl: 1.02,
    Al: 1.21,
    Ni: 1.24,
    Ge: 1.22,
    Ga: 1.22,
    Pd: 1.39,
    Sb: 1.39,
    La: 2.07,
    Ce: 2.04,
    Pr: 2.03,
    Nd: 2.01,
    Pm: 1.99,
    Sm: 1.98,
    Eu: 2.4,
    Gd: 1.96,
    Tb: 1.94,
    Dy: 1.92,
    Ho: 1.92,
    Er: 1.89,
    Tm: 1.87,
    Yb: 2.4,
    Lu: 1.87,
    Th: 2.06,
    U: 1.96,
    Pu: 1.87,
    Fe: 1.32,
    Co: 1.26,
    Cu: 1.32,
    Zn: 1.22,
    Ag: 1.45,
    Au: 1.36,
    Pt: 1.36,
    default: 1.5,
  };
  return radii[element] || radii.default;
}

// Calculate maximum bond distance with minimal tolerance
function getMaxBondDistance(element1, element2, customBondLengths) {
  const r1 = getCovalentRadius(element1);
  const r2 = getCovalentRadius(element2);

  const customLength1 = customBondLengths?.[element1];
  const customLength2 = customBondLengths?.[element2];

  if (customLength1 === 0 || customLength2 === 0) {
    return 0;
  }

  if (customLength1 !== undefined && customLength2 !== undefined) {
    return (customLength1 + customLength2) / 2;
  } else if (customLength1 !== undefined) {
    return customLength1;
  } else if (customLength2 !== undefined) {
    return customLength2;
  }

  const isMetal1 = isMetal(element1);
  const isMetal2 = isMetal(element2);

  let tolerance;
  if (isMetal1 && isMetal2) {
    tolerance = 1.15;
  } else if (isMetal1 || isMetal2) {
    tolerance = 1.1;
  } else {
    tolerance = 1.08;
  }

  return (r1 + r2) * tolerance;
}

// Get bond color based on the atoms involved
function getBondColor(atom1, atom2) {
  if (isMetal(atom1.element) && isMetal(atom2.element)) {
    return "#A0A0A0";
  }
  if (atom1.element === "Sb" || atom2.element === "Sb") {
    return "#8080A0";
  }
  const nonMetal = isMetal(atom1.element) ? atom2.element : atom1.element;
  const color = elementColors[nonMetal] || "#909090";
  return color;
}

// Fold fractional coordinate into [0, 1) range
function foldCoordinate(coord) {
  let folded = coord % 1;
  if (folded < 0) folded += 1;
  if (Math.abs(folded) < 1e-10) folded = 0;
  return folded;
}

// Create transformation matrix from fractional to Cartesian coordinates
function createFractionalToCartesianMatrix(a, b, c, alpha, beta, gamma) {
  // Convert angles from degrees to radians
  const alphaRad = (alpha * Math.PI) / 180;
  const betaRad = (beta * Math.PI) / 180;
  const gammaRad = (gamma * Math.PI) / 180;

  // Calculate unit cell vectors
  const cosAlpha = Math.cos(alphaRad);
  const cosBeta = Math.cos(betaRad);
  const cosGamma = Math.cos(gammaRad);
  const sinGamma = Math.sin(gammaRad);

  // Volume factor
  const volumeFactor = Math.sqrt(
    1 -
      cosAlpha * cosAlpha -
      cosBeta * cosBeta -
      cosGamma * cosGamma +
      2 * cosAlpha * cosBeta * cosGamma,
  );

  // Transformation matrix (standard crystallographic convention)
  // a along x-axis, b in xy-plane
  const matrix = [
    [a, b * cosGamma, c * cosBeta],
    [0, b * sinGamma, (c * (cosAlpha - cosBeta * cosGamma)) / sinGamma],
    [0, 0, (c * volumeFactor) / sinGamma],
  ];

  return matrix;
}

export {
  elementColors,
  elementSizes,
  isRareEarth,
  getMaxBondDistance,
  getCovalentRadius,
  createFractionalToCartesianMatrix,
};
