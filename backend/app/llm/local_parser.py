"""Deterministic Vietnamese + English STEM natural-language to ToolCall parser.

Used as:
- Default offline dev backend (MODEL_BACKEND=local)
- Graceful fallback when MiniCPM-o 5.5 server is temporarily unreachable
"""

from __future__ import annotations

import re
from typing import Any

from app.schemas.scene import SceneState
from app.schemas.tools import (
    AddGeometryElementArgs,
    AddGeometryElementCall,
    AddVectorArgs,
    AddVectorCall,
    ClearSceneCall,
    CreatePhysicsSimArgs,
    CreatePhysicsSimCall,
    CreateSolidArgs,
    CreateSolidCall,
    NoopArgs,
    NoopCall,
    PlotFunctionArgs,
    PlotFunctionCall,
    RedoCall,
    SetAxesArgs,
    SetAxesCall,
    SetViewOptionsArgs,
    SetViewOptionsCall,
    ToolCall,
    UndoCall,
    UpdateSolidConstraintsArgs,
    UpdateSolidConstraintsCall,
)

# Edge length regex, e.g. "SA = 6 cm", "AB=4", "a'b' = 3.5"
_EDGE_RE = re.compile(
    r"\b([A-Z]'?[A-Z]'?)\s*(?:=|bằng|dài|là|:)\s*(\d+(?:[.,]\d+)?)\s*(cm|mm|m|dm)?\b",
    re.IGNORECASE,
)

# Math expression after y = ... / z = ... / f(x) = ...
_FUNC_RE = re.compile(
    r"\b(y|z|f\s*\(\s*x\s*(?:,\s*y\s*)?\))\s*=\s*([0-9a-zA-Z\s\+\-\*/\^\.\,\(\)π²³×÷]+)",
    re.IGNORECASE,
)

# Force magnitude + angle pattern: F1 = 10 góc 30
_FORCE_RE = re.compile(
    r"\b(F\s*\d*)\s*=\s*(\d+(?:[.,]\d+)?)\s*(?:N)?(?:\s*(?:góc|angle|α|alpha)?\s*(?:=|:)?\s*(-?\d+(?:[.,]\d+)?)\s*(?:độ|deg|°)?)?",
    re.IGNORECASE,
)

# Vector pattern: vecto u = (2, 3, 1)
_VECTOR_RE = re.compile(
    r"(?:vectơ|vecto|vector)\s+([a-zA-Z]\w*)?\s*=?\s*\(\s*(-?\d+(?:[.,]\d+)?)\s*[,;]\s*(-?\d+(?:[.,]\d+)?)(?:\s*[,;]\s*(-?\d+(?:[.,]\d+)?))?\s*\)",
    re.IGNORECASE,
)

# Midpoint pattern: "M là trung điểm SC" or "midpoint M of SC"
_MIDPOINT_VI_RE = re.compile(
    r"\b([A-Z])\s+(?:là\s+)?trung\s+điểm\s+(?:của\s+)?(?:cạnh\s+|đoạn\s+)?([A-Z]'?[A-Z]'?)\b",
    re.IGNORECASE,
)

# Segment pattern: "vẽ đoạn AM" / "nối A với M"
_SEGMENT_RE = re.compile(
    r"(?:vẽ\s+đoạn|kẻ\s+đoạn|draw\s+segment|đoạn\s+thẳng)\s+([A-Z]'?)\s*([A-Z]'?)\b",
    re.IGNORECASE,
)
_CONNECT_RE = re.compile(
    r"(?:nối|connect)\s+([A-Z]'?)\s*(?:với|to|and|-)\s*([A-Z]'?)\b",
    re.IGNORECASE,
)

