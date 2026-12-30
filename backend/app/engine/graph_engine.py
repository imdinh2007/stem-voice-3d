"""Safe SymPy 2D/3D math graph engine with smart auto-framing and 1-2-5 tick scaling."""

from __future__ import annotations

import math
import re
import uuid
from typing import Literal

import numpy as np
import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from app.schemas.scene import (
    GraphBounds,
    GraphObject,
    NotablePoint,
    ParameterSpec,
    ToastEvent,
)

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)

_X = sp.Symbol("x", real=True)
_Y = sp.Symbol("y", real=True)
_T = sp.Symbol("t", real=True)

_ALLOWED_LOCALS = {
    "x": _X,
    "y": _Y,
    "t": _T,
    "pi": sp.pi,
    "e": sp.E,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "cot": sp.cot,
    "sqrt": sp.sqrt,
    "abs": sp.Abs,
    "log": sp.log,
    "ln": sp.log,
    "exp": sp.exp,
}

_COLOR_PALETTE = ["#0ea5e9", "#f97316", "#10b981", "#8b5cf6", "#ef4444", "#eab308"]


def nice_tick_step(span: float, target_ticks: int = 8) -> float:
    """Choose a clean 1-2-5 tick spacing for a given axis span."""
    if span <= 0 or not math.isfinite(span):
        return 1.0
    raw = span / max(1, target_ticks)
    exp = math.floor(math.log10(raw))
    frac = raw / (10 ** exp)
    if frac <= 1.5:
        nice = 1.0
    elif frac <= 3.0:
        nice = 2.0
    elif frac <= 7.0:
        nice = 5.0
    else:
        nice = 10.0
    return float(nice * (10 ** exp))


def _clean_expression(expr: str) -> str:
    """Strip 'y =' / 'z =' / 'f(x) =' prefixes and normalize Vietnamese math glyphs."""
    s = expr.strip()
    s = s.replace("²", "^2").replace("³", "^3").replace("−", "-").replace("×", "*").replace("÷", "/")
    s = s.replace("π", "pi").replace(",", ".")
    # Strip left-hand side equation prefix
    s = re.sub(r"^(?:y|z|f\s*\(\s*x\s*\)|g\s*\(\s*x\s*\)|f\s*\(\s*x\s*,\s*y\s*\))\s*=\s*", "", s, flags=re.IGNORECASE)
    return s.strip()


def safe_parse_math(expr_text: str) -> sp.Expr:
    """Parse a math expression safely using SymPy whitelist (no eval)."""
    cleaned = _clean_expression(expr_text)
    if not cleaned:
        raise ValueError("Biểu thức rỗng")
    # Reject suspicious dunder/attribute tokens
    if "__" in cleaned or ";" in cleaned or "import" in cleaned.lower():
        raise ValueError("Biểu thức chứa ký tự không hợp lệ")
    expr = parse_expr(cleaned, local_dict=_ALLOWED_LOCALS, transformations=_TRANSFORMS, evaluate=True)
    # Check free symbols are allowed
    allowed_syms = {_X, _Y, _T}
    unknown = expr.free_symbols - allowed_syms
    if unknown:
        raise ValueError(f"Biến chưa được hỗ trợ: {', '.join(str(s) for s in unknown)}")
    return expr


def _extract_poly_params(expr: sp.Expr) -> dict[str, float]:
    """Extract polynomial coefficients a, b, c (, d) for degree 1..3 polynomials in x."""
    try:
        poly = sp.Poly(expr, _X)
    except Exception:
        return {}
    deg = poly.degree()
    if deg < 1 or deg > 3:
        return {}
    coeffs = [float(c) for c in poly.all_coeffs()]
    names = ["a", "b", "c", "d"][: len(coeffs)]
    return {n: round(c, 4) for n, c in zip(names, coeffs)}


