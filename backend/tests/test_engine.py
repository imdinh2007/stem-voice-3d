"""Unit and integration tests for STEM Voice 3D backend."""

from __future__ import annotations

import math
import numpy as np
from fastapi.testclient import TestClient

from app.engine.geometry_solver import add_element_to_solid, build_solid, update_solid
from app.engine.graph_engine import plot_function_graph, safe_parse_math
from app.engine.physics_engine import build_physics_sim
from app.llm.local_parser import parse_local_stem
from app.main import app
from app.schemas.scene import SceneState


def test_tetrahedron_s_abcd_auto_promotes_to_pyramid_with_exact_edges() -> None:
    solid, toasts, warnings = build_solid(
        kind="tetrahedron",
        name="S.ABCD",
        vertices=["S", "A", "B", "C", "D"],
        constraints={"edge_lengths": {"SA": 6.0, "SB": 2.0}},
    )
    assert solid.kind == "pyramid"
    assert len(solid.vertices) == 5
    assert any("S.ABCD" in t.text for t in toasts)
    assert not warnings
    sa = np.linalg.norm(np.array(solid.vertices["S"]) - np.array(solid.vertices["A"]))
    sb = np.linalg.norm(np.array(solid.vertices["S"]) - np.array(solid.vertices["B"]))
    assert abs(sa - 6.0) < 0.05
    assert abs(sb - 2.0) < 0.05


def test_outward_face_winding_on_pyramid() -> None:
    solid, _, _ = build_solid(
        kind="pyramid",
        vertices=["S", "A", "B", "C", "D"],
        constraints={"base_shape": "square", "edge_lengths": {"AB": 4.0}, "perpendicular": "SA", "height": 5.0},
    )
    pts = np.array(list(solid.vertices.values()))
    centroid = pts.mean(axis=0)
    for face in solid.faces:
        p0, p1, p2 = [np.array(solid.vertices[v]) for v in face[:3]]
        n = np.cross(p1 - p0, p2 - p0)
        fc = np.mean([solid.vertices[v] for v in face], axis=0)
        assert np.dot(n, fc - centroid) > 0


def test_impossible_constraints_emit_warning() -> None:
    solid, toasts, warnings = build_solid(
        kind="tetrahedron",
        constraints={"edge_lengths": {"SA": 1.0, "SB": 1.0, "AB": 10.0}},
    )
    assert warnings
    assert solid.conflicting_edges
    assert any(t.level == "warning" for t in toasts)


def test_midpoint_and_cross_section() -> None:
    solid, _, _ = build_solid(
        kind="pyramid",
        vertices=["S", "A", "B", "C", "D"],
        constraints={"base_shape": "square", "edge_lengths": {"AB": 4.0}, "height": 5.0},
    )
    solid, _ = add_element_to_solid(solid, "midpoint", ["S", "B"], label="M")
    solid, _ = add_element_to_solid(solid, "midpoint", ["S", "C"], label="N")
    solid, _ = add_element_to_solid(solid, "midpoint", ["S", "D"], label="P")
    assert "M" in solid.extra_points
    solid, _ = add_element_to_solid(solid, "cross_section", ["M", "N", "P"])
    assert len(solid.cross_sections) == 1
    assert len(solid.cross_sections[0].vertices) >= 3


def test_quadratic_graph_vertex_and_auto_tick_scaling() -> None:
    graph, toast = plot_function_graph("y = 2x^2 + 4x + 6")
    assert graph.kind == "curve_2d"
    assert toast.level == "success"
    vertices = [p for p in graph.notable_points if p.kind == "vertex"]
    assert len(vertices) == 1
    vx, vy, _ = vertices[0].coords
    assert abs(vx - (-1.0)) < 1e-3
    assert abs(vy - 4.0) < 1e-3
    assert graph.tick_step["x"] > 0
    assert graph.tick_step["y"] > 0


def test_safe_math_rejects_dunder() -> None:
    try:
        safe_parse_math("__import__('os').system('ls')")
        assert False, "Should have raised ValueError"
    except ValueError:
        pass


def test_physics_solvers() -> None:
    proj, _ = build_physics_sim("projectile", params={"v0": 20.0, "angle_deg": 45.0, "h0": 0.0, "g": 9.81})
    expected_range = (20.0 ** 2) / 9.81
    assert abs(proj.computed["range"] - expected_range) < 0.2

    forces, _ = build_physics_sim(
        "forces",
        forces=[
            {"name": "F1", "magnitude": 3.0, "angle_deg": 0.0},
            {"name": "F2", "magnitude": 4.0, "angle_deg": 90.0},
        ],
    )
    assert abs(forces.computed["resultant"]["magnitude"] - 5.0) < 1e-2

    optics, _ = build_physics_sim("optics", params={"focal_length": 10.0, "object_distance": 20.0, "object_height": 5.0})
    assert abs(optics.computed["image_distance"] - 20.0) < 1e-2
    assert optics.computed["is_real"] is True

    ef, _ = build_physics_sim("electric_field")
    assert len(ef.computed["arrows"]) > 10


def test_vietnamese_parser_and_ambient_chatter_filter() -> None:
    empty = SceneState()
    calls = parse_local_stem("Cho hình tứ diện S.ABCD với độ dài cạnh SA = 6 cm, SB = 2 cm", empty)
    assert calls[0].name == "create_solid"
    assert calls[0].arguments.edge_lengths["SA"] == 6.0
    assert calls[0].arguments.edge_lengths["SB"] == 2.0

    calls_axes = parse_local_stem("vẽ trục x, y, z", empty)
    assert calls_axes[0].name == "set_axes"
    assert calls_axes[0].arguments.dims == 3

    calls_graph = parse_local_stem("vẽ đường thẳng y = 2x^2 + 4x + 6", empty)
    assert calls_graph[0].name == "plot_function"

    chatter = parse_local_stem("Các em mở sách giáo khoa trang 12 ra nhé", empty, ambient_mode=True)
    assert chatter[0].name == "noop"


def test_fastapi_rest_and_websocket_flow() -> None:
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200

    with client.websocket_connect("/ws/scene") as ws:
        init_msg = ws.receive_json()
        assert init_msg["type"] == "scene_update"

        res = client.post(
            "/api/command",
            json={"text": "Cho hình tứ diện S.ABCD với độ dài cạnh SA = 6 cm, SB = 2 cm"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["scene"]["solids"][0]["kind"] == "pyramid"

        ws_msg = ws.receive_json()
        assert ws_msg["type"] == "scene_update"
        assert ws_msg["scene"]["solids"][0]["name"] == "S.ABCD"

        # Undo restores previous empty board
        undo_res = client.post("/api/undo")
        assert undo_res.status_code == 200
        assert undo_res.json()["scene"]["solids"] == []
