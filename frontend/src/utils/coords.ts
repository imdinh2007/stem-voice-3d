import type { CoordMode } from "../types/scene";

/**
 * Convert math coordinates into Three.js right-handed Y-up coordinates:
 * - In `3d_z_up`: math (x, y, z) -> Three.js (x, z, -y) so +Z points UP like Vietnamese textbooks
 * - In `2d_xy`:   math (x, y, z) -> Three.js (x, y, z) so XY faces the camera directly
 */
export function toThree(pt: [number, number, number] | number[], mode: CoordMode): [number, number, number] {
  const x = pt[0] ?? 0;
  const y = pt[1] ?? 0;
  const z = pt[2] ?? 0;
  if (mode === "2d_xy") {
    return [x, y, z];
  }
  return [x, z, -y];
}

export function formatNum(n: number): string {
  if (Math.abs(n) < 1e-6) return "0";
  const rounded = Math.round(n * 100) / 100;
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(rounded % 1 === 0 ? 0 : 1);
}
