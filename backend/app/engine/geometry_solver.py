"""Progressive exact 3D geometry constraint solver using SciPy least_squares.

Supports:
- Polyhedra: tetrahedron, pyramid, prism, cube, cuboid
- Curved primitives: cylinder, cone, sphere
- Progressive edge-length constraints, base shapes, perpendicularity (SA ⊥ đáy, SO ⊥ đáy), height
- Phrasing-slip promotion (e.g. "tứ diện S.ABCD" -> 5-vertex pyramid S.ABCD)
- Impossible-constraint detection & warning reporting
- Guaranteed outward face winding for camera-aware dashed hidden edges (nét đứt)
- Derived points (midpoints, ratios), extra segments, and plane cross-sections (thiết diện)
"""

from __future__ import annotations

import math
import uuid
from typing import Any

import numpy as np
from scipy.optimize import least_squares

from app.schemas.scene import (
    CrossSection,
    ExtraSegment,
    ParameterSpec,
    SolidKind,
    SolidObject,
    ToastEvent,
)

TOLERANCE_CONFLICT = 0.05


def _canonical_edge_key(u: str, v: str, vertex_set: set[str] | None = None) -> tuple[str, str]:
    """Normalize an undirected edge pair consistently."""
    a, b = sorted((u, v))
    return a, b


def _split_edge_label(label: str, valid_vertices: list[str]) -> tuple[str, str] | None:
    """Split an edge label like 'SA', 'A\'B\'', 'AB' into two known vertex labels."""
    clean = label.strip().replace("-", "").replace("_", "")
    # Longest labels first to support primed names like A', B'
    sorted_v = sorted(valid_vertices, key=len, reverse=True)
    for u in sorted_v:
        if clean.startswith(u):
            rem = clean[len(u) :]
            if rem in valid_vertices and rem != u:
                return u, rem
    # Case-insensitive fallback
    upper_map = {v.upper(): v for v in valid_vertices}
    clean_u = clean.upper()
    for u_key in sorted(upper_map.keys(), key=len, reverse=True):
        if clean_u.startswith(u_key):
            rem = clean_u[len(u_key) :]
            if rem in upper_map and rem != u_key:
                return upper_map[u_key], upper_map[rem]
    return None


def _default_topology(
    kind: SolidKind,
    requested_vertices: list[str] | None = None,
    requested_name: str | None = None,
) -> tuple[SolidKind, str, list[str], list[tuple[str, str]], list[list[str]], list[str], list[ToastEvent]]:
    """Return canonical topology and emit a toast if phrasing slip was auto-corrected."""
    toasts: list[ToastEvent] = []
    # Auto-promote tetrahedron with 5 vertices (e.g. S.ABCD) to square pyramid
    if kind == "tetrahedron":
        has_5_verts = requested_vertices and len(requested_vertices) == 5
        has_5_in_name = bool(
            requested_name and any(tok in requested_name.upper().replace(".", "") for tok in ("SABCD", "ABCD"))
            and len(requested_name.replace(".", "").replace(" ", "")) >= 5
        )
        if has_5_verts or has_5_in_name:
            kind = "pyramid"
            toasts.append(
                ToastEvent(
                    level="info",
                    text="Đã hiểu là hình chóp tứ giác S.ABCD (5 đỉnh) thay vì tứ diện 4 đỉnh",
                )
            )

    if kind == "tetrahedron":
        verts = requested_vertices if requested_vertices and len(requested_vertices) == 4 else ["S", "A", "B", "C"]
        s, a, b, c = verts
        name = requested_name or f"{s}.{a}{b}{c}"
        base = [a, b, c]
        edges = [(a, b), (b, c), (c, a), (s, a), (s, b), (s, c)]
        faces = [
            [a, c, b],  # bottom (will be enforced outward anyway)
            [s, a, b],
            [s, b, c],
            [s, c, a],
        ]
        return kind, name, verts, edges, faces, base, toasts

    if kind == "pyramid":
        verts = (
            requested_vertices
            if requested_vertices and len(requested_vertices) >= 4
            else ["S", "A", "B", "C", "D"]
        )
        s = verts[0]
        base = verts[1:]
        n = len(base)
        edges = [(base[i], base[(i + 1) % n]) for i in range(n)] + [(s, v) for v in base]
        faces = [list(reversed(base))] + [[s, base[i], base[(i + 1) % n]] for i in range(n)]
        name = requested_name or f"{s}.{''.join(base)}"
        return kind, name, verts, edges, faces, base, toasts

    if kind == "prism":
        verts = (
            requested_vertices
            if requested_vertices and len(requested_vertices) >= 6 and len(requested_vertices) % 2 == 0
            else ["A", "B", "C", "A'", "B'", "C'"]
        )
        half = len(verts) // 2
        bottom = verts[:half]
        top = verts[half:]
        edges = (
            [(bottom[i], bottom[(i + 1) % half]) for i in range(half)]
            + [(top[i], top[(i + 1) % half]) for i in range(half)]
            + [(bottom[i], top[i]) for i in range(half)]
        )
        faces = (
            [list(reversed(bottom)), list(top)]
            + [[bottom[i], bottom[(i + 1) % half], top[(i + 1) % half], top[i]] for i in range(half)]
        )
        name = requested_name or f"{''.join(bottom)}.{''.join(top)}"
        return kind, name, verts, edges, faces, bottom, toasts

    if kind in ("cube", "cuboid"):
        verts = (
            requested_vertices
            if requested_vertices and len(requested_vertices) == 8
            else ["A", "B", "C", "D", "A'", "B'", "C'", "D'"]
        )
        b = verts[:4]
        t = verts[4:]
        edges = (
            [(b[i], b[(i + 1) % 4]) for i in range(4)]
            + [(t[i], t[(i + 1) % 4]) for i in range(4)]
            + [(b[i], t[i]) for i in range(4)]
        )
        faces = [
            [b[0], b[3], b[2], b[1]],
            [t[0], t[1], t[2], t[3]],
            [b[0], b[1], t[1], t[0]],
            [b[1], b[2], t[2], t[1]],
            [b[2], b[3], t[3], t[2]],
            [b[3], b[0], t[0], t[3]],
        ]
        default_name = "ABCD.A'B'C'D'"
        return kind, requested_name or default_name, verts, edges, faces, b, toasts

    # Primitive curved solids
    default_names = {"cylinder": "Hình trụ", "cone": "Hình nón", "sphere": "Hình cầu"}
    return kind, requested_name or default_names[kind], [], [], [], [], toasts


