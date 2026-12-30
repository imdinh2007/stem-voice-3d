"""Sandboxed declarative custom-visual builder (strict Pydantic validation, no executable code)."""

from __future__ import annotations

import uuid

from app.schemas.scene import CustomVisualObject, CustomVisualPrimitive, ToastEvent

MAX_PRIMITIVES = 120


def build_custom_visual(
    label: str,
    primitives: list[CustomVisualPrimitive],
) -> tuple[CustomVisualObject, ToastEvent]:
    """Validate and cap declarative 3D primitives."""
    safe_prims = primitives[:MAX_PRIMITIVES]
    obj = CustomVisualObject(
        id=f"custom_{uuid.uuid4().hex[:6]}",
        label=label.strip()[:120] or "Hình tùy chỉnh",
        primitives=safe_prims,
    )
    return obj, ToastEvent(level="success", text=f"✓ Đã vẽ: {obj.label} ({len(safe_prims)} khối)")