def _build_poly_from_params(params: dict[str, float]) -> str:
    keys = [k for k in ("a", "b", "c", "d") if k in params]
    deg = len(keys) - 1
    parts: list[str] = []
    for i, k in enumerate(keys):
        coef = params[k]
        power = deg - i
        if abs(coef) < 1e-9:
            continue
        if power == 0:
            parts.append(f"{coef:g}")
        elif power == 1:
            parts.append(f"{coef:g}*x")
        else:
            parts.append(f"{coef:g}*x^{power}")
    return " + ".join(parts).replace("+ -", "- ") or "0"


def build_axes(
    dims: Literal[2, 3] = 3,
    x_min: float = -5.0,
    x_max: float = 5.0,
    y_min: float = -5.0,
    y_max: float = 5.0,
    z_min: float = -5.0,
    z_max: float = 5.0,
    obj_id: str | None = None,
) -> GraphObject:
    tx = nice_tick_step(x_max - x_min, 8)
    ty = nice_tick_step(y_max - y_min, 8)
    tz = nice_tick_step(z_max - z_min, 8)
    return GraphObject(
        id=obj_id or "axes_main",
        kind="axes",
        label="Oxyz" if dims == 3 else "Oxy",
        dims=dims,
        bounds=GraphBounds(x_min=x_min, x_max=x_max, y_min=y_min, y_max=y_max, z_min=z_min, z_max=z_max),
        tick_step={"x": tx, "y": ty, "z": tz},
    )