def _canonical_positions(kind: SolidKind, verts: list[str], base: list[str]) -> dict[str, np.ndarray]:
    """Generate clean canonical starting coordinates (Z-up math coordinates)."""
    pos: dict[str, np.ndarray] = {}
    if kind == "tetrahedron":
        s, a, b, c = verts
        r = 2.6
        pos[a] = np.array([-r * 0.85, -r * 0.55, 0.0])
        pos[b] = np.array([r * 0.9, -r * 0.45, 0.0])
        pos[c] = np.array([0.05, r * 0.95, 0.0])
        pos[s] = np.array([-0.15, -0.05, 3.8])
        return pos

    if kind == "pyramid":
        s = verts[0]
        n = len(base)
        if n == 4:
            # Square base side ~4
            hside = 2.0
            pos[base[0]] = np.array([-hside, -hside, 0.0])
            pos[base[1]] = np.array([hside, -hside, 0.0])
            pos[base[2]] = np.array([hside, hside, 0.0])
            pos[base[3]] = np.array([-hside, hside, 0.0])
        else:
            r = 2.4
            for i, v in enumerate(base):
                ang = -math.pi / 2 + 2 * math.pi * i / n
                pos[v] = np.array([r * math.cos(ang), r * math.sin(ang), 0.0])
        pos[s] = np.array([0.0, 0.0, 4.0])
        return pos

    if kind == "prism":
        half = len(verts) // 2
        bottom = verts[:half]
        top = verts[half:]
        r = 2.2
        height = 3.8
        for i in range(half):
            ang = math.radians(-140 + 360 * i / half)
            x, y = r * math.cos(ang), r * math.sin(ang)
            pos[bottom[i]] = np.array([x, y, 0.0])
            pos[top[i]] = np.array([x, y, height])
        return pos

    if kind in ("cube", "cuboid"):
        wx, wy, wz = (3.6, 3.6, 3.6) if kind == "cube" else (4.4, 3.0, 2.8)
        hx, hy = wx / 2.0, wy / 2.0
        coords_b = [(-hx, -hy, 0.0), (hx, -hy, 0.0), (hx, hy, 0.0), (-hx, hy, 0.0)]
        for i in range(4):
            pos[verts[i]] = np.array(coords_b[i])
            pos[verts[i + 4]] = np.array([coords_b[i][0], coords_b[i][1], wz])
        return pos

    return pos