# Cross-section pattern: "thiết diện qua M, N, P" or "mặt phẳng (MNP)"
_CROSS_RE = re.compile(
    r"(?:thiết\s+diện|cross[- ]?section|cắt\s+bởi)\s*(?:qua|tạo\s+bởi|mặt\s+phẳng|plane|by)?\s*\(?([A-Z](?:\s*[,;\s]\s*[A-Z]){2,}|[A-Z]{3,})\)?",
    re.IGNORECASE,
)


def _to_float(val: str) -> float:
    return float(val.replace(",", "."))


def _split_pair(token: str) -> list[str]:
    clean = token.strip().upper()
    parts = re.findall(r"[A-Z]'?", clean)
    return parts[:2]


def _parse_solid_vertices(text: str) -> list[str] | None:
    """Extract vertex list from phrases like 'S.ABCD', 'S ABCD', 'S.ABC'."""
    m = re.search(r"\b([S])\s*\.?\s*([A-Z](?:\s?[A-Z]){2,4})\b", text)
    if m:
        apex = m.group(1).upper()
        base = re.findall(r"[A-Z]'?", m.group(2).upper())
        if 3 <= len(base) <= 5:
            return [apex] + base
    m2 = re.search(r"\b([A-D]{3,4})\s*\.\s*([A-D]'[A-D]'[A-D]'[A-D]?')\b", text, re.IGNORECASE)
    if m2:
        b = re.findall(r"[A-Z]'?", m2.group(1).upper())
        t = re.findall(r"[A-Z]'?", m2.group(2).upper())
        if len(b) == len(t):
            return b + t
    return None


