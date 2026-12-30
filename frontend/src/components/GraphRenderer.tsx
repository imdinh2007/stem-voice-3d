import { Html, Line } from "@react-three/drei";
import { useMemo } from "react";
import * as THREE from "three";
import type { CoordMode, GraphObject, ViewOptions } from "../types/scene";
import { formatNum, toThree } from "../utils/coords";

interface Props {
  graph: GraphObject;
  view: ViewOptions;
  coordMode: CoordMode;
}

function generateTicks(min: number, max: number, step: number): number[] {
  const safeStep = step > 0 ? step : 1;
  const start = Math.ceil(min / safeStep) * safeStep;
  const out: number[] = [];
  for (let v = start; v <= max + 1e-6 && out.length < 40; v += safeStep) {
    if (Math.abs(v) > 1e-6) {
      out.push(Number(v.toFixed(4)));
    }
  }
  return out;
}

function ArrowHead({
  tip,
  dir,
  color,
  size = 0.25,
}: {
  tip: [number, number, number];
  dir: [number, number, number];
  color: string;
  size?: number;
}) {
  const quat = useMemo(() => {
    const q = new THREE.Quaternion();
    const d = new THREE.Vector3(...dir).normalize();
    q.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d);
    return q;
  }, [dir]);
  return (
    <mesh position={tip} quaternion={quat}>
      <coneGeometry args={[size * 0.42, size, 12]} />
      <meshStandardMaterial color={color} />
    </mesh>
  );
}