def enforce_outward_winding(
    vertices: dict[str, list[float]],
    faces: list[list[str]],
) -> list[list[str]]:
    """Ensure every face normal points outward relative to the solid centroid."""
    if not vertices or not faces:
        return faces
    pts = np.array(list(vertices.values()), dtype=float)
    centroid = pts.mean(axis=0)
    out_faces: list[list[str]] = []
    for face in faces:
        if len(face) < 3:
            out_faces.append(face)
            continue
        p0 = np.array(vertices[face[0]], dtype=float)
        p1 = np.array(vertices[face[1]], dtype=float)
        p2 = np.array(vertices[face[2]], dtype=float)
        normal = np.cross(p1 - p0, p2 - p0)
        face_center = np.mean([vertices[v] for v in face], axis=0)
        if float(np.dot(normal, face_center - centroid)) < 0:
            out_faces.append(list(reversed(face)))
        else:
            out_faces.append(list(face))
    return out_faces


def _solve_polyhedron(
    kind: SolidKind,
    verts: list[str],
    edges: list[tuple[str, str]],
    base: list[str],
    constraints: dict[str, Any],
) -> tuple[dict[str, list[float]], list[str], list[str], list[str]]:
    """Solve vertex 3D positions using SciPy least_squares.

    Returns (vertices_dict, constrained_edge_labels, conflicting_edge_labels, warnings).
    """
    init = _canonical_positions(kind, verts, base)
    raw_lengths: dict[str, float] = constraints.get("edge_lengths", {}) or {}
    base_shape: str | None = constraints.get("base_shape")
    height: float | None = constraints.get("height")
    perp: str | None = constraints.get("perpendicular")

    # Parse explicit edge-length constraints
    edge_targets: list[tuple[str, str, float, str]] = []
    constrained_labels: list[str] = []
    warnings: list[str] = []

    for lbl, val in raw_lengths.items():
        if val is None or val <= 0:
            continue
        pair = _split_edge_label(lbl, verts)
        if pair is None:
            continue
        u, v = pair
        edge_targets.append((u, v, float(val), lbl))
        constrained_labels.append(lbl)

    # For cube/cuboid, adapt initial guess directly to requested edge lengths
    if kind == "cube" and edge_targets:
        side = edge_targets[0][2]
        h = side / 2.0
        b = verts[:4]
        t = verts[4:]
        coords_b = [(-h, -h, 0.0), (h, -h, 0.0), (h, h, 0.0), (-h, h, 0.0)]
        for i in range(4):
            init[b[i]] = np.array(coords_b[i])
            init[t[i]] = np.array([coords_b[i][0], coords_b[i][1], side])
        out = {k: [round(float(c), 4) for c in v] for k, v in init.items()}
        return out, constrained_labels, [], []

    if kind == "cuboid" and edge_targets:
        b = verts[:4]
        t = verts[4:]
        lx = init[b[1]][0] - init[b[0]][0]
        ly = init[b[3]][1] - init[b[0]][1]
        lz = init[t[0]][2] - init[b[0]][2]
        for u, v, val, _ in edge_targets:
            s_pair = {u, v}
            if s_pair in ({b[0], b[1]}, {b[2], b[3]}, {t[0], t[1]}, {t[2], t[3]}):
                lx = val
            elif s_pair in ({b[1], b[2]}, {b[3], b[0]}, {t[1], t[2]}, {t[3], t[0]}):
                ly = val
            elif (u in b and v in t) or (v in b and u in t):
                lz = val
        hx, hy = lx / 2.0, ly / 2.0
        coords_b = [(-hx, -hy, 0.0), (hx, -hy, 0.0), (hx, hy, 0.0), (-hx, hy, 0.0)]
        for i in range(4):
            init[b[i]] = np.array(coords_b[i])
            init[t[i]] = np.array([coords_b[i][0], coords_b[i][1], lz])
        out = {k: [round(float(c), 4) for c in v] for k, v in init.items()}
        return out, constrained_labels, [], []

    # Smartly adjust initial guess scale so least_squares finds clean non-degenerate solutions
    if edge_targets and kind in ("pyramid", "tetrahedron"):
        max_len = max(t[2] for t in edge_targets)
        s = verts[0]
        # Compute centroid of base and scale apex height slightly if needed
        base_side_targets = [t[2] for t in edge_targets if t[0] in base and t[1] in base]
        if base_side_targets:
            b_side = float(np.mean(base_side_targets))
            scale_xy = max(0.3, b_side / 4.0) if len(base) == 4 else max(0.3, b_side / 4.2)
            for bv in base:
                init[bv][:2] *= scale_xy
        # Set initial apex height proportional to longest lateral constraint
        lat_targets = [t[2] for t in edge_targets if s in (t[0], t[1])]
        if lat_targets:
            # Give slight asymmetry so optimizer escapes symmetric saddle points
            init[s] = np.array([init[s][0] + 0.05, init[s][1] - 0.05, max(1.5, max(lat_targets) * 0.85)])
        elif max_len > 0:
            init[s][2] = max(2.0, max_len * 0.7)

    if height is not None and height > 0 and kind in ("pyramid", "tetrahedron"):
        init[verts[0]][2] = float(height)

    # Identify perpendicular anchor (e.g. SA ⊥ đáy -> S above A, SO ⊥ đáy -> S above centroid)
    perp_anchor: str | None = None
    if perp:
        clean_p = perp.strip().upper().replace(" ", "")
        if clean_p.startswith("SO") or clean_p.startswith("SH") or "CENTROID" in clean_p:
            perp_anchor = "CENTER"
        elif kind in ("pyramid", "tetrahedron"):
            for bv in base:
                if clean_p == f"{verts[0].upper()}{bv.upper()}" or clean_p.endswith(bv.upper()):
                    perp_anchor = bv
                    break

    # Pre-position apex above perpendicular anchor for fast convergence
    if perp_anchor and kind in ("pyramid", "tetrahedron"):
        s = verts[0]
        if perp_anchor == "CENTER":
            cxy = np.mean([init[bv][:2] for bv in base], axis=0)
            init[s][:2] = cxy
        elif perp_anchor in init:
            init[s][:2] = init[perp_anchor][:2].copy()

    # Check if we even have any hard constraints
    has_constraints = bool(edge_targets or base_shape or height or perp_anchor)
    if not has_constraints:
        out = {k: [round(float(c), 4) for c in v] for k, v in init.items()}
        return out, [], [], []

    # Pack variables: each vertex has (x, y, z)
    idx_map = {v: i for i, v in enumerate(verts)}
    x0 = np.concatenate([init[v] for v in verts])
    init_flat = x0.copy()

    # Determine if base vertices stay on z = 0
    hard_w = 50.0
    shape_w = 25.0
    reg_w = 0.08
    plane_w = 80.0

    def get_p(x: np.ndarray, v: str) -> np.ndarray:
        i = idx_map[v] * 3
        return x[i : i + 3]

    # Collect base side edges for square/equilateral constraints
    base_edges = [(base[i], base[(i + 1) % len(base)]) for i in range(len(base))]
    explicit_base_lengths = [val for u, v, val, _ in edge_targets if u in base and v in base]
    target_base_side = float(explicit_base_lengths[0]) if explicit_base_lengths else None

    def residuals(x: np.ndarray) -> np.ndarray:
        res: list[float] = []

        # 1. Keep base plane on z = 0
        for bv in base:
            res.append(plane_w * get_p(x, bv)[2])

        # 2. Keep apex strictly above base plane (z >= 0.4)
        if kind in ("pyramid", "tetrahedron"):
            sz = get_p(x, verts[0])[2]
            if sz < 0.4:
                res.append(plane_w * (0.4 - sz))
            else:
                res.append(0.0)
            if height is not None and height > 0:
                res.append(hard_w * (sz - float(height)))
        elif kind == "prism":
            half = len(verts) // 2
            top = verts[half:]
            for i in range(half):
                diff_top = get_p(x, top[i]) - get_p(x, base[i])
                if height is not None and height > 0:
                    res.append(hard_w * (diff_top[2] - float(height)))
                # Vertical prism default if no slant constraint
                if not any(t[0] == base[i] and t[1] == top[i] for t in edge_targets):
                    res.append(shape_w * diff_top[0])
                    res.append(shape_w * diff_top[1])

        # 3. Perpendicularity constraint
        if perp_anchor and kind in ("pyramid", "tetrahedron"):
            sp = get_p(x, verts[0])
            if perp_anchor == "CENTER":
                cxy = np.mean([get_p(x, bv)[:2] for bv in base], axis=0)
                res.append(hard_w * (sp[0] - cxy[0]))
                res.append(hard_w * (sp[1] - cxy[1]))
            elif perp_anchor in idx_map:
                ap = get_p(x, perp_anchor)
                res.append(hard_w * (sp[0] - ap[0]))
                res.append(hard_w * (sp[1] - ap[1]))

        # 4. Base shape constraints
        if base_shape in ("square", "regular") and len(base) == 4:
            p0, p1, p2, p3 = [get_p(x, bv) for bv in base]
            d01 = np.linalg.norm(p1 - p0)
            d12 = np.linalg.norm(p2 - p1)
            d23 = np.linalg.norm(p3 - p2)
            d30 = np.linalg.norm(p0 - p3)
            mean_d = target_base_side if target_base_side else (d01 + d12 + d23 + d30) / 4.0
            for d in (d01, d12, d23, d30):
                res.append(shape_w * (d - mean_d))
            # Right angle at p0, p1
            res.append(shape_w * float(np.dot(p1 - p0, p3 - p0)) / max(1.0, mean_d))
            res.append(shape_w * float(np.dot(p2 - p1, p0 - p1)) / max(1.0, mean_d))
        elif base_shape == "rectangle" and len(base) == 4:
            p0, p1, p2, p3 = [get_p(x, bv) for bv in base]
            res.append(shape_w * (np.linalg.norm(p1 - p0) - np.linalg.norm(p2 - p3)))
            res.append(shape_w * (np.linalg.norm(p2 - p1) - np.linalg.norm(p0 - p3)))
            res.append(shape_w * float(np.dot(p1 - p0, p3 - p0)) / 3.0)
            res.append(shape_w * float(np.dot(p2 - p1, p0 - p1)) / 3.0)
        elif base_shape in ("equilateral", "regular") and len(base) == 3:
            p0, p1, p2 = [get_p(x, bv) for bv in base]
            d01, d12, d20 = np.linalg.norm(p1 - p0), np.linalg.norm(p2 - p1), np.linalg.norm(p0 - p2)
            mean_d = target_base_side if target_base_side else (d01 + d12 + d20) / 3.0
            for d in (d01, d12, d20):
                res.append(shape_w * (d - mean_d))
        elif base_shape == "right_triangle" and len(base) == 3:
            p0, p1, p2 = [get_p(x, bv) for bv in base]
            res.append(shape_w * float(np.dot(p1 - p0, p2 - p0)) / 3.0)

        # 5. Hard edge length constraints
        for u, v, target_len, _ in edge_targets:
            dist = float(np.linalg.norm(get_p(x, u) - get_p(x, v)))
            res.append(hard_w * (dist - target_len))

        # 6. Soft anchor: pin first base vertex near initial XY and prevent drift
        anchor_p = get_p(x, base[0])
        res.append(1.5 * (anchor_p[0] - init[base[0]][0]))
        res.append(1.5 * (anchor_p[1] - init[base[0]][1]))

        # 7. Weak regularization toward canonical shape for under-constrained DOFs
        # Keep unconstrained base vertices well-spaced
        for i in range(len(x)):
            res.append(reg_w * (x[i] - init_flat[i]))

        # Anti-collapse repulsion between distinct base edges if unconstrained
        if not explicit_base_lengths and len(base_edges) >= 3:
            for u, v in base_edges:
                d = float(np.linalg.norm(get_p(x, u) - get_p(x, v)))
                min_d = 1.2
                if d < min_d:
                    res.append(15.0 * (min_d - d))

        return np.array(res, dtype=float)

    sol = least_squares(residuals, x0, method="lm" if False else "trf", max_nfev=800, ftol=1e-9, xtol=1e-9)
    best_x = sol.x

    # Check hard constraint errors (detect impossible constraints!)
    conflicting: list[str] = []
    solved_verts: dict[str, list[float]] = {}
    for v in verts:
        p = get_p(best_x, v)
        # Snap exact base plane z=0 if close
        z = 0.0 if (v in base and abs(float(p[2])) < 0.02) else float(p[2])
        solved_verts[v] = [round(float(p[0]), 4), round(float(p[1]), 4), round(z, 4)]

    # Verify each explicit edge constraint
    for u, v, target_len, lbl in edge_targets:
        pu = np.array(solved_verts[u], dtype=float)
        pv = np.array(solved_verts[v], dtype=float)
        actual = float(np.linalg.norm(pu - pv))
        err = abs(actual - target_len)
        if err > TOLERANCE_CONFLICT:
            conflicting.append(lbl)
            warnings.append(
                f"Ràng buộc {lbl} = {target_len:g} không khả thi hình học (đạt gần nhất: {actual:.2f})."
            )

    # Check triangle inequality conflict message if apex lateral edges + base conflict
    if conflicting and kind in ("pyramid", "tetrahedron"):
        warnings.append("Hệ cạnh có thể vi phạm bất đẳng thức tam giác hoặc mâu thuẫn với ràng buộc vuông góc.")

    return solved_verts, constrained_labels, conflicting, warnings


