import { Html, Line } from "@react-three/drei";
import type { CoordMode, CustomVisualObject } from "../types/scene";
import { toThree } from "../utils/coords";

interface Props {
  visual: CustomVisualObject;
  coordMode: CoordMode;
}

export function CustomVisualRenderer({ visual, coordMode }: Props) {
  return (
    <group>
      {visual.primitives.map((p, idx) => {
        const pos = toThree(p.position, coordMode);
        if (p.kind === "sphere") {
          return (
            <mesh key={idx} position={pos}>
              <sphereGeometry args={[p.radius, 24, 24]} />
              <meshStandardMaterial color={p.color} transparent opacity={p.opacity} />
            </mesh>
          );
        }
        if (p.kind === "box") {
          return (
            <mesh key={idx} position={pos}>
              <boxGeometry args={p.size} />
              <meshStandardMaterial color={p.color} transparent opacity={p.opacity} />
            </mesh>
          );
        }
        if (p.kind === "cylinder") {
          return (
            <mesh key={idx} position={pos}>
              <cylinderGeometry args={[p.radius, p.radius, p.height, 24]} />
              <meshStandardMaterial color={p.color} transparent opacity={p.opacity} />
            </mesh>
          );
        }
        if (p.kind === "line" && p.end) {
          return (
            <Line
              key={idx}
              points={[pos, toThree(p.end, coordMode)]}
              color={p.color}
              lineWidth={2.4}
              dashed={p.dashed}
            />
          );
        }
        if (p.kind === "plane") {
          return (
            <mesh key={idx} position={pos} rotation={p.rotation}>
              <planeGeometry args={[p.size[0], p.size[1]]} />
              <meshStandardMaterial color={p.color} transparent opacity={p.opacity} side={2} />
            </mesh>
          );
        }
        if (p.kind === "label") {
          return (
            <Html key={idx} position={pos} center>
              <div className="math-label">{p.text}</div>
            </Html>
          );
        }
        return null;
      })}
    </group>
  );
}
