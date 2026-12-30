"""Headless FastAPI REST + WebSocket server for STEM Voice 3D.

- Serves headless Scene Graph REST & WebSocket APIs (/api/*, /ws/scene, /ws/audio)
- Hosts the compiled React/Three.js classroom viewer at `/` when frontend/dist exists
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import settings
from app.engine.session import SceneSession
from app.llm.minicpm_adapter import create_adapter
from app.schemas.scene import ToastEvent
from app.schemas.tools import ToolCall, parse_tool_call

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("stem-voice-3d")

app = FastAPI(title="STEM Voice 3D", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

adapter = create_adapter(settings)
session = SceneSession(model_backend=adapter.name, max_history=settings.max_history)


class CommandRequest(BaseModel):
    text: str
    ambient_mode: bool = False


class ToolRequest(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ParameterRequest(BaseModel):
    parameter_id: str
    value: float


class ViewRequest(BaseModel):
    textbook_dashed_hidden: bool | None = None
    solid_translucent: bool | None = None
    show_labels: bool | None = None
    show_measurements: bool | None = None
    show_axes: bool | None = None
    axes_dims: int | None = None
    projector_mode: bool | None = None


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "model_backend": adapter.name,
        "minicpm_ws_url": settings.minicpm_ws_url if adapter.name == "minicpm_realtime" else None,
        "subscribers": session.subscriber_count,
        "revision": session.state.revision,
    }


@app.get("/api/scene")
async def get_scene() -> dict[str, Any]:
    return session.state.model_dump()


@app.post("/api/command")
async def post_command(req: CommandRequest) -> dict[str, Any]:
    calls = await adapter.parse_text(req.text, session.state, ambient_mode=req.ambient_mode)
    toasts = await session.apply_tools(calls)
    return {
        "scene": session.state.model_dump(),
        "tool_calls": [c.model_dump() for c in calls],
        "toasts": [t.model_dump() for t in toasts],
    }


@app.post("/api/tool")
async def post_tool(req: ToolRequest) -> dict[str, Any]:
    try:
        call = parse_tool_call(req.name, req.arguments)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    toasts = await session.apply_tools([call])
    return {
        "scene": session.state.model_dump(),
        "toasts": [t.model_dump() for t in toasts],
    }


@app.post("/api/parameter")
async def post_parameter(req: ParameterRequest) -> dict[str, Any]:
    state, toasts = await session.set_parameter(req.parameter_id, req.value)
    return {"scene": state.model_dump(), "toasts": [t.model_dump() for t in toasts]}


@app.post("/api/view")
async def post_view(req: ViewRequest) -> dict[str, Any]:
    state = await session.update_view(req.model_dump(exclude_none=True))
    return {"scene": state.model_dump()}


@app.post("/api/undo")
async def post_undo() -> dict[str, Any]:
    state, toasts = await session.undo()
    return {"scene": state.model_dump(), "toasts": [t.model_dump() for t in toasts]}


@app.post("/api/redo")
async def post_redo() -> dict[str, Any]:
    state, toasts = await session.redo()
    return {"scene": state.model_dump(), "toasts": [t.model_dump() for t in toasts]}


@app.post("/api/clear")
async def post_clear() -> dict[str, Any]:
    state, toasts = await session.clear()
    return {"scene": state.model_dump(), "toasts": [t.model_dump() for t in toasts]}


@app.websocket("/ws/scene")
async def ws_scene(ws: WebSocket) -> None:
    await ws.accept()
    await session.subscribe(ws)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            mtype = msg.get("type")
            if mtype == "command":
                text = str(msg.get("text", ""))
                ambient = bool(msg.get("ambient_mode", False))
                calls = await adapter.parse_text(text, session.state, ambient_mode=ambient)
                await session.apply_tools(calls)
            elif mtype == "parameter":
                await session.set_parameter(str(msg.get("parameter_id", "")), float(msg.get("value", 0.0)))
            elif mtype == "view":
                await session.update_view(msg.get("options") or {})
            elif mtype == "undo":
                await session.undo()
            elif mtype == "redo":
                await session.redo()
            elif mtype == "clear":
                await session.clear()
            elif mtype == "tool":
                call = parse_tool_call(str(msg.get("name", "noop")), msg.get("arguments") or {})
                await session.apply_tools([call])
            elif mtype == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        session.unsubscribe(ws)
    except Exception:
        session.unsubscribe(ws)


@app.websocket("/ws/audio")
async def ws_audio(ws: WebSocket) -> None:
    await ws.accept()

    async def on_tools(calls: list[ToolCall], transcript: str | None) -> None:
        if transcript:
            await session.broadcast({"type": "transcript", "text": transcript})
        if calls:
            await session.apply_tools(calls)

    audio_sess = await adapter.open_audio_session(
        scene_getter=lambda: session.state,
        on_tools=on_tools,
        ambient_mode=True,
    )
    await ws.send_json({"type": "audio_ready", "backend": adapter.name})
    try:
        while True:
            packet = await ws.receive()
            if packet.get("type") == "websocket.disconnect":
                break
            if "bytes" in packet and packet["bytes"] is not None:
                await audio_sess.send_audio(packet["bytes"])
            elif "text" in packet and packet["text"] is not None:
                try:
                    msg = json.loads(packet["text"])
                except json.JSONDecodeError:
                    continue
                mtype = msg.get("type")
                if mtype == "mode":
                    await audio_sess.set_ambient(bool(msg.get("ambient", True)))
                elif mtype == "commit":
                    await audio_sess.commit()
                elif mtype == "transcript_fallback":
                    text = str(msg.get("text", "")).strip()
                    ambient = bool(msg.get("ambient", True))
                    if text:
                        await session.broadcast({"type": "transcript", "text": text})
                        calls = await adapter.parse_text(text, session.state, ambient_mode=ambient)
                        await session.apply_tools(calls)
    except WebSocketDisconnect:
        pass
    finally:
        await audio_sess.close()


# Host compiled React/Three.js viewer from the same origin (zero-setup Colab tunnel!)
def _mount_static(static_dir: Path) -> None:
    if not static_dir.exists() or not (static_dir / "index.html").exists():
        logger.info("Frontend dist not found at %s (running headless API only).", static_dir)
        return
    assets_dir = static_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    async def serve_index() -> FileResponse:
        return FileResponse(str(static_dir / "index.html"))

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = static_dir / full_path
        if candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(static_dir / "index.html"))


_mount_static(settings.static_dir)