export function GraphRenderer({ graph, view, coordMode }: Props) {
  if (graph.kind === "axes") {
    const { x_min, x_max, y_min, y_max, z_min, z_max } = graph.bounds;
    const is3d = graph.dims === 3;
    const xTicks = generateTicks(x_min, x_max, graph.tick_step.x);
    const yTicks = generateTicks(y_min, y_max, graph.tick_step.y);
    const zTicks = is3d ? generateTicks(z_min, z_max, graph.tick_step.z) : [];

    // Scale tick marker size proportionally to span so ticks stay legible on any zoom
    const span = Math.max(x_max - x_min, y_max - y_min, is3d ? z_max - z_min : 1);
    const tickLen = Math.max(0.08, span * 0.015);
    const arrowSz = Math.max(0.22, span * 0.032);

    const xEnd = toThree([x_max + tickLen * 2, 0, 0], coordMode);
    const yEnd = toThree([0, y_max + tickLen * 2, 0], coordMode);
    const zEnd = toThree([0, 0, z_max + tickLen * 2], coordMode);

    return (
      <group>
        {/* Ox */}
        <Line points={[toThree([x_min, 0, 0], coordMode), xEnd]} color="#ef4444" lineWidth={2.2} />
        <ArrowHead tip={xEnd} dir={toThree([1, 0, 0], coordMode)} color="#ef4444" size={arrowSz} />
        <Html position={toThree([x_max + tickLen * 4.5, 0, 0], coordMode)} center>
          <span className="axis-label" style={{ color: "#ef4444" }}>x</span>
        </Html>

        {/* Oy */}
        <Line points={[toThree([0, y_min, 0], coordMode), yEnd]} color="#10b981" lineWidth={2.2} />
        <ArrowHead tip={yEnd} dir={toThree([0, 1, 0], coordMode)} color="#10b981" size={arrowSz} />
        <Html position={toThree([0, y_max + tickLen * 4.5, 0], coordMode)} center>
          <span className="axis-label" style={{ color: "#10b981" }}>y</span>
        </Html>

        {/* Oz */}
        {is3d && (
          <>
            <Line points={[toThree([0, 0, z_min], coordMode), zEnd]} color="#3b82f6" lineWidth={2.2} />
            <ArrowHead tip={zEnd} dir={toThree([0, 0, 1], coordMode)} color="#3b82f6" size={arrowSz} />
            <Html position={toThree([0, 0, z_max + tickLen * 4.5], coordMode)} center>
              <span className="axis-label" style={{ color: "#3b82f6" }}>z</span>
            </Html>
          </>
        )}

        {/* Origin O */}
        <Html position={toThree([-tickLen * 2.2, -tickLen * 2.2, 0], coordMode)} center>
          <span className="tick-label">O</span>
        </Html>

        {/* X ticks + faint grid lines in 2D */}
        {xTicks.map((t) => (
          <group key={`xt-${t}`}>
            <Line
              points={[toThree([t, -tickLen, 0], coordMode), toThree([t, tickLen, 0], coordMode)]}
              color="#94a3b8"
              lineWidth={1.2}
            />
            {!is3d && (
              <Line
                points={[toThree([t, y_min, -0.01], coordMode), toThree([t, y_max, -0.01], coordMode)]}
                color="#cbd5e1"
                lineWidth={0.6}
                transparent
                opacity={0.35}
              />
            )}
            <Html position={toThree([t, -tickLen * 3.2, 0], coordMode)} center>
              <span className="tick-label">{formatNum(t)}</span>
            </Html>
          </group>
        ))}

        {/* Y ticks + faint grid lines in 2D */}
        {yTicks.map((t) => (
          <group key={`yt-${t}`}>
            <Line
              points={[toThree([-tickLen, t, 0], coordMode), toThree([tickLen, t, 0], coordMode)]}
              color="#94a3b8"
              lineWidth={1.2}
            />
            {!is3d && (
              <Line
                points={[toThree([x_min, t, -0.01], coordMode), toThree([x_max, t, -0.01], coordMode)]}
                color="#cbd5e1"
                lineWidth={0.6}
                transparent
                opacity={0.35}
              />
            )}
            <Html position={toThree([-tickLen * 3.6, t, 0], coordMode)} center>
              <span className="tick-label">{formatNum(t)}</span>
            </Html>
          </group>
        ))}

        {/* Z ticks */}
        {zTicks.map((t) => (
          <group key={`zt-${t}`}>
            <Line
              points={[toThree([-tickLen, 0, t], coordMode), toThree([tickLen, 0, t], coordMode)]}
              color="#94a3b8"
              lineWidth={1.2}
            />
            <Html position={toThree([-tickLen * 3.2, 0, t], coordMode)} center>
              <span className="tick-label">{formatNum(t)}</span>
            </Html>
          </group>
        ))}
      </group>
    );
  }

  if (graph.kind === "curve_2d") {
    const segs = graph.segments.length > 0 ? graph.segments : graph.points.length >= 2 ? [graph.points] : [];
    const span = Math.max(graph.bounds.x_max - graph.bounds.x_min, graph.bounds.y_max - graph.bounds.y_min, 4);
    const dotR = Math.max(0.08, span * 0.012);

    return (
      <group>
        {segs.map((seg, i) => (
          <Line
            key={i}
            points={seg.map((pt) => toThree(pt, coordMode))}
            color={graph.color}
            lineWidth={3}
          />
        ))}
        {view.show_labels &&
          graph.notable_points.map((np, i) => (
            <group key={i} position={toThree(np.coords, coordMode)}>
              <mesh>
                <sphereGeometry args={[dotR, 16, 16]} />
                <meshStandardMaterial color={np.color} />
              </mesh>
              <Html position={[0, dotR * 3.2, 0]} center>
                <div className="math-label" style={{ borderColor: np.color }}>
                  {np.label}
                </div>
              </Html>
            </group>
          ))}
      </group>
    );
  }

  if (graph.kind === "surface_3d" && graph.surface_grid.length > 1) {
    const geo = useMemo(() => {
      const grid = graph.surface_grid;
      const rows = grid.length;
      const cols = grid[0].length;
      const positions: number[] = [];
      const colors: number[] = [];
      const zMin = graph.bounds.z_min;
      const zRange = Math.max(1e-3, graph.bounds.z_max - zMin);
      const colLow = new THREE.Color("#2563eb");
      const colMid = new THREE.Color("#10b981");
      const colHigh = new THREE.Color("#f97316");

      const pushVert = (pt: [number, number, number]) => {
        const [tx, ty, tz] = toThree(pt, coordMode);
        positions.push(tx, ty, tz);
        const t = Math.max(0, Math.min(1, (pt[2] - zMin) / zRange));
        const c = t < 0.5 ? colLow.clone().lerp(colMid, t * 2) : colMid.clone().lerp(colHigh, (t - 0.5) * 2);
        colors.push(c.r, c.g, c.b);
      };

      for (let r = 0; r < rows - 1; r++) {
        for (let c = 0; c < cols - 1; c++) {
          const p00 = grid[r][c];
          const p10 = grid[r + 1][c];
          const p11 = grid[r + 1][c + 1];
          const p01 = grid[r][c + 1];
          pushVert(p00);
          pushVert(p10);
          pushVert(p11);
          pushVert(p00);
          pushVert(p11);
          pushVert(p01);
        }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
      g.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
      g.computeVertexNormals();
      return g;
    }, [graph, coordMode]);

    return (
      <group>
        <mesh geometry={geo}>
          <meshStandardMaterial
            vertexColors
            transparent
            opacity={0.78}
            side={THREE.DoubleSide}
            roughness={0.35}
          />
        </mesh>
        {view.show_labels && (
          <Html position={toThree([0, 0, graph.bounds.z_max + 0.6], coordMode)} center>
            <div className="math-label">{graph.label}</div>
          </Html>
        )}
      </group>
    );
  }

  if (graph.kind === "vector") {
    const start = toThree(graph.vector_start, coordMode);
    const end = toThree(graph.vector_end, coordMode);
    const dir: [number, number, number] = [end[0] - start[0], end[1] - start[1], end[2] - start[2]];
    return (
      <group>
        <Line points={[start, end]} color={graph.color} lineWidth={3.2} />
        <ArrowHead tip={end} dir={dir} color={graph.color} size={0.3} />
        {view.show_labels && (
          <Html position={end} center>
            <div className="math-label" style={{ color: graph.color }}>
              {graph.label}
            </div>
          </Html>
        )}
      </group>
    );
  }

  return null;
}
