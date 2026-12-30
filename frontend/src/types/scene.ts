export type CoordMode = "3d_z_up" | "2d_xy";

export interface ViewOptions {
  textbook_dashed_hidden: boolean;
  solid_translucent: boolean;
  show_labels: boolean;
  show_measurements: boolean;
  show_axes: boolean;
  axes_dims: 2 | 3;
  projector_mode: boolean;
}

export interface ParameterSpec {
  id: string;
  object_id: string;
  key: string;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit: string;
}

export interface ExtraSegment {
  id: string;
  start_label: string;
  end_label: string;
  start: [number, number, number];
  end: [number, number, number];
  color: string;
  dashed: boolean;
}

export interface CrossSection {
  id: string;
  label: string;
  plane_points: string[];
  vertices: [number, number, number][];
  color: string;
}

export interface SolidObject {
  id: string;
  kind: "tetrahedron" | "pyramid" | "prism" | "cube" | "cuboid" | "cylinder" | "cone" | "sphere";
  name: string;
  vertices: Record<string, [number, number, number]>;
  edges: [string, string][];
  faces: string[][];
  edge_lengths: Record<string, number>;
  constrained_edges: string[];
  conflicting_edges: string[];
  constraints: Record<string, unknown>;
  extra_points: Record<string, [number, number, number]>;
  extra_segments: ExtraSegment[];
  cross_sections: CrossSection[];
  primitive_params: Record<string, number>;
  unit: string;
  color: string;
}

export interface GraphBounds {
  x_min: number;
  x_max: number;
  y_min: number;
  y_max: number;
  z_min: number;
  z_max: number;
}

export interface NotablePoint {
  label: string;
  kind: "vertex" | "extremum" | "root" | "intercept" | "point";
  coords: [number, number, number];
  color: string;
}

export interface GraphObject {
  id: string;
  kind: "axes" | "curve_2d" | "surface_3d" | "vector" | "point";
  expression: string;
  label: string;
  color: string;
  points: [number, number, number][];
  segments: [number, number, number][][];
  surface_grid: [number, number, number][][];
  bounds: GraphBounds;
  tick_step: { x: number; y: number; z: number };
  notable_points: NotablePoint[];
  vector_start: [number, number, number];
  vector_end: [number, number, number];
  dims: 2 | 3;
  params: Record<string, number>;
}

export interface PhysicsForce {
  name: string;
  magnitude: number;
  angle_deg: number;
  fx: number;
  fy: number;
  color: string;
}

export interface PhysicsObject {
  id: string;
  kind: "projectile" | "forces" | "wave" | "optics" | "electric_field";
  label: string;
  params: Record<string, number>;
  computed: Record<string, any>;
  playing: boolean;
  time: number;
  duration: number;
}

export interface CustomVisualPrimitive {
  kind: "sphere" | "box" | "cylinder" | "line" | "arrow" | "plane" | "label";
  position: [number, number, number];
  end?: [number, number, number] | null;
  size: [number, number, number];
  rotation: [number, number, number];
  radius: number;
  height: number;
  color: string;
  opacity: number;
  text: string;
  dashed: boolean;
}

export interface CustomVisualObject {
  id: string;
  label: string;
  primitives: CustomVisualPrimitive[];
}

export interface ToastEvent {
  id: string;
  level: "info" | "success" | "warning" | "error";
  text: string;
  timestamp: number;
}

export interface SceneState {
  revision: number;
  coord_mode: CoordMode;
  title: string;
  view: ViewOptions;
  solids: SolidObject[];
  graphs: GraphObject[];
  physics: PhysicsObject[];
  custom_visuals: CustomVisualObject[];
  parameters: ParameterSpec[];
  warnings: string[];
  can_undo: boolean;
  can_redo: boolean;
  model_backend: string;
}
