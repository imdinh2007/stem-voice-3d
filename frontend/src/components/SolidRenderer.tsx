import { useFrame, useThree } from "@react-three/fiber";
import { Html, Line } from "@react-three/drei";
import { useMemo, useRef, useState } from "react";
import * as THREE from "three";
import type { CoordMode, SolidObject, ViewOptions } from "../types/scene";
import { toThree } from "../utils/coords";

interface Props {
  solid: SolidObject;
  view: ViewOptions;
  coordMode: CoordMode;
}

function edgeKey(a: string, b: string): string {
  return a < b ? `${a}|${b}` : `${b}|${a}`;
}

export function SolidRenderer({ solid, view, coordMode }: Props) {
  const { camera } = useThree();
  const [hiddenMask, setHiddenMask] = useState<string>("");
  const lastMaskRef = useRef<string>("");

  // Precompute Three.js vertex positions & face normals/centers (outward winding guaranteed by solver)
  const geoData = useMemo(() => {
    const vMap: Record<string, THREE.Vector3> = {};
    for (const [k, coords] of Object.entries(solid.vertices)) {
      const [x, y, z] = toThree(coords, coordMode);
      vMap[k] = new THREE.Vector3(x, y, z);
    }

    const faceMeta = solid.faces.map((face) => {
      const pts = face.map((v) => vMap[v]).filter(Boolean);
      const center = new THREE.Vector3();
      pts.forEach((p) => center.add(p));
      if (pts.length > 0) center.divideScalar(pts.length);
      const normal = new THREE.Vector3(0, 1, 0);
      if (pts.length >= 3) {
        const e1 = new THREE.Vector3().subVectors(pts[1], pts[0]);
        const e2 = new THREE.Vector3().subVectors(pts[2], pts[0]);
        normal.crossVectors(e1, e2).normalize();
      }
      const faceEdges: string[] = [];
      for (let i = 0; i < face.length; i++) {
        faceEdges.push(edgeKey(face[i], face[(i + 1) % face.length]));
      }
      return { face, center, normal, faceEdges };
    });

    const edgeIncidence: Record<string, number[]> = {};
    faceMeta.forEach((fm, idx) => {
      fm.faceEdges.forEach((ek) => {
        if (!edgeIncidence[ek]) edgeIncidence[ek] = [];
        edgeIncidence[ek].push(idx);
      });
    });

    // Build triangulated translucent BufferGeometry for solid faces
    const positions: number[] = [];
    for (const face of solid.faces) {
      if (face.length < 3) continue;
      const p0 = vMap[face[0]];
      for (let i = 1; i < face.length - 1; i++) {
        const p1 = vMap[face[i]];
        const p2 = vMap[face[i + 1]];
        if (!p0 || !p1 || !p2) continue;
        positions.push(p0.x, p0.y, p0.z, p1.x, p1.y, p1.z, p2.x, p2.y, p2.z);
      }
    }
    const faceGeo = new THREE.BufferGeometry();
    faceGeo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    faceGeo.computeVertexNormals();

    return { vMap, faceMeta, edgeIncidence, faceGeo };
  }, [solid, coordMode]);

  // Camera-aware textbook hidden-edge (nét đứt) detection
  useFrame(() => {
    if (solid.edges.length === 0 || !view.textbook_dashed_hidden) {
      if (lastMaskRef.current !== "") {
        lastMaskRef.current = "";
        setHiddenMask("");
      }
      return;
    }
    const camPos = camera.position;
    const tmp = new THREE.Vector3();
    const frontFace = geoData.faceMeta.map((fm) => {
      tmp.subVectors(camPos, fm.center);
      return fm.normal.dot(tmp) > -1e-4;
    });

    let mask = "";
    for (const [u, v] of solid.edges) {
      const ek = edgeKey(u, v);
      const incident = geoData.edgeIncidence[ek] || [];
      const anyFront = incident.length === 0 || incident.some((idx) => frontFace[idx]);
      mask += anyFront ? "0" : "1";
    }
    if (mask !== lastMaskRef.current) {
      lastMaskRef.current = mask;
      setHiddenMask(mask);
    }
  });

  // Curved primitive solids (cylinder, cone, sphere)
  if (solid.kind === "sphere" || solid.kind === "cylinder" || solid.kind === "cone") {
    const r = solid.primitive_params.radius ?? 2.2;
    const h = solid.primitive_params.height ?? 4.5;
    return (
      <group>
        {solid.kind === "sphere" && (
          <mesh position={[0, r, 0]}>
            <sphereGeometry args={[r, 36, 24]} />
            <meshStandardMaterial
              color={solid.color}
              transparent={view.solid_translucent}
              opacity={view.solid_translucent ? 0.28 : 0.92}
              roughness={0.3}
            />
          </mesh>
        )}
        {solid.kind === "cylinder" && (
          <mesh position={[0, h / 2, 0]}>
            <cylinderGeometry args={[r, r, h, 36, 1]} />
            <meshStandardMaterial
              color={solid.color}
              transparent={view.solid_translucent}
              opacity={view.solid_translucent ? 0.26 : 0.9}
              roughness={0.35}
            />
          </mesh>
        )}
        {solid.kind === "cone" && (
          <mesh position={[0, h / 2, 0]}>
            <coneGeometry args={[r, h, 36, 1]} />
            <meshStandardMaterial
              color={solid.color}
              transparent={view.solid_translucent}
              opacity={view.solid_translucent ? 0.26 : 0.9}
              roughness={0.35}
            />
          </mesh>
        )}
        {/* Equator / axis hints */}
        <Line
          points={[
            [0, 0, 0],
            [0, solid.kind === "sphere" ? r * 2 : h, 0],
          ]}
          color="#ef4444"
          dashed
          dashSize={0.2}
          gapSize={0.14}
          lineWidth={1.6}
        />
        {view.show_labels && (
          <Html position={[0, solid.kind === "sphere" ? r * 2 + 0.5 : h + 0.5, 0]} center>
            <div className="math-label">
              {solid.name} (R={r}
              {solid.kind !== "sphere" ? `, h=${h}` : ""} {solid.unit})
            </div>
          </Html>
        )}
      </group>
    );
  }

  const conflictingSet = new Set(solid.conflicting_edges.map((e) => e.toUpperCase()));
  const constrainedSet = new Set(solid.constrained_edges.map((e) => e.toUpperCase()));

  return (
    <group>
      {/* Translucent faces */}
      {view.solid_translucent && (
        <mesh geometry={geoData.faceGeo}>
          <meshStandardMaterial
            color={solid.color}
            transparent
            opacity={0.14}
            side={THREE.DoubleSide}
            depthWrite={false}
          />
        </mesh>
      )}

      {/* Edges with dynamic textbook nét đứt */}
      {solid.edges.map(([u, v], idx) => {
        const pu = geoData.vMap[u];
        const pv = geoData.vMap[v];
        if (!pu || !pv) return null;
        const isHidden = view.textbook_dashed_hidden && hiddenMask[idx] === "1";
        const lbl1 = `${u}${v}`.toUpperCase();
        const lbl2 = `${v}${u}`.toUpperCase();
        const isConflict = conflictingSet.has(lbl1) || conflictingSet.has(lbl2);
        const isConstrained = constrainedSet.has(lbl1) || constrainedSet.has(lbl2);
        const color = isConflict ? "#ef4444" : isConstrained ? "#1d4ed8" : "#334155";
        const mid = new THREE.Vector3().addVectors(pu, pv).multiplyScalar(0.5);
        const lenVal = solid.edge_lengths[`${u}${v}`] ?? solid.edge_lengths[`${v}${u}`];

        return (
          <group key={`${u}-${v}`}>
            <Line
              points={[pu, pv]}
              color={color}
              lineWidth={isConflict ? 3 : isConstrained ? 2.6 : 1.9}
              dashed={isHidden}
              dashSize={0.22}
              gapSize={0.16}
            />
            {view.show_measurements && (isConstrained || isConflict) && lenVal !== undefined && (
              <Html position={mid} center>
                <div className={`meas-label ${isConflict ? "conflict" : ""}`}>
                  {u}
                  {v}={lenVal.toFixed(1).replace(/\.0$/, "")} {solid.unit}
                </div>
              </Html>
            )}
          </group>
        );
      })}

      {/* Primary vertices */}
      {Object.entries(solid.vertices).map(([label, coords]) => {
        const p = toThree(coords, coordMode);
        return (
          <group key={label} position={p}>
            <mesh>
              <sphereGeometry args={[0.09, 16, 16]} />
              <meshStandardMaterial color="#0f172a" />
            </mesh>
            {view.show_labels && (
              <Html position={[0, 0.28, 0]} center>
                <div className="math-label">{label}</div>
              </Html>
            )}
          </group>
        );
      })}

      {/* Derived points (midpoints, ratio points) */}
      {Object.entries(solid.extra_points).map(([label, coords]) => {
        const p = toThree(coords, coordMode);
        return (
          <group key={`extra-${label}`} position={p}>
            <mesh>
              <sphereGeometry args={[0.1, 16, 16]} />
              <meshStandardMaterial color="#f59e0b" />
            </mesh>
            {view.show_labels && (
              <Html position={[0, 0.28, 0]} center>
                <div className="math-label">{label}</div>
              </Html>
            )}
          </group>
        );
      })}

      {/* Extra segments */}
      {solid.extra_segments.map((seg) => (
        <Line
          key={seg.id}
          points={[toThree(seg.start, coordMode), toThree(seg.end, coordMode)]}
          color={seg.color}
          lineWidth={2.4}
          dashed={seg.dashed}
          dashSize={0.2}
          gapSize={0.14}
        />
      ))}

      {/* Cross-sections (thiết diện) */}
      {solid.cross_sections.map((cs) => {
        if (cs.vertices.length < 3) return null;
        const pts = cs.vertices.map((c) => new THREE.Vector3(...toThree(c, coordMode)));
        const posArr: number[] = [];
        for (let i = 1; i < pts.length - 1; i++) {
          posArr.push(
            pts[0].x, pts[0].y, pts[0].z,
            pts[i].x, pts[i].y, pts[i].z,
            pts[i + 1].x, pts[i + 1].y, pts[i + 1].z
          );
        }
        const geo = new THREE.BufferGeometry();
        geo.setAttribute("position", new THREE.Float32BufferAttribute(posArr, 3));
        geo.computeVertexNormals();
        const loop = [...pts, pts[0]];
        return (
          <group key={cs.id}>
            <mesh geometry={geo}>
              <meshStandardMaterial
                color={cs.color}
                transparent
                opacity={0.34}
                side={THREE.DoubleSide}
                depthWrite={false}
              />
            </mesh>
            <Line points={loop} color={cs.color} lineWidth={2.6} />
          </group>
        );
      })}
    </group>
  );
}