def _compute_edge_lengths(vertices: dict[str, list[float]], edges: list[tuple[str, str]]) -> dict[str, float]:
    lengths: dict[str, float] = {}
    for u, v in edges:
        if u in vertices and v in vertices:
            d = float(np.linalg.norm(np.array(vertices[u]) - np.array(vertices[v])))
            lengths[f"{u}{v}"] = round(d, 3)
    return lengths


def _intersect_plane_with_solid(
    solid: SolidObject,
    plane_pts: list[np.ndarray],
) -> list[list[float]]:
    """Compute convex cross-section polygon by intersecting a plane through 3 points with all solid edges."""
    if len(plane_pts) < 3:
        return []
    p0, p1, p2 = plane_pts[0], plane_pts[1], plane_pts[2]
    normal = np.cross(p1 - p0, p2 - p0)
    n_norm = float(np.linalg.norm(normal))
    if n_norm < 1e-8:
        return []
    normal = normal / n_norm

    all_pts = {**solid.vertices, **solid.extra_points}
    hits: list[np.ndarray] = []

    for u, v in solid.edges:
        if u not in all_pts or v not in all_pts:
            continue
        a = np.array(all_pts[u], dtype=float)
        b = np.array(all_pts[v], dtype=float)
        da = float(np.dot(a - p0, normal))
        db = float(np.dot(b - p0, normal))
        if abs(da) < 1e-5:
            hits.append(a)
        if abs(db) < 1e-5:
            hits.append(b)
        if da * db < -1e-10:
            t = da / (da - db)
            hits.append(a + t * (b - a))

    # Deduplicate hits
    unique: list[np.ndarray] = []
    for h in hits:
        if not any(float(np.linalg.norm(h - u)) < 1e-3 for u in unique):
            unique.append(h)

    if len(unique) < 3:
        return []

    centroid = np.mean(unique, axis=0)
    # Build orthonormal basis (u_axis, v_axis) in the plane
    ref = unique[0] - centroid
    if float(np.linalg.norm(ref)) < 1e-8:
        return []
    u_axis = ref / np.linalg.norm(ref)
    v_axis = np.cross(normal, u_axis)
    unique.sort(key=lambda pt: math.atan2(float(np.dot(pt - centroid, v_axis)), float(np.dot(pt - centroid, u_axis))))
    return [[round(float(c), 4) for c in pt] for pt in unique]


