import { Canvas, useThree } from "@react-three/fiber";
import { Grid, OrbitControls } from "@react-three/drei";
import { useEffect, useRef } from "react";
import type { SceneState } from "../types/scene";
import { SolidRenderer } from "./SolidRenderer";
import { GraphRenderer } from "./GraphRenderer";
import { PhysicsRenderer } from "./PhysicsRenderer";
import { CustomVisualRenderer } from "./CustomVisualRenderer";
import { toThree } from "../utils/coords";

interface Props {
  scene: SceneState;
  playing: boolean;
  simTimeRef: React.MutableRefObject<number>;
}

function AutoCamera({ scene }: { scene: SceneState }) {
  const { camera, controls } = useThree() as any;
  const lastModeRef = useRef<string>("");

  useEffect(() => {
    const key = `${scene.coord_mode}:${scene.solids.length}:${scene.graphs.map((g) => g.kind).join(",")}:${scene.physics.map((p) => p.kind).join(",")}`;
    if (key === lastModeRef.current) return;
    lastModeRef.current = key;

    if (scene.coord_mode === "2d_xy") {
      // Frame active 2D graph bounds cleanly
      const curve = scene.graphs.find((g) => g.kind === "curve_2d" || g.kind === "axes");
      if (curve) {
        const cx = (curve.bounds.x_min + curve.bounds.x_max) / 2;
        const cy = (curve.bounds.y_min + curve.bounds.y_max) / 2;
        const span = Math.max(curve.bounds.x_max - curve.bounds.x_min, curve.bounds.y_max - curve.bounds.y_min, 8);
        camera.position.set(cx, cy, span * 1.15);
        if (controls) {
          controls.target.set(cx, cy, 0);
          controls.update();
        }
        return;
      }
      camera.position.set(0, 0, 14);
      if (controls) {
        controls.target.set(0, 0, 0);
        controls.update();
      }
    } else if (scene.solids.length > 0) {
      const s = scene.solids[0];
      const verts = Object.values(s.vertices);
      if (verts.length > 0) {
        const pts = verts.map((v) => toThree(v, scene.coord_mode));
        const cx = pts.reduce((a, p) => a + p[0], 0) / pts.length;
        const cy = pts.reduce((a, p) => a + p[1], 0) / pts.length;
        const cz = pts.reduce((a, p) => a + p[2], 0) / pts.length;
        const maxR = Math.max(
          ...pts.map((p) => Math.hypot(p[0] - cx, p[1] - cy, p[2] - cz)),
          3
        );
        camera.position.set(cx + maxR * 1.6, cy + maxR * 1.2, cz + maxR * 1.8);
        if (controls) {
          controls.target.set(cx, cy, cz);
          controls.update();
        }
      } else {
        camera.position.set(7.5, 6.0, 8.5);
        if (controls) {
          controls.target.set(0, 2.0, 0);
          controls.update();
        }
      }
    } else {
      camera.position.set(8, 6.5, 9);
      if (controls) {
        controls.target.set(0, 1, 0);
        controls.update();
      }
    }
  }, [scene, camera, controls]);

  return null;
}

export function SceneCanvas({ scene, playing, simTimeRef }: Props) {
  return (
    <div className="canvas-layer">
      <Canvas camera={{ position: [8, 6.5, 9], fov: 42 }}>
        <ambientLight intensity={0.75} />
        <directionalLight position={[10, 16, 10]} intensity={0.95} />
        <directionalLight position={[-10, 5, -8]} intensity={0.35} />

        {scene.coord_mode === "3d_z_up" && (
          <Grid
            args={[30, 30]}
            cellSize={1}
            sectionSize={5}
            fadeDistance={36}
            cellColor="#64748b"
            sectionColor="#475569"
            infiniteGrid
            position={[0, -0.02, 0]}
          />
        )}

        <AutoCamera scene={scene} />
        <OrbitControls makeDefault enableDamping dampingFactor={0.08} />

        {scene.solids.map((solid) => (
          <SolidRenderer key={solid.id} solid={solid} view={scene.view} coordMode={scene.coord_mode} />
        ))}

        {scene.graphs.map((graph) => (
          <GraphRenderer key={graph.id} graph={graph} view={scene.view} coordMode={scene.coord_mode} />
        ))}

        {scene.physics.map((sim) => (
          <PhysicsRenderer
            key={sim.id}
            sim={sim}
            view={scene.view}
            coordMode={scene.coord_mode}
            playing={playing}
            simTimeRef={simTimeRef}
          />
        ))}

        {scene.custom_visuals.map((cv) => (
          <CustomVisualRenderer key={cv.id} visual={cv} coordMode={scene.coord_mode} />
        ))}
      </Canvas>
    </div>
  );
}
