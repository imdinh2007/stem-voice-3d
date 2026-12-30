import { useFrame } from "@react-three/fiber";
import { Html, Line } from "@react-three/drei";
import { useMemo, useRef, useState } from "react";
import * as THREE from "three";
import type { CoordMode, PhysicsForce, PhysicsObject, ViewOptions } from "../types/scene";
import { toThree } from "../utils/coords";

interface Props {
  sim: PhysicsObject;
  view: ViewOptions;
  coordMode: CoordMode;
  playing: boolean;
  simTimeRef: React.MutableRefObject<number>;
}

function VecArrow({
  start,
  end,
  color,
  label,
  dashed = false,
}: {
  start: [number, number, number];
  end: [number, number, number];
  color: string;
  label?: string;
  dashed?: boolean;
}) {
  const dir = useMemo(
    () => new THREE.Vector3(end[0] - start[0], end[1] - start[1], end[2] - start[2]),
    [start, end]
  );
  const len = dir.length();
  const quat = useMemo(() => {
    const q = new THREE.Quaternion();
    if (len > 1e-5) {
      q.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());
    }
    return q;
  }, [dir, len]);

  if (len < 1e-4) return null;
  return (
    <group>
      <Line points={[start, end]} color={color} lineWidth={2.8} dashed={dashed} dashSize={0.22} gapSize={0.14} />
      <mesh position={end} quaternion={quat}>
        <coneGeometry args={[0.14, 0.34, 12]} />
        <meshStandardMaterial color={color} />
      </mesh>
      {label && (
        <Html position={end} center>
          <div className="math-label" style={{ borderColor: color }}>
            {label}
          </div>
        </Html>
      )}
    </group>
  );
}