def build_solid(
    kind: SolidKind,
    name: str | None = None,
    vertices: list[str] | None = None,
    constraints: dict[str, Any] | None = None,
    unit: str = "cm",
    solid_id: str | None = None,
    existing_extra_points: dict[str, list[float]] | None = None,
    existing_extra_segments: list[ExtraSegment] | None = None,
    existing_cross_sections: list[CrossSection] | None = None,
) -> tuple[SolidObject, list[ToastEvent], list[str]]:
    """Build and solve a SolidObject, returning (solid, toasts, warnings)."""
    resolved_kind, resolved_name, verts, edges, faces, base, toasts = _default_topology(kind, vertices, name)
    cons = dict(constraints or {})
    oid = solid_id or f"solid_{uuid.uuid4().hex[:6]}"

    # Curved primitive solids (cylinder, cone, sphere)
    if resolved_kind in ("cylinder", "cone", "sphere"):
        radius = float(cons.get("radius") or 2.2)
        height = float(cons.get("height") or 4.5)
        prim_params = {"radius": round(radius, 3)}
        if resolved_kind != "sphere":
            prim_params["height"] = round(height, 3)
        solid = SolidObject(
            id=oid,
            kind=resolved_kind,
            name=resolved_name,
            constraints=cons,
            primitive_params=prim_params,
            unit=unit,
        )
        return solid, toasts, []

    solved_verts, constrained_labels, conflicting, warnings = _solve_polyhedron(
        resolved_kind, verts, edges, base, cons
    )
    outward_faces = enforce_outward_winding(solved_verts, faces)
    edge_lengths = _compute_edge_lengths(solved_verts, edges)

    solid = SolidObject(
        id=oid,
        kind=resolved_kind,
        name=resolved_name,
        vertices=solved_verts,
        edges=edges,
        faces=outward_faces,
        edge_lengths=edge_lengths,
        constrained_edges=constrained_labels,
        conflicting_edges=conflicting,
        constraints=cons,
        extra_points=dict(existing_extra_points or {}),
        extra_segments=list(existing_extra_segments or []),
        cross_sections=list(existing_cross_sections or []),
        unit=unit,
    )

    for w in warnings:
        toasts.append(ToastEvent(level="warning", text=w))
    return solid, toasts, warnings