def plot_function_graph(
    expression: str,
    kind: Literal["curve_2d", "surface_3d"] | None = None,
    label: str | None = None,
    color: str | None = None,
    x_min: float | None = None,
    x_max: float | None = None,
    y_min: float | None = None,
    y_max: float | None = None,
    color_index: int = 0,
    obj_id: str | None = None,
) -> tuple[GraphObject, ToastEvent]:
    """Parse and sample a 2D curve y=f(x) or 3D surface z=f(x,y) with auto-framing."""
    expr = safe_parse_math(expression)
    free = expr.free_symbols
    resolved_kind: Literal["curve_2d", "surface_3d"] = (
        kind if kind is not None else ("surface_3d" if _Y in free else "curve_2d")
    )
    oid = obj_id or f"graph_{uuid.uuid4().hex[:6]}"
    chosen_color = color or _COLOR_PALETTE[color_index % len(_COLOR_PALETTE)]

    if resolved_kind == "surface_3d":
        fn = sp.lambdify((_X, _Y), expr, modules=["numpy"])
        x0 = x_min if x_min is not None else -4.0
        x1 = x_max if x_max is not None else 4.0
        y0 = y_min if y_min is not None else -4.0
        y1 = y_max if y_max is not None else 4.0
        n = 28
        xs = np.linspace(x0, x1, n)
        ys = np.linspace(y0, y1, n)
        grid: list[list[list[float]]] = []
        z_vals: list[float] = []
        for xv in xs:
            row: list[list[float]] = []
            for yv in ys:
                try:
                    zv = float(fn(xv, yv))
                    if not math.isfinite(zv) or abs(zv) > 1e4:
                        zv = 0.0
                except Exception:
                    zv = 0.0
                z_vals.append(zv)
                row.append([round(float(xv), 4), round(float(yv), 4), round(zv, 4)])
            grid.append(row)
        z_lo = float(min(z_vals)) if z_vals else -5.0
        z_hi = float(max(z_vals)) if z_vals else 5.0
        if abs(z_hi - z_lo) < 1e-4:
            z_lo, z_hi = z_lo - 2.0, z_hi + 2.0
        bounds = GraphBounds(x_min=x0, x_max=x1, y_min=y0, y_max=y1, z_min=round(z_lo, 2), z_max=round(z_hi, 2))
        ticks = {
            "x": nice_tick_step(x1 - x0, 6),
            "y": nice_tick_step(y1 - y0, 6),
            "z": nice_tick_step(z_hi - z_lo, 6),
        }
        disp = label or f"z = {_clean_expression(expression)}"
        graph = GraphObject(
            id=oid,
            kind="surface_3d",
            expression=_clean_expression(expression),
            label=disp,
            color=chosen_color,
            surface_grid=grid,
            bounds=bounds,
            tick_step=ticks,
            dims=3,
        )
        return graph, ToastEvent(level="success", text=f"✓ Đã vẽ mặt {disp}")

    # 2D curve y = f(x) with SymPy critical point, root, and intercept analysis
    fn = sp.lambdify(_X, expr, modules=["numpy"])
    notable: list[NotablePoint] = []
    feature_xs: list[float] = []
    feature_ys: list[float] = []

    # y-intercept
    try:
        y0_val = float(expr.subs(_X, 0))
        if math.isfinite(y0_val) and abs(y0_val) < 1e4:
            notable.append(NotablePoint(label=f"(0, {y0_val:g})", kind="intercept", coords=[0.0, round(y0_val, 4), 0.0], color="#10b981"))
            feature_xs.append(0.0)
            feature_ys.append(y0_val)
    except Exception:
        pass

    # Critical points (derivative = 0)
    try:
        deriv = sp.diff(expr, _X)
        if deriv != 0 and expr.is_polynomial(_X):
            crits = sp.solve(deriv, _X)
            for c in crits:
                if c.is_real:
                    cx = float(c)
                    cy = float(expr.subs(_X, c))
                    if math.isfinite(cx) and math.isfinite(cy) and abs(cx) < 1e3 and abs(cy) < 1e4:
                        deg = sp.Poly(expr, _X).degree()
                        nkind = "vertex" if deg == 2 else "extremum"
                        lbl = f"Đỉnh ({cx:g}, {cy:g})" if deg == 2 else f"({cx:g}, {cy:g})"
                        notable.append(NotablePoint(label=lbl, kind=nkind, coords=[round(cx, 4), round(cy, 4), 0.0], color="#ef4444"))
                        feature_xs.append(cx)
                        feature_ys.append(cy)
    except Exception:
        pass

    # Real roots
    try:
        if expr.is_polynomial(_X) and sp.Poly(expr, _X).degree() <= 3:
            roots = sp.solve(expr, _X)
            for r in roots:
                if r.is_real:
                    rx = float(r)
                    if math.isfinite(rx) and abs(rx) < 1e3:
                        notable.append(NotablePoint(label=f"({rx:.2g}, 0)", kind="root", coords=[round(rx, 4), 0.0, 0.0], color="#f59e0b"))
                        feature_xs.append(rx)
                        feature_ys.append(0.0)
    except Exception:
        pass

    # Smart auto-framing
    if x_min is not None and x_max is not None:
        xa, xb = float(x_min), float(x_max)
    elif feature_xs:
        cx_min, cx_max = min(feature_xs), max(feature_xs)
        cx_mid = (cx_min + cx_max) / 2.0
        half_span = max(4.0, (cx_max - cx_min) * 0.9 + 2.5)
        xa, xb = math.floor(cx_mid - half_span), math.ceil(cx_mid + half_span)
    else:
        xa, xb = -6.0, 6.0

    # Sample curve into continuous segments (splitting across asymptotes)
    xs = np.linspace(xa, xb, 250)
    raw_pts: list[tuple[float, float]] = []
    valid_ys: list[float] = []
    for xv in xs:
        try:
            yv = float(fn(xv))
            if math.isfinite(yv) and abs(yv) < 5e3:
                raw_pts.append((float(xv), yv))
                valid_ys.append(yv)
            else:
                raw_pts.append((float(xv), float("nan")))
        except Exception:
            raw_pts.append((float(xv), float("nan")))

    # Determine Y bounds cleanly
    if y_min is not None and y_max is not None:
        ya, yb = float(y_min), float(y_max)
    elif valid_ys:
        # Use robust percentiles so asymptotes don't squash normal curves
        y_p5, y_p95 = np.percentile(valid_ys, [5, 95])
        cand_y = feature_ys + [float(y_p5), float(y_p95)]
        lo, hi = min(cand_y), max(cand_y)
        # Always include 0 slightly if close so axes stay visible
        if lo > 0 and lo < (hi - lo + 1.0) * 1.2:
            lo = 0.0
        if hi < 0 and abs(hi) < (hi - lo + 1.0) * 1.2:
            hi = 0.0
        pad = max(1.0, (hi - lo) * 0.18)
        ya = math.floor(lo - pad)
        yb = math.ceil(hi + pad)
        if abs(yb - ya) < 2.0:
            mid = (ya + yb) / 2.0
            ya, yb = mid - 3.0, mid + 3.0
    else:
        ya, yb = -5.0, 5.0

    # Split segments across NaN or huge vertical jumps (asymptotes)
    jump_limit = max(20.0, (yb - ya) * 1.8)
    segments: list[list[list[float]]] = []
    current_seg: list[list[float]] = []
    prev_y: float | None = None
    for xv, yv in raw_pts:
        if not math.isfinite(yv) or yv < ya - (yb - ya) * 0.5 or yv > yb + (yb - ya) * 0.5:
            if len(current_seg) >= 2:
                segments.append(current_seg)
            current_seg = []
            prev_y = None
            continue
        if prev_y is not None and abs(yv - prev_y) > jump_limit:
            if len(current_seg) >= 2:
                segments.append(current_seg)
            current_seg = []
        current_seg.append([round(xv, 4), round(yv, 4), 0.0])
        prev_y = yv
    if len(current_seg) >= 2:
        segments.append(current_seg)

    flat_points = segments[0] if segments else []
    bounds = GraphBounds(x_min=xa, x_max=xb, y_min=ya, y_max=yb, z_min=0.0, z_max=0.0)
    ticks = {
        "x": nice_tick_step(xb - xa, 8),
        "y": nice_tick_step(yb - ya, 8),
        "z": 1.0,
    }
    poly_params = _extract_poly_params(expr)
    disp = label or f"y = {_clean_expression(expression)}"

    graph = GraphObject(
        id=oid,
        kind="curve_2d",
        expression=_clean_expression(expression),
        label=disp,
        color=chosen_color,
        points=flat_points,
        segments=segments,
        bounds=bounds,
        tick_step=ticks,
        notable_points=notable,
        dims=2,
        params=poly_params,
    )
    return graph, ToastEvent(level="success", text=f"✓ Đã vẽ đồ thị {disp} (tỉ lệ x={ticks['x']:g}, y={ticks['y']:g})")


def extract_graph_parameters(graph: GraphObject) -> list[ParameterSpec]:
    if graph.kind != "curve_2d" or not graph.params:
        return []
    out: list[ParameterSpec] = []
    for k, val in graph.params.items():
        v = float(val)
        span = max(10.0, abs(v) * 2.5)
        out.append(
            ParameterSpec(
                id=f"{graph.id}:coeff:{k}",
                object_id=graph.id,
                key=f"coeff:{k}",
                label=f"{graph.label} • hệ số {k}",
                value=round(v, 2),
                min=round(-span, 1),
                max=round(span, 1),
                step=0.5,
                unit="",
            )
        )
    return out


def rebuild_graph_with_param(graph: GraphObject, key: str, value: float) -> tuple[GraphObject, ToastEvent]:
    if key.startswith("coeff:"):
        c_key = key.split(":", 1)[1]
        new_params = dict(graph.params)
        new_params[c_key] = float(value)
        new_expr = _build_poly_from_params(new_params)
        rebuilt, toast = plot_function_graph(
            expression=new_expr,
            kind="curve_2d",
            color=graph.color,
            obj_id=graph.id,
        )
        return rebuilt, toast
    return graph, ToastEvent(level="info", text="Không cập nhật được tham số đồ thị.")
