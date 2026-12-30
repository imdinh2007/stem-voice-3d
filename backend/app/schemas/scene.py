"""Declarative Scene Graph schemas shared by headless clients and the 3D viewer."""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

CoordMode = Literal["3d_z_up", "2d_xy"]
SolidKind = Literal[
    "tetrahedron",
    "pyramid",
    "prism",
    "cube",
    "cuboid",
    "cylinder",
    "cone",
    "sphere",
]
GraphKind = Literal["axes", "curve_2d", "surface_3d", "vector", "point"]
PhysicsKind = Literal["projectile", "forces", "wave", "optics", "electric_field"]
ToastLevel = Literal["info", "success", "warning", "error"]


class ViewOptions(BaseModel):
    textbook_dashed_hidden: bool = True
    solid_translucent: bool = True
    show_labels: bool = True
    show_measurements: bool = True
    show_axes: bool = False
    axes_dims: Literal[2, 3] = 3
    projector_mode: bool = False


class ParameterSpec(BaseModel):
    id: str
    object_id: str
    key: str
    label: str
    value: float
    min: float
    max: float
    step: float = 0.1
    unit: str = ""


class ExtraSegment(BaseModel):
    id: str
    start_label: str
    end_label: str
    start: list[float]
    end: list[float]
    color: str = "#f59e0b"
    dashed: bool = False


class CrossSection(BaseModel):
    id: str
    label: str
    plane_points: list[str] = Field(default_factory=list)
    vertices: list[list[float]] = Field(default_factory=list)
    color: str = "#ec4899"


class SolidObject(BaseModel):
    id: str
    kind: SolidKind
    name: str
    vertices: dict[str, list[float]] = Field(default_factory=dict)
    edges: list[tuple[str, str]] = Field(default_factory=list)
    faces: list[list[str]] = Field(default_factory=list)
    edge_lengths: dict[str, float] = Field(default_factory=dict)
    constrained_edges: list[str] = Field(default_factory=list)
    conflicting_edges: list[str] = Field(default_factory=list)
    constraints: dict[str, Any] = Field(default_factory=dict)
    extra_points: dict[str, list[float]] = Field(default_factory=dict)
    extra_segments: list[ExtraSegment] = Field(default_factory=list)
    cross_sections: list[CrossSection] = Field(default_factory=list)
    primitive_params: dict[str, float] = Field(default_factory=dict)
    unit: str = "cm"
    color: str = "#2563eb"


class GraphBounds(BaseModel):
    x_min: float = -5.0
    x_max: float = 5.0
    y_min: float = -5.0
    y_max: float = 5.0
    z_min: float = -5.0
    z_max: float = 5.0


class NotablePoint(BaseModel):
    label: str
    kind: Literal["vertex", "extremum", "root", "intercept", "point"] = "point"
    coords: list[float]
    color: str = "#ef4444"


class GraphObject(BaseModel):
    id: str
    kind: GraphKind
    expression: str = ""
    label: str = ""
    color: str = "#0ea5e9"
    # curve_2d: list of polyline segments, each segment is list of [x, y, z]
    # Or flat points for backward compatibility via `points`
    points: list[list[float]] = Field(default_factory=list)
    segments: list[list[list[float]]] = Field(default_factory=list)
    surface_grid: list[list[list[float]]] = Field(default_factory=list)
    bounds: GraphBounds = Field(default_factory=GraphBounds)
    tick_step: dict[str, float] = Field(default_factory=lambda: {"x": 1.0, "y": 1.0, "z": 1.0})
    notable_points: list[NotablePoint] = Field(default_factory=list)
    vector_start: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    vector_end: list[float] = Field(default_factory=lambda: [1.0, 1.0, 0.0])
    dims: Literal[2, 3] = 2
    params: dict[str, float] = Field(default_factory=dict)


class PhysicsObject(BaseModel):
    id: str
    kind: PhysicsKind
    label: str
    params: dict[str, float] = Field(default_factory=dict)
    computed: dict[str, Any] = Field(default_factory=dict)
    playing: bool = True
    time: float = 0.0
    duration: float = 4.0


class CustomVisualPrimitive(BaseModel):
    kind: Literal["sphere", "box", "cylinder", "line", "arrow", "plane", "label"]
    position: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    end: list[float] | None = None
    size: list[float] = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    rotation: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    radius: float = 0.5
    height: float = 1.0
    color: str = "#6366f1"
    opacity: float = 0.85
    text: str = ""
    dashed: bool = False


class CustomVisualObject(BaseModel):
    id: str
    label: str
    primitives: list[CustomVisualPrimitive] = Field(default_factory=list)


class ToastEvent(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    level: ToastLevel = "info"
    text: str
    timestamp: float = Field(default_factory=time.time)


class SceneState(BaseModel):
    revision: int = 0
    coord_mode: CoordMode = "3d_z_up"
    title: str = "STEM Voice 3D"
    view: ViewOptions = Field(default_factory=ViewOptions)
    solids: list[SolidObject] = Field(default_factory=list)
    graphs: list[GraphObject] = Field(default_factory=list)
    physics: list[PhysicsObject] = Field(default_factory=list)
    custom_visuals: list[CustomVisualObject] = Field(default_factory=list)
    parameters: list[ParameterSpec] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    can_undo: bool = False
    can_redo: bool = False
    model_backend: str = "local"