def update_solid(
    solid: SolidObject,
    edge_lengths: dict[str, float] | None = None,
    height: float | None = None,
    perpendicular: str | None = None,
    base_shape: str | None = None,
    radius: float | None = None,
) -> tuple[SolidObject, list[ToastEvent], list[str]]:
    """Incrementally merge new constraints and re-solve an existing SolidObject."""
    new_cons = dict(solid.constraints or {})
    merged_edges = dict(new_cons.get("edge_lengths", {}) or {})
    if edge_lengths:
        for k, v in edge_lengths.items():
            merged_edges[k] = float(v)
    new_cons["edge_lengths"] = merged_edges
    if height is not None:
        new_cons["height"] = float(height)
    if perpendicular is not None:
        new_cons["perpendicular"] = perpendicular
    if base_shape is not None:
        new_cons["base_shape"] = base_shape
    if radius is not None:
        new_cons["radius"] = float(radius)

    verts = list(solid.vertices.keys()) if solid.vertices else None
    updated, toasts, warnings = build_solid(
        kind=solid.kind,
        name=solid.name,
        vertices=verts,
        constraints=new_cons,
        unit=solid.unit,
        solid_id=solid.id,
        existing_extra_points=solid.extra_points,
        existing_extra_segments=solid.extra_segments,
        existing_cross_sections=solid.cross_sections,
    )

    # Recompute cross-section polygons if vertices moved
    if updated.cross_sections:
        all_pts = {**updated.vertices, **updated.extra_points}
        rebuilt_cs: list[CrossSection] = []
        for cs in updated.cross_sections:
            pts_3d = [np.array(all_pts[p], dtype=float) for p in cs.plane_points if p in all_pts]
            poly = _intersect_plane_with_solid(updated, pts_3d)
            rebuilt_cs.append(
                CrossSection(id=cs.id, label=cs.label, plane_points=cs.plane_points, vertices=poly, color=cs.color)
            )
        updated.cross_sections = rebuilt_cs

    # Recompute extra segments endpoints
    if updated.extra_segments:
        all_pts = {**updated.vertices, **updated.extra_points}
        updated.extra_segments = [
            ExtraSegment(
                id=seg.id,
                start_label=seg.start_label,
                end_label=seg.end_label,
                start=all_pts.get(seg.start_label, seg.start),
                end=all_pts.get(seg.end_label, seg.end),
                color=seg.color,
                dashed=seg.dashed,
            )
            for seg in updated.extra_segments
        ]

    return updated, toasts, warnings