export function PhysicsRenderer({ sim, view, coordMode, playing, simTimeRef }: Props) {
  const ballRef = useRef<THREE.Mesh>(null);
  const [waveTick, setWaveTick] = useState(0);
  const lastWaveUpdate = useRef(0);

  // Animate projectile ball or mechanical wave
  useFrame((_, delta) => {
    if (playing) {
      simTimeRef.current = (simTimeRef.current + Math.min(delta, 0.05)) % Math.max(0.5, sim.duration);
    }
    if (sim.kind === "projectile" && ballRef.current) {
      const samples: number[][] = sim.computed.samples || [];
      const scale = Math.max(1, sim.computed.scale || 10) / 10.0;
      const tFlight = Math.max(0.1, sim.computed.flight_time || 1);
      const frac = Math.min(1, (simTimeRef.current % tFlight) / tFlight);
      const idx = Math.min(samples.length - 1, Math.floor(frac * (samples.length - 1)));
      if (samples[idx]) {
        const [x, y] = samples[idx];
        ballRef.current.position.set(x / scale - 5, y / scale, 0);
      }
    }
    if (sim.kind === "wave" && playing) {
      const now = simTimeRef.current;
      if (Math.abs(now - lastWaveUpdate.current) > 0.03) {
        lastWaveUpdate.current = now;
        setWaveTick(now);
      }
    }
  });

  if (sim.kind === "projectile") {
    const samples: number[][] = sim.computed.samples || [];
    const scale = Math.max(1, sim.computed.scale || 10) / 10.0;
    const pts: [number, number, number][] = samples.map(([x, y]) => [x / scale - 5, y / scale, 0]);
    const hMax = sim.computed.max_height ?? 0;
    const xRange = sim.computed.range ?? 0;
    const xApex = sim.computed.x_apex ?? 0;

    return (
      <group>
        {/* Ground plane line */}
        <Line points={[[-6, 0, 0], [6, 0, 0]]} color="#64748b" lineWidth={2.5} />
        <Line points={[[-5, 0, 0], [-5, Math.max(4, hMax / scale + 1), 0]]} color="#94a3b8" lineWidth={1.6} />

        {/* Trajectory parabola */}
        {pts.length >= 2 && (
          <Line points={pts} color="#0ea5e9" lineWidth={2.6} dashed dashSize={0.28} gapSize={0.16} />
        )}

        {/* Moving projectile */}
        <mesh ref={ballRef} position={pts[0] || [-5, 0, 0]}>
          <sphereGeometry args={[0.26, 24, 24]} />
          <meshStandardMaterial color="#f97316" roughness={0.25} />
        </mesh>

        {/* Peak & range markers */}
        {view.show_labels && (
          <>
            <Html position={[xApex / scale - 5, hMax / scale + 0.5, 0]} center>
              <div className="meas-label">Hmax = {hMax} m</div>
            </Html>
            <Html position={[xRange / scale - 5, -0.5, 0]} center>
              <div className="meas-label">R = {xRange} m</div>
            </Html>
          </>
        )}
      </group>
    );
  }

  if (sim.kind === "forces") {
    const forces: PhysicsForce[] = sim.computed.forces || [];
    const res: PhysicsForce | undefined = sim.computed.resultant;
    const maxMag = Math.max(
      res?.magnitude || 1,
      ...forces.map((f) => f.magnitude),
      5
    );
    const s = 5.0 / maxMag;
    return (
      <group>
        {/* Free-body mass node */}
        <mesh position={[0, 0, 0]}>
          <boxGeometry args={[0.7, 0.7, 0.7]} />
          <meshStandardMaterial color="#334155" />
        </mesh>
        {forces.map((f, i) => (
          <VecArrow
            key={i}
            start={[0, 0, 0]}
            end={[f.fx * s, f.fy * s, 0]}
            color={f.color}
            label={`${f.name}=${f.magnitude}N`}
          />
        ))}
        {/* Parallelogram dashed guide for 2 forces */}
        {forces.length === 2 && res && (
          <>
            <Line
              points={[
                [forces[0].fx * s, forces[0].fy * s, 0],
                [res.fx * s, res.fy * s, 0],
              ]}
              color="#94a3b8"
              dashed
              dashSize={0.2}
              gapSize={0.14}
              lineWidth={1.3}
            />
            <Line
              points={[
                [forces[1].fx * s, forces[1].fy * s, 0],
                [res.fx * s, res.fy * s, 0],
              ]}
              color="#94a3b8"
              dashed
              dashSize={0.2}
              gapSize={0.14}
              lineWidth={1.3}
            />
          </>
        )}
        {res && (
          <VecArrow
            start={[0, 0, 0]}
            end={[res.fx * s, res.fy * s, 0]}
            color={res.color}
            label={`F_ht=${res.magnitude}N`}
          />
        )}
      </group>
    );
  }

  if (sim.kind === "wave") {
    const A = sim.params.amplitude ?? 1.5;
    const lam = sim.params.wavelength ?? 4.0;
    const f = sim.params.frequency ?? 1.0;
    const k = (2 * Math.PI) / lam;
    const omega = 2 * Math.PI * f;
    const pts: [number, number, number][] = [];
    for (let i = 0; i <= 140; i++) {
      const x = -6 + (12 * i) / 140;
      const y = A * Math.sin(k * x - omega * waveTick);
      pts.push([x, y, 0]);
    }
    return (
      <group>
        <Line points={[[-6.5, 0, 0], [6.5, 0, 0]]} color="#94a3b8" lineWidth={1.5} />
        <Line points={pts} color="#0ea5e9" lineWidth={3.2} />
        {pts
          .filter((_, idx) => idx % 10 === 0)
          .map((p, i) => (
            <mesh key={i} position={p}>
              <sphereGeometry args={[0.11, 14, 14]} />
              <meshStandardMaterial color="#f97316" />
            </mesh>
          ))}
      </group>
    );
  }

  if (sim.kind === "optics") {
    const fLen = sim.params.focal_length ?? 15;
    const dObj = sim.params.object_distance ?? 25;
    const hObj = sim.params.object_height ?? 6;
    const dImg = sim.computed.image_distance ?? 37.5;
    const hImg = sim.computed.image_height ?? -9;
    const isReal = Boolean(sim.computed.is_real);
    const atInf = Boolean(sim.computed.at_infinity);
    const scale = 6.0;

    const fx = fLen / scale;
    const ox = -dObj / scale;
    const oy = hObj / scale;
    const ix = Math.max(-9, Math.min(9, dImg / scale));
    const iy = Math.max(-5, Math.min(5, hImg / scale));

    return (
      <group>
        {/* Optical axis */}
        <Line points={[[-8, 0, 0], [8, 0, 0]]} color="#64748b" lineWidth={1.8} />
        {/* Thin lens vertical plane */}
        <Line points={[[0, -3.5, 0], [0, 3.5, 0]]} color="#0ea5e9" lineWidth={4} />
        {/* Focal points F and F' */}
        <mesh position={[-fx, 0, 0]}>
          <sphereGeometry args={[0.1, 12, 12]} />
          <meshStandardMaterial color="#ef4444" />
        </mesh>
        <mesh position={[fx, 0, 0]}>
          <sphereGeometry args={[0.1, 12, 12]} />
          <meshStandardMaterial color="#ef4444" />
        </mesh>
        {view.show_labels && (
          <>
            <Html position={[-fx, -0.45, 0]} center><span className="math-label">F</span></Html>
            <Html position={[fx, -0.45, 0]} center><span className="math-label">F'</span></Html>
          </>
        )}
        {/* Object arrow AB */}
        <VecArrow start={[ox, 0, 0]} end={[ox, oy, 0]} color="#10b981" label="AB" />
        {/* Image arrow A'B' */}
        {!atInf && (
          <VecArrow
            start={[ix, 0, 0]}
            end={[ix, iy, 0]}
            color={isReal ? "#f59e0b" : "#8b5cf6"}
            label={isReal ? "A'B' (thật)" : "A'B' (ảo)"}
            dashed={!isReal}
          />
        )}
        {/* Ray 1: parallel -> lens -> through F' */}
        <Line points={[[ox, oy, 0], [0, oy, 0]]} color="#ef4444" lineWidth={1.8} />
        {!atInf && (
          <Line
            points={isReal ? [[0, oy, 0], [ix, iy, 0]] : [[0, oy, 0], [fx * 2, oy - (oy / Math.max(0.1, fx)) * fx * 2, 0]]}
            color="#ef4444"
            lineWidth={1.8}
          />
        )}
        {/* Ray 2: through optical center O */}
        {!atInf && (
          <Line
            points={[[ox, oy, 0], [ix, iy, 0]]}
            color="#f59e0b"
            lineWidth={1.8}
            dashed={!isReal}
          />
        )}
      </group>
    );
  }

  // electric_field
  const charges: { q: number; x: number; y: number; z: number }[] = sim.computed.charges || [];
  const arrows: { start: number[]; dir: number[]; length: number }[] = sim.computed.arrows || [];
  return (
    <group>
      {charges.map((c, i) => (
        <group key={i} position={toThree([c.x, c.y, c.z], coordMode)}>
          <mesh>
            <sphereGeometry args={[0.42, 24, 24]} />
            <meshStandardMaterial color={c.q >= 0 ? "#ef4444" : "#3b82f6"} />
          </mesh>
          {view.show_labels && (
            <Html position={[0, 0.7, 0]} center>
              <div className="math-label">{c.q >= 0 ? `+${c.q}` : c.q} μC</div>
            </Html>
          )}
        </group>
      ))}
      {arrows.map((a, i) => {
        const s = toThree(a.start, coordMode);
        const d = toThree(a.dir, coordMode);
        const e: [number, number, number] = [
          s[0] + d[0] * a.length,
          s[1] + d[1] * a.length,
          s[2] + d[2] * a.length,
        ];
        return <Line key={i} points={[s, e]} color="#0ea5e9" lineWidth={1.8} />;
      })}
    </group>
  );
}
