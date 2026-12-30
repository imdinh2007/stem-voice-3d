"""Stateful SceneSession with undo/redo history and WebSocket broadcast hub."""

from __future__ import annotations

import asyncio
import copy
from typing import Any

from fastapi import WebSocket

from app.engine.custom_visual import build_custom_visual
from app.engine.geometry_solver import (
    add_element_to_solid,
    build_solid,
    extract_solid_parameters,
    update_solid,
)
from app.engine.graph_engine import (
    build_axes,
    extract_graph_parameters,
    plot_function_graph,
    rebuild_graph_with_param,
)
from app.engine.physics_engine import (
    build_physics_sim,
    extract_physics_parameters,
    update_physics_param,
)
from app.schemas.scene import (
    GraphObject,
    ParameterSpec,
    SceneState,
    ToastEvent,
    ViewOptions,
)
from app.schemas.tools import (
    AddCustomVisualCall,
    AddGeometryElementCall,
    AddVectorCall,
    ClearSceneCall,
    CreatePhysicsSimCall,
    CreateSolidCall,
    NoopCall,
    PlotFunctionCall,
    RedoCall,
    SetAxesCall,
    SetViewOptionsCall,
    ToolCall,
    UndoCall,
    UpdateParameterCall,
    UpdateSolidConstraintsCall,
)