def add_element_to_solid(
    solid: SolidObject,
    element_type: str,
    points: list[str],
    label: str | None = None,
    ratio: float = 0.5,
    dashed: bool = False,
    color: str | None = None,
) -> tuple[SolidObject, ToastEvent]:
    """Add midpoint, ratio point, segment, or cross-section onto a solid."""
    updated = solid.model_copy(deep=True)
    all_pts = {**updated.vertices, **updated.extra_points}
    upper_lookup = {k.upper(): k for k in all_pts.keys()}

    def resolve_pt(name: str) -> str | None:
        if name in all_pts:
            return name
        return upper_lookup.get(name.upper())

    if element_type in ("midpoint", "ratio_point"):
        if len(points) < 2:
            return updated, ToastEvent(level="warning", text="Cần ít nhất 2 điểm để xác định trung điểm/điểm chia.")
        p1_k, p2_k = resolve_pt(points[0]), resolve_pt(points[1])
        if not p1_k or not p2_k:
            return updated, ToastEvent(level="warning", text=f"Không tìm thấy đỉnh {', '.join(points[:2])}.")
        r = 0.5 if element_type == "midpoint" else float(ratio)
        a = np.array(all_pts[p1_k], dtype=float)
        b = np.array(all_pts[p2_k], dtype=float)
        m = (1.0 - r) * a + r * b
        pt_label = label or _next_point_label(all_pts.keys())
        updated.extra_points[pt_label] = [round(float(c), 4) for c in m]
        return updated, ToastEvent(level="success", text=f"✓ Đã thêm điểm {pt_label} trên {p1_k}{p2_k}")

    if element_type == "segment":
        if len(points) < 2:
            return updated, ToastEvent(level="warning", text="Cần 2 điểm để vẽ đoạn thẳng.")
        p1_k, p2_k = resolve_pt(points[0]), resolve_pt(points[1])
        if not p1_k or not p2_k:
            return updated, ToastEvent(level="warning", text=f"Không tìm thấy điểm {', '.join(points[:2])}.")
        seg = ExtraSegment(
            id=f"seg_{uuid.uuid4().hex[:6]}",
            start_label=p1_k,
            end_label=p2_k,
            start=list(all_pts[p1_k]),
            end=list(all_pts[p2_k]),
            color=color or "#f59e0b",
            dashed=dashed,
        )
        updated.extra_segments.append(seg)
        return updated, ToastEvent(level="success", text=f"✓ Đã vẽ đoạn {p1_k}{p2_k}")

    if element_type == "cross_section":
        resolved = [resolve_pt(p) for p in points]
        resolved_ok = [p for p in resolved if p is not None]
        if len(resolved_ok) < 3:
            return updated, ToastEvent(level="warning", text="Cần ít nhất 3 điểm để xác định mặt phẳng thiết diện.")
        pts_3d = [np.array(all_pts[p], dtype=float) for p in resolved_ok[:3]]
        poly = _intersect_plane_with_solid(updated, pts_3d)
        if len(poly) < 3:
            return updated, ToastEvent(level="warning", text="Mặt phẳng không cắt khối tạo thành thiết diện.")
        cs_label = label or f"({''.join(resolved_ok[:3])})"
        updated.cross_sections.append(
            CrossSection(
                id=f"cs_{uuid.uuid4().hex[:6]}",
                label=cs_label,
                plane_points=resolved_ok[:3],
                vertices=poly,
                color=color or "#ec4899",
            )
        )
        return updated, ToastEvent(level="success", text=f"✓ Đã dựng thiết diện {cs_label}")

    return updated, ToastEvent(level="info", text="Không hỗ trợ phần tử hình học này.")


