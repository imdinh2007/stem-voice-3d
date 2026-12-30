"""Deterministic STEM physics simulation engine (projectile, forces, wave, optics, electric field)."""

from __future__ import annotations

import math
import uuid
from typing import Any

from app.schemas.scene import ParameterSpec, PhysicsKind, PhysicsObject, ToastEvent


def build_physics_sim(
    kind: PhysicsKind,
    label: str | None = None,
    params: dict[str, Any] | None = None,
    forces: list[dict[str, Any]] | None = None,
    charges: list[dict[str, Any]] | None = None,
    obj_id: str | None = None,
) -> tuple[PhysicsObject, ToastEvent]:
    """Build and compute a PhysicsObject simulation."""
    oid = obj_id or f"phys_{uuid.uuid4().hex[:6]}"
    p = {k: float(v) for k, v in (params or {}).items() if isinstance(v, (int, float))}

    if kind == "projectile":
        v0 = max(1.0, float(p.get("v0", 20.0)))
        angle_deg = max(0.0, min(89.0, float(p.get("angle_deg", 45.0))))
        h0 = max(0.0, float(p.get("h0", 0.0)))
        g = max(1.0, float(p.get("g", 9.81)))
        theta = math.radians(angle_deg)
        vx0 = v0 * math.cos(theta)
        vy0 = v0 * math.sin(theta)
        disc = vy0 * vy0 + 2.0 * g * h0
        t_flight = (vy0 + math.sqrt(max(0.0, disc))) / g
        t_apex = max(0.0, vy0 / g)
        h_max = h0 + vy0 * t_apex - 0.5 * g * t_apex * t_apex
        x_range = vx0 * t_flight
        samples = []
        n = 80
        for i in range(n + 1):
            t = t_flight * i / n
            x = vx0 * t
            y = max(0.0, h0 + vy0 * t - 0.5 * g * t * t)
            vy = vy0 - g * t
            samples.append([round(x, 3), round(y, 3), round(t, 3), round(vx0, 3), round(vy, 3)])
        computed = {
            "flight_time": round(t_flight, 2),
            "max_height": round(h_max, 2),
            "range": round(x_range, 2),
            "x_apex": round(vx0 * t_apex, 2),
            "samples": samples,
            "scale": round(max(x_range, h_max, 1.0), 3),
        }
        disp = label or f"Ném xiên (v₀={v0:g} m/s, α={angle_deg:g}°)"
        obj = PhysicsObject(
            id=oid,
            kind="projectile",
            label=disp,
            params={"v0": v0, "angle_deg": angle_deg, "h0": h0, "g": g},
            computed=computed,
            playing=True,
            duration=round(t_flight, 3),
        )
        return obj, ToastEvent(level="success", text=f"✓ {disp}: Hmax={h_max:.1f}m, R={x_range:.1f}m, T={t_flight:.2f}s")

    if kind == "forces":
        raw_forces = forces or [
            {"name": "F₁", "magnitude": 10.0, "angle_deg": 0.0, "color": "#ef4444"},
            {"name": "F₂", "magnitude": 8.0, "angle_deg": 60.0, "color": "#3b82f6"},
        ]
        parsed: list[dict[str, Any]] = []
        rx = 0.0
        ry = 0.0
        for idx, f in enumerate(raw_forces):
            mag = max(0.1, float(f.get("magnitude", 10.0)))
            ang = float(f.get("angle_deg", 0.0))
            rad = math.radians(ang)
            fx = mag * math.cos(rad)
            fy = mag * math.sin(rad)
            rx += fx
            ry += fy
            parsed.append(
                {
                    "name": str(f.get("name", f"F{idx+1}")),
                    "magnitude": round(mag, 2),
                    "angle_deg": round(ang, 1),
                    "fx": round(fx, 3),
                    "fy": round(fy, 3),
                    "color": str(f.get("color", "#ef4444" if idx == 0 else "#3b82f6")),
                }
            )
        r_mag = math.hypot(rx, ry)
        r_ang = math.degrees(math.atan2(ry, rx)) if r_mag > 1e-6 else 0.0
        param_map: dict[str, float] = {}
        for idx, f in enumerate(parsed):
            param_map[f"f{idx+1}_mag"] = f["magnitude"]
            param_map[f"f{idx+1}_ang"] = f["angle_deg"]
        computed = {
            "forces": parsed,
            "resultant": {
                "name": "F_ht",
                "magnitude": round(r_mag, 2),
                "angle_deg": round(r_ang, 1),
                "fx": round(rx, 3),
                "fy": round(ry, 3),
                "color": "#10b981",
            },
        }
        disp = label or f"Hợp lực (F_ht = {r_mag:.1f} N, {r_ang:.0f}°)"
        obj = PhysicsObject(
            id=oid,
            kind="forces",
            label=disp,
            params=param_map,
            computed=computed,
            playing=False,
        )
        return obj, ToastEvent(level="success", text=f"✓ {disp}")

    if kind == "wave":
        amp = max(0.2, float(p.get("amplitude", 1.5)))
        wavelength = max(0.5, float(p.get("wavelength", 4.0)))
        freq = max(0.1, float(p.get("frequency", 1.0)))
        phase = float(p.get("phase", 0.0))
        computed = {
            "k": round(2.0 * math.pi / wavelength, 4),
            "omega": round(2.0 * math.pi * freq, 4),
            "speed": round(wavelength * freq, 2),
        }
        disp = label or f"Sóng cơ (A={amp:g}, λ={wavelength:g}, f={freq:g} Hz)"
        obj = PhysicsObject(
            id=oid,
            kind="wave",
            label=disp,
            params={"amplitude": amp, "wavelength": wavelength, "frequency": freq, "phase": phase},
            computed=computed,
            playing=True,
            duration=10.0,
        )
        return obj, ToastEvent(level="success", text=f"✓ {disp}")

    if kind == "optics":
        f_len = float(p.get("focal_length", 15.0))
        if abs(f_len) < 1.0:
            f_len = 1.0 if f_len >= 0 else -1.0
        d = max(1.0, float(p.get("object_distance", 25.0)))
        h = max(0.5, float(p.get("object_height", 6.0)))
        denom = (1.0 / f_len) - (1.0 / d)
        if abs(denom) < 1e-4:
            d_img = 999.0
            k = -99.0
            h_img = -99.0
            is_real = True
            at_inf = True
        else:
            d_img = 1.0 / denom
            k = -d_img / d
            h_img = k * h
            is_real = d_img > 0
            at_inf = False
        lens_type = "hội tụ" if f_len > 0 else "phân kỳ"
        computed = {
            "image_distance": round(d_img, 2),
            "image_height": round(h_img, 2),
            "magnification": round(k, 2),
            "is_real": is_real,
            "at_infinity": at_inf,
            "lens_type": lens_type,
        }
        disp = label or f"Thấu kính {lens_type} (f={f_len:g}, d={d:g})"
        obj = PhysicsObject(
            id=oid,
            kind="optics",
            label=disp,
            params={"focal_length": f_len, "object_distance": d, "object_height": h},
            computed=computed,
            playing=False,
        )
        img_note = "ảnh ở vô cực" if at_inf else f"{'ảnh thật' if is_real else 'ảnh ảo'} d'={d_img:.1f}"
        return obj, ToastEvent(level="success", text=f"✓ {disp}: {img_note}")

    # electric_field
    raw_charges = charges or [
        {"q": 1.0, "x": -2.0, "y": 0.0, "z": 0.0},
        {"q": -1.0, "x": 2.0, "y": 0.0, "z": 0.0},
    ]
    parsed_charges = [
        {"q": float(c.get("q", 1.0)), "x": float(c.get("x", 0.0)), "y": float(c.get("y", 0.0)), "z": float(c.get("z", 0.0))}
        for c in raw_charges
    ]
    arrows: list[dict[str, Any]] = []
    grid_vals = [-3.5, -1.75, 0.0, 1.75, 3.5]
    for gx in grid_vals:
        for gy in grid_vals:
            for gz in (-1.5, 0.0, 1.5):
                # Skip points right on top of a charge
                if any(math.sqrt((gx - c["x"]) ** 2 + (gy - c["y"]) ** 2 + (gz - c["z"]) ** 2) < 0.75 for c in parsed_charges):
                    continue
                ex, ey, ez = 0.0, 0.0, 0.0
                for c in parsed_charges:
                    dx, dy, dz = gx - c["x"], gy - c["y"], gz - c["z"]
                    r2 = dx * dx + dy * dy + dz * dz
                    r = math.sqrt(r2)
                    factor = c["q"] / (r2 * r)
                    ex += factor * dx
                    ey += factor * dy
                    ez += factor * dz
                mag = math.sqrt(ex * ex + ey * ey + ez * ez)
                if mag < 1e-4:
                    continue
                length = min(0.95, 0.35 + 0.25 * math.log1p(mag * 4.0))
                arrows.append(
                    {
                        "start": [gx, gy, gz],
                        "dir": [round(ex / mag, 4), round(ey / mag, 4), round(ez / mag, 4)],
                        "length": round(length, 3),
                        "mag": round(mag, 3),
                    }
                )
    param_map = {"q1": parsed_charges[0]["q"]}
    if len(parsed_charges) > 1:
        param_map["q2"] = parsed_charges[1]["q"]
    disp = label or "Điện trường 3D"
    obj = PhysicsObject(
        id=oid,
        kind="electric_field",
        label=disp,
        params=param_map,
        computed={"charges": parsed_charges, "arrows": arrows},
        playing=False,
    )
    return obj, ToastEvent(level="success", text=f"✓ {disp} ({len(parsed_charges)} điện tích)")


