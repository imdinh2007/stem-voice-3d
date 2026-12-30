"""Structured ToolCall schema and OpenAI-compatible tool definitions for MiniCPM-o-5_5."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field

from app.schemas.scene import CustomVisualPrimitive, PhysicsKind, SolidKind


class CreateSolidArgs(BaseModel):
    kind: SolidKind
    name: str | None = None
    vertices: list[str] | None = None
    base_shape: Literal["square", "rectangle", "equilateral", "right_triangle", "regular"] | None = None
    edge_lengths: dict[str, float] = Field(default_factory=dict)
    height: float | None = None
    perpendicular: str | None = None  # e.g. "SA", "SO", "SH"
    radius: float | None = None
    unit: str = "cm"
    replace: bool = True


class UpdateSolidConstraintsArgs(BaseModel):
    object_id: str | None = None
    edge_lengths: dict[str, float] = Field(default_factory=dict)
    height: float | None = None
    perpendicular: str | None = None
    base_shape: Literal["square", "rectangle", "equilateral", "right_triangle", "regular"] | None = None
    radius: float | None = None


class AddGeometryElementArgs(BaseModel):
    object_id: str | None = None
    element_type: Literal["midpoint", "ratio_point", "segment", "cross_section"]
    label: str | None = None
    points: list[str] = Field(default_factory=list)  # e.g. ["S", "C"] or ["M", "N", "P"]
    ratio: float = 0.5  # for ratio_point: P = (1-ratio)*A + ratio*B
    dashed: bool = False
    color: str | None = None


class SetAxesArgs(BaseModel):
    dims: Literal[2, 3] = 3
    visible: bool = True
    x_min: float = -5.0
    x_max: float = 5.0
    y_min: float = -5.0
    y_max: float = 5.0
    z_min: float = -5.0
    z_max: float = 5.0
    replace: bool = False


class PlotFunctionArgs(BaseModel):
    expression: str  # e.g. "2*x^2 + 4*x + 6" or "x^2 - y^2"
    kind: Literal["curve_2d", "surface_3d"] | None = None
    label: str | None = None
    color: str | None = None
    x_min: float | None = None
    x_max: float | None = None
    y_min: float | None = None
    y_max: float | None = None
    replace: bool = False


class AddVectorArgs(BaseModel):
    name: str = "u"
    start: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    end: list[float]
    color: str = "#8b5cf6"


class CreatePhysicsSimArgs(BaseModel):
    kind: PhysicsKind
    label: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    forces: list[dict[str, Any]] | None = None
    charges: list[dict[str, Any]] | None = None
    replace: bool = True


class UpdateParameterArgs(BaseModel):
    parameter_id: str | None = None
    key: str | None = None
    value: float


class SetViewOptionsArgs(BaseModel):
    textbook_dashed_hidden: bool | None = None
    solid_translucent: bool | None = None
    show_labels: bool | None = None
    show_measurements: bool | None = None
    show_axes: bool | None = None
    axes_dims: Literal[2, 3] | None = None
    projector_mode: bool | None = None


class AddCustomVisualArgs(BaseModel):
    label: str
    primitives: list[CustomVisualPrimitive] = Field(default_factory=list)
    replace: bool = False


class EmptyArgs(BaseModel):
    pass


class NoopArgs(BaseModel):
    reason: str = "chatter"


class CreateSolidCall(BaseModel):
    name: Literal["create_solid"] = "create_solid"
    arguments: CreateSolidArgs


class UpdateSolidConstraintsCall(BaseModel):
    name: Literal["update_solid_constraints"] = "update_solid_constraints"
    arguments: UpdateSolidConstraintsArgs


class AddGeometryElementCall(BaseModel):
    name: Literal["add_geometry_element"] = "add_geometry_element"
    arguments: AddGeometryElementArgs


class SetAxesCall(BaseModel):
    name: Literal["set_axes"] = "set_axes"
    arguments: SetAxesArgs


class PlotFunctionCall(BaseModel):
    name: Literal["plot_function"] = "plot_function"
    arguments: PlotFunctionArgs


class AddVectorCall(BaseModel):
    name: Literal["add_vector"] = "add_vector"
    arguments: AddVectorArgs


class CreatePhysicsSimCall(BaseModel):
    name: Literal["create_physics_sim"] = "create_physics_sim"
    arguments: CreatePhysicsSimArgs


class UpdateParameterCall(BaseModel):
    name: Literal["update_parameter"] = "update_parameter"
    arguments: UpdateParameterArgs


class SetViewOptionsCall(BaseModel):
    name: Literal["set_view_options"] = "set_view_options"
    arguments: SetViewOptionsArgs


class AddCustomVisualCall(BaseModel):
    name: Literal["add_custom_visual"] = "add_custom_visual"
    arguments: AddCustomVisualArgs


class UndoCall(BaseModel):
    name: Literal["undo"] = "undo"
    arguments: EmptyArgs = Field(default_factory=EmptyArgs)


class RedoCall(BaseModel):
    name: Literal["redo"] = "redo"
    arguments: EmptyArgs = Field(default_factory=EmptyArgs)


class ClearSceneCall(BaseModel):
    name: Literal["clear_scene"] = "clear_scene"
    arguments: EmptyArgs = Field(default_factory=EmptyArgs)


class NoopCall(BaseModel):
    name: Literal["noop"] = "noop"
    arguments: NoopArgs = Field(default_factory=NoopArgs)


ToolCall = Annotated[
    Union[
        CreateSolidCall,
        UpdateSolidConstraintsCall,
        AddGeometryElementCall,
        SetAxesCall,
        PlotFunctionCall,
        AddVectorCall,
        CreatePhysicsSimCall,
        UpdateParameterCall,
        SetViewOptionsCall,
        AddCustomVisualCall,
        UndoCall,
        RedoCall,
        ClearSceneCall,
        NoopCall,
    ],
    Field(discriminator="name"),
]


def parse_tool_call(name: str, arguments: dict[str, Any] | None = None) -> ToolCall:
    """Validate and construct a typed ToolCall from a name and raw dict."""
    args = arguments or {}
    mapping: dict[str, Any] = {
        "create_solid": CreateSolidCall,
        "update_solid_constraints": UpdateSolidConstraintsCall,
        "add_geometry_element": AddGeometryElementCall,
        "set_axes": SetAxesCall,
        "plot_function": PlotFunctionCall,
        "add_vector": AddVectorCall,
        "create_physics_sim": CreatePhysicsSimCall,
        "update_parameter": UpdateParameterCall,
        "set_view_options": SetViewOptionsCall,
        "add_custom_visual": AddCustomVisualCall,
        "undo": UndoCall,
        "redo": RedoCall,
        "clear_scene": ClearSceneCall,
        "noop": NoopCall,
    }
    cls = mapping.get(name)
    if cls is None:
        return NoopCall(arguments=NoopArgs(reason=f"unknown_tool:{name}"))
    return cls(name=name, arguments=args)


def _fn(name: str, description: str, model_cls: type[BaseModel]) -> dict[str, Any]:
    schema = model_cls.model_json_schema()
    schema.pop("title", None)
    return {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": schema,
        "function": {
            "name": name,
            "description": description,
            "parameters": schema,
        },
    }


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    _fn(
        "create_solid",
        "Create a 3D geometric solid (tetrahedron, pyramid, prism, cube, cuboid, cylinder, cone, sphere) with optional edge lengths, base shape, height, and perpendicularity constraints.",
        CreateSolidArgs,
    ),
    _fn(
        "update_solid_constraints",
        "Modify constraints (edge lengths, height, perpendicularity, base shape, radius) on the current 3D solid without recreating the whole scene.",
        UpdateSolidConstraintsArgs,
    ),
    _fn(
        "add_geometry_element",
        "Add a midpoint, ratio point, extra segment, or plane cross-section (thiết diện) onto the current 3D solid.",
        AddGeometryElementArgs,
    ),
    _fn(
        "set_axes",
        "Show or configure 2D (Oxy) or 3D (Oxyz) coordinate axes.",
        SetAxesArgs,
    ),
    _fn(
        "plot_function",
        "Plot a 2D curve y=f(x) or 3D surface z=f(x,y) with automatic framing and tick scaling.",
        PlotFunctionArgs,
    ),
    _fn(
        "add_vector",
        "Add a labeled 2D or 3D vector arrow on the coordinate system.",
        AddVectorArgs,
    ),
    _fn(
        "create_physics_sim",
        "Create an interactive physics simulation: projectile, forces, wave, optics, or electric_field.",
        CreatePhysicsSimArgs,
    ),
    _fn(
        "update_parameter",
        "Update an active parameter slider value by parameter_id or key.",
        UpdateParameterArgs,
    ),
    _fn(
        "set_view_options",
        "Toggle display options such as textbook dashed hidden edges (nét đứt), translucent solids, labels, measurements, axes, or clean projector mode.",
        SetViewOptionsArgs,
    ),
    _fn(
        "add_custom_visual",
        "Escape hatch: draw declarative 3D primitives (sphere, box, cylinder, line, arrow, plane, label) when built-in math/physics tools do not cover the request.",
        AddCustomVisualArgs,
    ),
    _fn("undo", "Undo the last scene change.", EmptyArgs),
    _fn("redo", "Redo the last undone scene change.", EmptyArgs),
    _fn("clear_scene", "Clear all objects from the classroom board.", EmptyArgs),
    _fn(
        "noop",
        "Ignore casual classroom chatter or speech with no drawing/simulation intent.",
        NoopArgs,
    ),
]