def _next_point_label(existing: Any) -> str:
    used = {str(k).upper() for k in existing}
    for ch in "MNPQKIHGFE":
        if ch not in used:
            return ch
    return f"P{len(used) + 1}"


def extract_solid_parameters(solid: SolidObject) -> list[ParameterSpec]:
    """Generate editable ParameterSpec sliders for a solid's active constraints."""
    params: list[ParameterSpec] = []
    if solid.kind in ("cylinder", "cone", "sphere"):
        r = float(solid.primitive_params.get("radius", 2.2))
        params.append(
            ParameterSpec(
                id=f"{solid.id}:radius",
                object_id=solid.id,
                key="radius",
                label=f"{solid.name} • Bán kính R",
                value=round(r, 2),
                min=0.5,
                max=10.0,
                step=0.1,
                unit=solid.unit,
            )
        )
        if solid.kind != "sphere":
            h = float(solid.primitive_params.get("height", 4.5))
            params.append(
                ParameterSpec(
                    id=f"{solid.id}:height",
                    object_id=solid.id,
                    key="height",
                    label=f"{solid.name} • Chiều cao h",
                    value=round(h, 2),
                    min=0.5,
                    max=12.0,
                    step=0.1,
                    unit=solid.unit,
                )
            )
        return params

    edge_cons = solid.constraints.get("edge_lengths", {}) or {}
    for lbl, val in edge_cons.items():
        v = float(val)
        params.append(
            ParameterSpec(
                id=f"{solid.id}:edge:{lbl}",
                object_id=solid.id,
                key=f"edge:{lbl}",
                label=f"Cạnh {lbl}",
                value=round(v, 2),
                min=0.5,
                max=max(12.0, round(v * 2.0, 1)),
                step=0.1,
                unit=solid.unit,
            )
        )
    if solid.constraints.get("height") is not None:
        h = float(solid.constraints["height"])
        params.append(
            ParameterSpec(
                id=f"{solid.id}:height",
                object_id=solid.id,
                key="height",
                label=f"Chiều cao h",
                value=round(h, 2),
                min=0.5,
                max=max(12.0, round(h * 2.0, 1)),
                step=0.1,
                unit=solid.unit,
            )
        )
    return params