class SceneSession:
    """Authoritative scene state store with undo/redo and live WS broadcasting."""

    def __init__(self, model_backend: str = "local", max_history: int = 50) -> None:
        self.state = SceneState(model_backend=model_backend)
        self.max_history = max_history
        self._undo_stack: list[SceneState] = []
        self._redo_stack: list[SceneState] = []
        self._subscribers: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    def _snapshot(self) -> SceneState:
        snap = self.state.model_copy(deep=True)
        return snap

    def _push_undo(self) -> None:
        self._undo_stack.append(self._snapshot())
        if len(self._undo_stack) > self.max_history:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def _refresh_derived(self) -> None:
        params: list[ParameterSpec] = []
        for s in self.state.solids:
            params.extend(extract_solid_parameters(s))
        for g in self.state.graphs:
            params.extend(extract_graph_parameters(g))
        for p in self.state.physics:
            params.extend(extract_physics_parameters(p))
        self.state.parameters = params
        self.state.can_undo = len(self._undo_stack) > 0
        self.state.can_redo = len(self._redo_stack) > 0
        self.state.revision += 1

    def _ensure_axes_object(self, dims: int = 3) -> None:
        existing = next((g for g in self.state.graphs if g.kind == "axes"), None)
        if existing is None:
            self.state.graphs.insert(0, build_axes(dims=2 if dims == 2 else 3))

    def _sync_axes_bounds_to_graphs(self) -> None:
        curves = [g for g in self.state.graphs if g.kind in ("curve_2d", "surface_3d")]
        if not curves:
            return
        x_min = min(g.bounds.x_min for g in curves)
        x_max = max(g.bounds.x_max for g in curves)
        y_min = min(g.bounds.y_min for g in curves)
        y_max = max(g.bounds.y_max for g in curves)
        z_min = min(g.bounds.z_min for g in curves)
        z_max = max(g.bounds.z_max for g in curves)
        has_3d = any(g.kind == "surface_3d" for g in curves)
        dims = 3 if has_3d else 2
        axes = build_axes(dims=dims, x_min=x_min, x_max=x_max, y_min=y_min, y_max=y_max, z_min=z_min, z_max=z_max)
        # Replace existing axes
        self.state.graphs = [g for g in self.state.graphs if g.kind != "axes"]
        self.state.graphs.insert(0, axes)
        self.state.view.show_axes = True
        self.state.view.axes_dims = dims

    async def subscribe(self, ws: WebSocket) -> None:
        self._subscribers.add(ws)
        await ws.send_json({"type": "scene_update", "scene": self.state.model_dump()})

    def unsubscribe(self, ws: WebSocket) -> None:
        self._subscribers.discard(ws)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        if not self._subscribers:
            return
        dead: list[WebSocket] = []
        for ws in list(self._subscribers):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._subscribers.discard(ws)

    async def broadcast_state(self, toasts: list[ToastEvent] | None = None) -> None:
        await self.broadcast(
            {
                "type": "scene_update",
                "scene": self.state.model_dump(),
                "toasts": [t.model_dump() for t in (toasts or [])],
            }
        )

    async def apply_tools(self, calls: list[ToolCall]) -> list[ToastEvent]:
        if not calls:
            return []
        async with self._lock:
            toasts: list[ToastEvent] = []
            mutated = False
            for call in calls:
                if isinstance(call, NoopCall):
                    continue
                if isinstance(call, UndoCall):
                    t = self._apply_undo()
                    toasts.append(t)
                    mutated = True
                    continue
                if isinstance(call, RedoCall):
                    t = self._apply_redo()
                    toasts.append(t)
                    mutated = True
                    continue

                if not mutated:
                    # Only push undo once per batch of real mutations
                    self._push_undo()
                mutated = True
                batch_toasts = self._apply_single(call)
                toasts.extend(batch_toasts)

            if mutated:
                self._refresh_derived()
                await self.broadcast_state(toasts)
            return toasts

    def _apply_undo(self) -> ToastEvent:
        if not self._undo_stack:
            return ToastEvent(level="info", text="Không có thao tác để hoàn tác")
        self._redo_stack.append(self._snapshot())
        self.state = self._undo_stack.pop()
        return ToastEvent(level="info", text="↶ Đã hoàn tác")

    def _apply_redo(self) -> ToastEvent:
        if not self._redo_stack:
            return ToastEvent(level="info", text="Không có thao tác để làm lại")
        self._undo_stack.append(self._snapshot())
        self.state = self._redo_stack.pop()
        return ToastEvent(level="info", text="↷ Đã làm lại")

    def _apply_single(self, call: ToolCall) -> list[ToastEvent]:
        toasts: list[ToastEvent] = []

        if isinstance(call, ClearSceneCall):
            self.state.solids.clear()
            self.state.graphs.clear()
            self.state.physics.clear()
            self.state.custom_visuals.clear()
            self.state.warnings.clear()
            self.state.title = "STEM Voice 3D"
            self.state.coord_mode = "3d_z_up"
            self.state.view.show_axes = False
            toasts.append(ToastEvent(level="info", text="Đã xóa bảng"))
            return toasts

        if isinstance(call, CreateSolidCall):
            a = call.arguments
            cons = {
                "edge_lengths": dict(a.edge_lengths),
                "height": a.height,
                "perpendicular": a.perpendicular,
                "base_shape": a.base_shape,
                "radius": a.radius,
            }
            solid, s_toasts, warnings = build_solid(
                kind=a.kind,
                name=a.name,
                vertices=a.vertices,
                constraints=cons,
                unit=a.unit,
            )
            if a.replace:
                self.state.solids = [solid]
                self.state.graphs.clear()
                self.state.physics.clear()
                self.state.view.show_axes = False
            else:
                self.state.solids.append(solid)
            self.state.coord_mode = "3d_z_up"
            self.state.title = f"Hình khối: {solid.name}"
            self.state.warnings = warnings
            desc_edges = ", ".join(f"{k}={v:g}{a.unit}" for k, v in a.edge_lengths.items())
            summary = f"✓ {solid.name}" + (f" ({desc_edges})" if desc_edges else "")
            toasts.append(ToastEvent(level="success", text=summary))
            toasts.extend(s_toasts)
            return toasts

        if isinstance(call, UpdateSolidConstraintsCall):
            a = call.arguments
            target = self._find_solid(a.object_id)
            if target is None:
                # Auto-create a default pyramid if none exists yet
                solid, s_toasts, warnings = build_solid(
                    kind="pyramid",
                    constraints={
                        "edge_lengths": dict(a.edge_lengths),
                        "height": a.height,
                        "perpendicular": a.perpendicular,
                        "base_shape": a.base_shape,
                        "radius": a.radius,
                    },
                )
                self.state.solids = [solid]
                self.state.warnings = warnings
                toasts.append(ToastEvent(level="success", text=f"✓ Đã dựng {solid.name}"))
                toasts.extend(s_toasts)
                return toasts
            updated, s_toasts, warnings = update_solid(
                target,
                edge_lengths=a.edge_lengths,
                height=a.height,
                perpendicular=a.perpendicular,
                base_shape=a.base_shape,
                radius=a.radius,
            )
            self.state.solids = [updated if s.id == target.id else s for s in self.state.solids]
            self.state.warnings = warnings
            parts = [f"{k}={v:g}" for k, v in a.edge_lengths.items()]
            if a.height is not None:
                parts.append(f"h={a.height:g}")
            if a.perpendicular:
                parts.append(f"{a.perpendicular}⊥đáy")
            if a.radius is not None:
                parts.append(f"R={a.radius:g}")
            toasts.append(ToastEvent(level="success", text=f"✓ Cập nhật {', '.join(parts) or updated.name}"))
            toasts.extend(s_toasts)
            return toasts

        if isinstance(call, AddGeometryElementCall):
            a = call.arguments
            target = self._find_solid(a.object_id)
            if target is None:
                toasts.append(ToastEvent(level="warning", text="Chưa có hình khối nào trên bảng."))
                return toasts
            updated, toast = add_element_to_solid(
                target,
                element_type=a.element_type,
                points=a.points,
                label=a.label,
                ratio=a.ratio,
                dashed=a.dashed,
                color=a.color,
            )
            self.state.solids = [updated if s.id == target.id else s for s in self.state.solids]
            toasts.append(toast)
            return toasts

        if isinstance(call, SetAxesCall):
            a = call.arguments
            if a.replace:
                self.state.solids.clear()
                self.state.physics.clear()
                self.state.graphs = []
            self.state.view.show_axes = a.visible
            self.state.view.axes_dims = a.dims
            axes = build_axes(
                dims=a.dims,
                x_min=a.x_min,
                x_max=a.x_max,
                y_min=a.y_min,
                y_max=a.y_max,
                z_min=a.z_min,
                z_max=a.z_max,
            )
            self.state.graphs = [g for g in self.state.graphs if g.kind != "axes"]
            if a.visible:
                self.state.graphs.insert(0, axes)
            self.state.coord_mode = "2d_xy" if a.dims == 2 else "3d_z_up"
            self.state.title = f"Hệ trục {'Oxy' if a.dims == 2 else 'Oxyz'}"
            toasts.append(ToastEvent(level="success", text=f"✓ Đã {'vẽ' if a.visible else 'ẩn'} trục {'Oxy' if a.dims == 2 else 'Oxyz'}"))
            return toasts

        if isinstance(call, PlotFunctionCall):
            a = call.arguments
            try:
                existing_curves = [g for g in self.state.graphs if g.kind in ("curve_2d", "surface_3d")]
                graph, toast = plot_function_graph(
                    expression=a.expression,
                    kind=a.kind,
                    label=a.label,
                    color=a.color,
                    x_min=a.x_min,
                    x_max=a.x_max,
                    y_min=a.y_min,
                    y_max=a.y_max,
                    color_index=len(existing_curves),
                )
            except Exception as exc:
                toasts.append(ToastEvent(level="warning", text=f"Không thể vẽ hàm số: {exc}"))
                return toasts
            if a.replace:
                self.state.solids.clear()
                self.state.physics.clear()
                self.state.graphs = [graph]
            else:
                # Clear solids/physics when switching from pure solid geometry to 2D graph
                if graph.kind == "curve_2d" and (self.state.solids or self.state.physics):
                    self.state.solids.clear()
                    self.state.physics.clear()
                    self.state.graphs = [graph]
                else:
                    self.state.graphs.append(graph)
            self.state.coord_mode = "2d_xy" if graph.kind == "curve_2d" else "3d_z_up"
            self.state.title = f"Đồ thị: {graph.label}"
            self.state.warnings.clear()
            self._sync_axes_bounds_to_graphs()
            toasts.append(toast)
            return toasts

        if isinstance(call, AddVectorCall):
            a = call.arguments
            dims: Any = 3 if (len(a.start) >= 3 and a.start[2] != 0) or (len(a.end) >= 3 and a.end[2] != 0) else self.state.view.axes_dims
            start = (a.start + [0.0, 0.0, 0.0])[:3]
            end = (a.end + [0.0, 0.0, 0.0])[:3]
            self._ensure_axes_object(dims=dims)
            self.state.view.show_axes = True
            self.state.graphs.append(
                GraphObject(
                    id=f"vec_{len(self.state.graphs)}",
                    kind="vector",
                    label=f"v⃗ {a.name}({end[0]:g}, {end[1]:g}" + (f", {end[2]:g})" if dims == 3 else ")"),
                    color=a.color,
                    vector_start=start,
                    vector_end=end,
                    dims=dims,
                )
            )
            toasts.append(ToastEvent(level="success", text=f"✓ Đã vẽ vectơ {a.name}"))
            return toasts

        if isinstance(call, CreatePhysicsSimCall):
            a = call.arguments
            sim, toast = build_physics_sim(
                kind=a.kind,
                label=a.label,
                params=a.params,
                forces=a.forces,
                charges=a.charges,
            )
            if a.replace:
                self.state.solids.clear()
                self.state.graphs.clear()
                self.state.physics = [sim]
                self.state.view.show_axes = False
            else:
                self.state.physics.append(sim)
            self.state.coord_mode = "3d_z_up" if a.kind == "electric_field" else "2d_xy"
            self.state.title = sim.label
            self.state.warnings.clear()
            toasts.append(toast)
            return toasts

        if isinstance(call, UpdateParameterCall):
            a = call.arguments
            toast = self._apply_parameter_mutation(parameter_id=a.parameter_id, key=a.key, value=a.value)
            toasts.append(toast)
            return toasts

        if isinstance(call, SetViewOptionsCall):
            a = call.arguments
            updates = a.model_dump(exclude_none=True)
            for k, v in updates.items():
                setattr(self.state.view, k, v)
            toasts.append(ToastEvent(level="info", text="Đã cập nhật chế độ hiển thị"))
            return toasts

        if isinstance(call, AddCustomVisualCall):
            a = call.arguments
            cv, toast = build_custom_visual(a.label, a.primitives)
            if a.replace:
                self.state.custom_visuals = [cv]
            else:
                self.state.custom_visuals.append(cv)
            toasts.append(toast)
            return toasts

        return toasts

    def _find_solid(self, object_id: str | None) -> Any:
        if not self.state.solids:
            return None
        if object_id:
            for s in self.state.solids:
                if s.id == object_id:
                    return s
        return self.state.solids[-1]

    def _apply_parameter_mutation(
        self,
        parameter_id: str | None = None,
        key: str | None = None,
        value: float = 0.0,
    ) -> ToastEvent:
        spec = None
        if parameter_id:
            spec = next((p for p in self.state.parameters if p.id == parameter_id), None)
        if spec is None and key:
            spec = next((p for p in self.state.parameters if p.key == key or p.key.endswith(key)), None)
        if spec is None:
            return ToastEvent(level="warning", text="Không tìm thấy tham số tương ứng.")

        # Solid parameter
        solid = next((s for s in self.state.solids if s.id == spec.object_id), None)
        if solid is not None:
            if spec.key.startswith("edge:"):
                edge_lbl = spec.key.split(":", 1)[1]
                updated, s_toasts, warnings = update_solid(solid, edge_lengths={edge_lbl: value})
            elif spec.key == "height":
                updated, s_toasts, warnings = update_solid(solid, height=value)
            elif spec.key == "radius":
                updated, s_toasts, warnings = update_solid(solid, radius=value)
            else:
                return ToastEvent(level="info", text="Tham số chưa hỗ trợ.")
            self.state.solids = [updated if s.id == solid.id else s for s in self.state.solids]
            self.state.warnings = warnings
            if warnings:
                return ToastEvent(level="warning", text=warnings[0])
            return ToastEvent(level="success", text=f"✓ {spec.label} = {value:g}{spec.unit}")

        # Graph parameter
        graph = next((g for g in self.state.graphs if g.id == spec.object_id), None)
        if graph is not None:
            rebuilt, toast = rebuild_graph_with_param(graph, spec.key, value)
            self.state.graphs = [rebuilt if g.id == graph.id else g for g in self.state.graphs]
            self._sync_axes_bounds_to_graphs()
            return toast

        # Physics parameter
        phys = next((p for p in self.state.physics if p.id == spec.object_id), None)
        if phys is not None:
            rebuilt, toast = update_physics_param(phys, spec.key, value)
            self.state.physics = [rebuilt if p.id == phys.id else p for p in self.state.physics]
            return toast

        return ToastEvent(level="warning", text="Đối tượng không còn trên bảng.")

    async def set_parameter(self, parameter_id: str, value: float) -> tuple[SceneState, list[ToastEvent]]:
        async with self._lock:
            toast = self._apply_parameter_mutation(parameter_id=parameter_id, value=value)
            self._refresh_derived()
            await self.broadcast_state([toast])
            return self.state, [toast]

    async def update_view(self, updates: dict[str, Any]) -> SceneState:
        async with self._lock:
            valid_fields = set(ViewOptions.model_fields.keys())
            for k, v in updates.items():
                if k in valid_fields and v is not None:
                    setattr(self.state.view, k, v)
            self._refresh_derived()
            await self.broadcast_state()
            return self.state

    async def undo(self) -> tuple[SceneState, list[ToastEvent]]:
        async with self._lock:
            toast = self._apply_undo()
            self._refresh_derived()
            await self.broadcast_state([toast])
            return self.state, [toast]

    async def redo(self) -> tuple[SceneState, list[ToastEvent]]:
        async with self._lock:
            toast = self._apply_redo()
            self._refresh_derived()
            await self.broadcast_state([toast])
            return self.state, [toast]

    async def clear(self) -> tuple[SceneState, list[ToastEvent]]:
        return self.state, await self.apply_tools([ClearSceneCall()])
