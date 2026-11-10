// Rendering components reused and adapted from rareearthdb_cpanel ThreeViewer.jsx.
import React, { useMemo, useEffect } from "react";
import * as THREE from "three";
export function AtomGroup({
  atoms,
  colors,
  sizes,
  centerAtomIndex,
  highlightColor,
  onAtomClick,
}) {
  const geometry = useMemo(() => new THREE.SphereGeometry(1, 32, 32), []);

  useEffect(() => () => geometry.dispose(), [geometry]);
  return (
    <group>
      {atoms.map((atom, index) => {
        const isCenter = index === centerAtomIndex;
        const scale = isCenter ? sizes[index] * 1.5 : sizes[index];
        const hexColor = isCenter ? highlightColor : colors[index];

        return (
          <mesh
            key={index}
            position={[atom.x, atom.y, atom.z]}
            scale={[scale, scale, scale]}
            geometry={geometry}
            onClick={(e) => {
              e.stopPropagation();
              if (onAtomClick) onAtomClick(index);
            }}
          >
            <meshLambertMaterial
              color={hexColor}
              emissive={isCenter ? hexColor : undefined}
              emissiveIntensity={isCenter ? 0.2 : 0}
              transparent={atom.occupancy < 1}
              opacity={Math.max(0.2, atom.occupancy ?? 1)}
            />
          </mesh>
        );
      })}
    </group>
  );
}

// Bond Lines Component
export function BondLines({ bonds, atomPositions, color = "#595959" }) {
  const geometry = useMemo(() => {
    if (bonds.length === 0) return null;

    const positions = [];
    const colors = [];

    bonds.forEach((bond) => {
      const start = atomPositions[bond.atom1Index];
      const end = atomPositions[bond.atom2Index];

      if (start && end) {
        positions.push(start[0], start[1], start[2]);
        positions.push(end[0], end[1], end[2]);

        const bondColor = new THREE.Color(color);
        colors.push(bondColor.r, bondColor.g, bondColor.b);
        colors.push(bondColor.r, bondColor.g, bondColor.b);
      }
    });

    const geo = new THREE.BufferGeometry();
    geo.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(positions, 3),
    );
    geo.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    return geo;
  }, [bonds, atomPositions, color]);

  useEffect(() => () => geometry?.dispose(), [geometry]);
  if (!geometry || bonds.length === 0) return null;

  return (
    <lineSegments geometry={geometry}>
      <lineBasicMaterial
        vertexColors={true}
        transparent
        opacity={0.8}
        linewidth={1}
      />
    </lineSegments>
  );
}

// Highlighted bonds component
export function HighlightedBonds({
  bonds,
  atomPositions,
  centerAtomIndex,
  highlightColor,
}) {
  const cylinderGeometry = useMemo(
    () => new THREE.CylinderGeometry(0.08, 0.08, 1, 8),
    [],
  );

  const highlightedBonds = useMemo(() => {
    if (centerAtomIndex === null || centerAtomIndex === undefined) return [];
    return bonds.filter(
      (bond) =>
        bond.atom1Index === centerAtomIndex ||
        bond.atom2Index === centerAtomIndex,
    );
  }, [bonds, centerAtomIndex]);

  useEffect(() => () => cylinderGeometry.dispose(), [cylinderGeometry]);
  if (highlightedBonds.length === 0) return null;

  return (
    <group>
      {highlightedBonds.map((bond, index) => {
        const start = atomPositions[bond.atom1Index];
        const end = atomPositions[bond.atom2Index];
        if (!start || !end) return null;

        const midpoint = new THREE.Vector3(
          (start[0] + end[0]) / 2,
          (start[1] + end[1]) / 2,
          (start[2] + end[2]) / 2,
        );
        const direction = new THREE.Vector3(
          end[0] - start[0],
          end[1] - start[1],
          end[2] - start[2],
        );
        const length = direction.length();

        return (
          <mesh
            key={`highlight-bond-${index}`}
            position={midpoint}
            quaternion={new THREE.Quaternion().setFromUnitVectors(
              new THREE.Vector3(0, 1, 0),
              direction.normalize(),
            )}
            scale={[1, length, 1]}
            geometry={cylinderGeometry}
          >
            <meshLambertMaterial
              color={highlightColor}
              emissive={highlightColor}
              emissiveIntensity={0.3}
            />
          </mesh>
        );
      })}
    </group>
  );
}