def _parse_edge_lengths(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for m in _EDGE_RE.finditer(text):
        edge = m.group(1).upper()
        # Ignore physics tokens like F1, V0, H0, Q1
        if edge in ("V0", "H0", "F1", "F2", "F3", "Q1", "Q2", "D1", "D2", "OX", "OY", "OZ"):
            continue
        if len(edge.replace("'", "")) != 2:
            continue
        # Reject single-letter equals like "a = 4" handled separately
        out[edge] = _to_float(m.group(2))
    return out


def _detect_perpendicular(text_low: str) -> str | None:
    if re.search(r"\bsa\s*(?:⊥|vuông\s+góc|perpendicular)", text_low):
        return "SA"
    if re.search(r"\bsb\s*(?:⊥|vuông\s+góc|perpendicular)", text_low):
        return "SB"
    if re.search(r"\bso\s*(?:⊥|vuông\s+góc|perpendicular)", text_low):
        return "SO"
    if re.search(r"\bsh\s*(?:⊥|vuông\s+góc|perpendicular)", text_low):
        return "SH"
    return None


def _detect_base_shape(text_low: str) -> str | None:
    if "hình vuông" in text_low or "square" in text_low:
        return "square"
    if "hình chữ nhật" in text_low or "rectangle" in text_low:
        return "rectangle"
    if "tam giác đều" in text_low or "equilateral" in text_low:
        return "equilateral"
    if "tam giác vuông" in text_low or "right triangle" in text_low:
        return "right_triangle"
    if "đều" in text_low or "regular" in text_low:
        return "regular"
    return None


def _detect_height(text_low: str) -> float | None:
    m = re.search(r"(?:chiều\s+cao|height|cao)\s*(?:h\s*)?(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", text_low)
    if m:
        return _to_float(m.group(1))
    return None


def _detect_radius(text_low: str) -> float | None:
    m = re.search(r"(?:bán\s+kính|radius|r\s*=)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", text_low)
    if m:
        return _to_float(m.group(1))
    return None


def parse_local_stem(
    text: str,
    scene_state: SceneState,
    ambient_mode: bool = False,
) -> list[ToolCall]:
    """Parse Vietnamese/English classroom text into typed ToolCalls."""
    raw = text.strip()
    if not raw:
        return []
    low = raw.lower()
    calls: list[ToolCall] = []

    # 1. Simple board/view commands
    if re.search(r"\b(xóa\s+bảng|làm\s+mới|clear\s+(?:scene|board)|reset)\b", low):
        return [ClearSceneCall()]
    if re.search(r"\b(hoàn\s+tác|quay\s+lại|undo)\b", low):
        return [UndoCall()]
    if re.search(r"\b(làm\s+lại|redo)\b", low):
        return [RedoCall()]
    if "nét đứt" in low or "dashed" in low:
        enable = not any(w in low for w in ("tắt", "ẩn", "off", "hide"))
        return [SetViewOptionsCall(arguments=SetViewOptionsArgs(textbook_dashed_hidden=enable))]
    if "trình chiếu" in low or "projector" in low:
        enable = not any(w in low for w in ("tắt", "thoát", "off", "exit"))
        return [SetViewOptionsCall(arguments=SetViewOptionsArgs(projector_mode=enable))]

    # 2. Physics simulations
    if any(k in low for k in ("ném xiên", "ném ngang", "projectile", "quỹ đạo ném")):
        params: dict[str, Any] = {}
        mv = re.search(r"v\s*[0₀]?\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        ma = re.search(r"(?:góc|angle|α|alpha)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        mh = re.search(r"(?:độ\s+cao|h\s*[0₀]|height)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        if mv:
            params["v0"] = _to_float(mv.group(1))
        if ma:
            params["angle_deg"] = _to_float(ma.group(1))
        elif "ném ngang" in low:
            params["angle_deg"] = 0.0
            params.setdefault("h0", 15.0)
        if mh:
            params["h0"] = _to_float(mh.group(1))
        return [CreatePhysicsSimCall(arguments=CreatePhysicsSimArgs(kind="projectile", params=params))]

    if any(k in low for k in ("hợp lực", "phân tích lực", "force vector", "free body", "vector lực", "vectơ lực")):
        forces: list[dict[str, Any]] = []
        colors = ["#ef4444", "#3b82f6", "#f59e0b", "#8b5cf6"]
        for i, m in enumerate(_FORCE_RE.finditer(raw)):
            fname = m.group(1).replace(" ", "").upper()
            mag = _to_float(m.group(2))
            ang = _to_float(m.group(3)) if m.group(3) else (0.0 if i == 0 else 60.0)
            forces.append({"name": fname, "magnitude": mag, "angle_deg": ang, "color": colors[i % len(colors)]})
        return [CreatePhysicsSimCall(arguments=CreatePhysicsSimArgs(kind="forces", forces=forces or None))]

    if any(k in low for k in ("sóng cơ", "sóng hình sin", "wave", "sine wave", "dao động sóng")):
        params = {}
        ma = re.search(r"(?:biên\s+độ|amplitude|\ba\s*=)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        ml = re.search(r"(?:bước\s+sóng|wavelength|λ\s*=)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        mf = re.search(r"(?:tần\s+số|frequency|\bf\s*=)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        if ma:
            params["amplitude"] = _to_float(ma.group(1))
        if ml:
            params["wavelength"] = _to_float(ml.group(1))
        if mf:
            params["frequency"] = _to_float(mf.group(1))
        return [CreatePhysicsSimCall(arguments=CreatePhysicsSimArgs(kind="wave", params=params))]

    if any(k in low for k in ("thấu kính", "quang học", "lens", "optics")):
        params = {}
        mf = re.search(r"(?:tiêu\s+cự|focal|\bf\s*=)\s*(?:=|bằng|là)?\s*(-?\d+(?:[.,]\d+)?)", low)
        md = re.search(r"(?:vật\s+cách|khoảng\s+cách\s+vật|\bd\s*=)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        mh = re.search(r"(?:cao|height|\bh\s*=)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        f_val = _to_float(mf.group(1)) if mf else ( -15.0 if "phân kỳ" in low or "diverg" in low else 15.0)
        if "phân kỳ" in low and f_val > 0:
            f_val = -f_val
        params["focal_length"] = f_val
        if md:
            params["object_distance"] = _to_float(md.group(1))
        if mh:
            params["object_height"] = _to_float(mh.group(1))
        return [CreatePhysicsSimCall(arguments=CreatePhysicsSimArgs(kind="optics", params=params))]

    if any(k in low for k in ("điện trường", "điện tích", "electric field", "coulomb")):
        charges = None
        if "cùng dấu" in low:
            charges = [{"q": 1.5, "x": -2.0, "y": 0.0, "z": 0.0}, {"q": 1.5, "x": 2.0, "y": 0.0, "z": 0.0}]
        elif "một điện tích" in low or "single charge" in low:
            q_val = -2.0 if "âm" in low else 2.0
            charges = [{"q": q_val, "x": 0.0, "y": 0.0, "z": 0.0}]
        return [CreatePhysicsSimCall(arguments=CreatePhysicsSimArgs(kind="electric_field", charges=charges))]

    # 3. Coordinate axes ("vẽ trục x, y, z", "cho trục Oxyz", "vẽ trục Oxy")
    wants_axes = bool(
        re.search(r"(?:trục|hệ\s+trục|axes|axis|coordinate)", low)
        or "oxyz" in low
        or "oxy" in low
    )
    if wants_axes and not _FUNC_RE.search(raw):
        is_2d = ("oxy" in low and "oxyz" not in low) or (
            re.search(r"\bx\s*,\s*y\b", low) and "z" not in low
        )
        return [
            SetAxesCall(
                arguments=SetAxesArgs(dims=2 if is_2d else 3, visible=True, replace=True)
            )
        ]

    # 4. Vector drawing ("vẽ vectơ u = (2, 3, 1)")
    mv_vec = _VECTOR_RE.search(raw)
    if mv_vec:
        vname = mv_vec.group(1) or "u"
        vx = _to_float(mv_vec.group(2))
        vy = _to_float(mv_vec.group(3))
        vz = _to_float(mv_vec.group(4)) if mv_vec.group(4) else 0.0
        return [
            AddVectorCall(
                arguments=AddVectorArgs(name=vname, start=[0.0, 0.0, 0.0], end=[vx, vy, vz])
            )
        ]

    # 5. Function graph ("vẽ đường thẳng y = 2x^2 + 4x + 6", "z = x^2 - y^2")
    mf = _FUNC_RE.search(raw)
    if mf:
        lhs = mf.group(1).strip().lower()
        expr = mf.group(2).strip().rstrip(".,;!?")
        # Clean trailing Vietnamese words if spoken continuously
        expr = re.split(r"\s+(?:cho|với|trên|và|vẽ|rồi|điều)\b", expr, maxsplit=1)[0].strip()
        kind = "surface_3d" if (lhs.startswith("z") or "y" in expr.lower()) else "curve_2d"
        return [PlotFunctionCall(arguments=PlotFunctionArgs(expression=expr, kind=kind))]

    # 6. 3D solid creation
    solid_kind: str | None = None
    if "tứ diện" in low or "tetrahedron" in low:
        solid_kind = "tetrahedron"
    elif "hình chóp" in low or "chóp" in low or "pyramid" in low:
        solid_kind = "pyramid"
    elif "lăng trụ" in low or "prism" in low:
        solid_kind = "prism"
    elif "lập phương" in low or "cube" in low:
        solid_kind = "cube"
    elif "hình hộp" in low or "cuboid" in low or "box" in low:
        solid_kind = "cuboid"
    elif "hình cầu" in low or "sphere" in low:
        solid_kind = "sphere"
    elif "hình trụ" in low or "cylinder" in low:
        solid_kind = "cylinder"
    elif "hình nón" in low or "cone" in low:
        solid_kind = "cone"

    if solid_kind is not None:
        verts = _parse_solid_vertices(raw)
        edges = _parse_edge_lengths(raw)
        base_shape = _detect_base_shape(low)
        perp = _detect_perpendicular(low)
        height = _detect_height(low)
        radius = _detect_radius(low)

        # Handle "hình vuông cạnh 4" / "lập phương cạnh 5"
        m_side = re.search(r"(?:cạnh|side)\s*(?:=|bằng|là)?\s*(\d+(?:[.,]\d+)?)", low)
        if m_side and not edges:
            side_val = _to_float(m_side.group(1))
            if solid_kind == "cube":
                edges["AB"] = side_val
            elif base_shape in ("square", "regular") or solid_kind in ("pyramid", "tetrahedron"):
                edges["AB"] = side_val
                if base_shape == "square":
                    edges["BC"] = side_val

        name = None
        if verts:
            if solid_kind in ("tetrahedron", "pyramid"):
                name = f"{verts[0]}.{''.join(verts[1:])}"
            elif solid_kind in ("prism", "cube", "cuboid"):
                half = len(verts) // 2
                name = f"{''.join(verts[:half])}.{''.join(verts[half:])}"

        calls.append(
            CreateSolidCall(
                arguments=CreateSolidArgs(
                    kind=solid_kind,  # type: ignore[arg-type]
                    name=name,
                    vertices=verts,
                    base_shape=base_shape,  # type: ignore[arg-type]
                    edge_lengths=edges,
                    height=height,
                    perpendicular=perp,
                    radius=radius,
                    replace=True,
                )
            )
        )
        # Also allow midpoint/cross-section in the same sentence
        _append_derived_elements(raw, calls)
        return calls

    # 7. Derived elements on existing solid (midpoint, segment, cross-section)
    _append_derived_elements(raw, calls)

    # 8. Incremental constraint updates on existing solid
    edges = _parse_edge_lengths(raw)
    perp = _detect_perpendicular(low)
    height = _detect_height(low)
    radius = _detect_radius(low)
    if edges or perp or height is not None or radius is not None:
        if scene_state.solids or edges or perp:
            calls.append(
                UpdateSolidConstraintsCall(
                    arguments=UpdateSolidConstraintsArgs(
                        edge_lengths=edges,
                        height=height,
                        perpendicular=perp,
                        radius=radius,
                    )
                )
            )

    if calls:
        return calls

    # In Smart Ambient mode, ignore non-STEM classroom chatter cleanly
    if ambient_mode:
        return [NoopCall(arguments=NoopArgs(reason="ambient_chatter"))]
    return [NoopCall(arguments=NoopArgs(reason="unrecognized"))]


def _append_derived_elements(raw: str, calls: list[ToolCall]) -> None:
    for mm in _MIDPOINT_VI_RE.finditer(raw):
        pt_label = mm.group(1).upper()
        pair = _split_pair(mm.group(2))
        if len(pair) == 2:
            calls.append(
                AddGeometryElementCall(
                    arguments=AddGeometryElementArgs(
                        element_type="midpoint",
                        label=pt_label,
                        points=pair,
                    )
                )
            )
    for ms in _SEGMENT_RE.finditer(raw):
        calls.append(
            AddGeometryElementCall(
                arguments=AddGeometryElementArgs(
                    element_type="segment",
                    points=[ms.group(1).upper(), ms.group(2).upper()],
                )
            )
        )
    for mc in _CONNECT_RE.finditer(raw):
        calls.append(
            AddGeometryElementCall(
                arguments=AddGeometryElementArgs(
                    element_type="segment",
                    points=[mc.group(1).upper(), mc.group(2).upper()],
                )
            )
        )
    m_cs = _CROSS_RE.search(raw)
    if m_cs:
        tok = m_cs.group(1).upper()
        pts = re.findall(r"[A-Z]", tok)
        if len(pts) >= 3:
            calls.append(
                AddGeometryElementCall(
                    arguments=AddGeometryElementArgs(
                        element_type="cross_section",
                        points=pts[:3],
                    )
                )
            )