def update_physics_param(obj: PhysicsObject, key: str, value: float) -> tuple[PhysicsObject, ToastEvent]:
    new_params = dict(obj.params)
    new_params[key] = float(value)

    if obj.kind == "forces":
        forces = [dict(f) for f in obj.computed.get("forces", [])]
        for idx, f in enumerate(forces):
            if key == f"f{idx+1}_mag":
                f["magnitude"] = max(0.1, float(value))
            elif key == f"f{idx+1}_ang":
                f["angle_deg"] = float(value)
        return build_physics_sim(kind="forces", forces=forces, obj_id=obj.id)

    if obj.kind == "electric_field":
        charges = [dict(c) for c in obj.computed.get("charges", [])]
        if key == "q1" and len(charges) >= 1:
            charges[0]["q"] = float(value)
        elif key == "q2" and len(charges) >= 2:
            charges[1]["q"] = float(value)
        return build_physics_sim(kind="electric_field", charges=charges, obj_id=obj.id)

    return build_physics_sim(kind=obj.kind, params=new_params, obj_id=obj.id)


def extract_physics_parameters(obj: PhysicsObject) -> list[ParameterSpec]:
    specs: list[ParameterSpec] = []
    if obj.kind == "projectile":
        defs = [
            ("v0", "Vận tốc ban đầu v₀", 1.0, 50.0, 0.5, "m/s"),
            ("angle_deg", "Góc ném α", 5.0, 85.0, 1.0, "°"),
            ("h0", "Độ cao ban đầu h₀", 0.0, 30.0, 0.5, "m"),
            ("g", "Gia tốc trọng trường g", 1.6, 20.0, 0.1, "m/s²"),
        ]
    elif obj.kind == "wave":
        defs = [
            ("amplitude", "Biên độ A", 0.2, 4.0, 0.1, "m"),
            ("wavelength", "Bước sóng λ", 1.0, 10.0, 0.2, "m"),
            ("frequency", "Tần số f", 0.2, 4.0, 0.1, "Hz"),
        ]
    elif obj.kind == "optics":
        defs = [
            ("focal_length", "Tiêu cự f", -30.0, 30.0, 1.0, "cm"),
            ("object_distance", "Khoảng cách vật d", 3.0, 50.0, 1.0, "cm"),
            ("object_height", "Chiều cao vật h", 1.0, 15.0, 0.5, "cm"),
        ]
    elif obj.kind == "forces":
        defs = []
        for idx, f in enumerate(obj.computed.get("forces", [])):
            fname = f.get("name", f"F{idx+1}")
            defs.append((f"f{idx+1}_mag", f"Độ lớn {fname}", 1.0, 30.0, 0.5, "N"))
            defs.append((f"f{idx+1}_ang", f"Góc {fname}", -180.0, 180.0, 1.0, "°"))
    else:
        defs = [
            ("q1", "Điện tích q₁", -5.0, 5.0, 0.5, "μC"),
            ("q2", "Điện tích q₂", -5.0, 5.0, 0.5, "μC"),
        ]
    for k, lbl, lo, hi, step, unit in defs:
        if k in obj.params:
            specs.append(
                ParameterSpec(
                    id=f"{obj.id}:{k}",
                    object_id=obj.id,
                    key=k,
                    label=lbl,
                    value=round(float(obj.params[k]), 2),
                    min=lo,
                    max=hi,
                    step=step,
                    unit=unit,
                )
            )
    return specs
