"""MiniCPM-o 5.5 adapters (Realtime Duplex WebSocket + OpenAI-compatible HTTP + Local fallback)."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import websockets

from app.config import Settings
from app.llm.base import AudioStreamSession, ToolCallback
from app.llm.local_parser import parse_local_stem
from app.llm.prompts import SYSTEM_PROMPT
from app.schemas.scene import SceneState
from app.schemas.tools import TOOL_DEFINITIONS, ToolCall, parse_tool_call

logger = logging.getLogger(__name__)


def _scene_brief(scene: SceneState) -> str:
    """Compact summary of active scene injected into model context."""
    parts = [f"mode={scene.coord_mode}", f"title={scene.title}"]
    if scene.solids:
        s = scene.solids[-1]
        parts.append(f"solid={s.name}({s.kind}) verts={list(s.vertices.keys())} constraints={s.constraints}")
    if scene.graphs:
        g_labels = [g.label for g in scene.graphs if g.kind != "axes"]
        parts.append(f"graphs={g_labels}")
    if scene.physics:
        parts.append(f"physics={[p.label for p in scene.physics]}")
    return "; ".join(parts)


class LocalAudioSession:
    """No-op PCM audio session used when running offline local parser mode."""

    def __init__(self, on_tools: ToolCallback, ambient_mode: bool = True) -> None:
        self.on_tools = on_tools
        self.ambient_mode = ambient_mode

    async def send_audio(self, pcm16_bytes: bytes) -> None:
        # Local mode uses browser SpeechRecognition transcript fallback or text bar
        return None

    async def commit(self) -> None:
        return None

    async def set_ambient(self, ambient: bool) -> None:
        self.ambient_mode = ambient

    async def close(self) -> None:
        return None


class LocalAdapter:
    name = "local"

    async def parse_text(
        self,
        text: str,
        scene_state: SceneState,
        ambient_mode: bool = False,
    ) -> list[ToolCall]:
        return parse_local_stem(text, scene_state, ambient_mode=ambient_mode)

    async def open_audio_session(
        self,
        scene_getter: Callable[[], SceneState],
        on_tools: ToolCallback,
        ambient_mode: bool = True,
    ) -> AudioStreamSession:
        return LocalAudioSession(on_tools=on_tools, ambient_mode=ambient_mode)


class MiniCPMRealtimeAudioSession:
    """Streams 16kHz PCM16 audio to MiniCPM-o 5.5 `/v1/realtime?duplex=1` (audio-only, no TTS)."""

    def __init__(
        self,
        ws_url: str,
        api_key: str,
        scene_getter: Callable[[], SceneState],
        on_tools: ToolCallback,
        ambient_mode: bool = True,
    ) -> None:
        self.ws_url = ws_url
        self.api_key = api_key
        self.scene_getter = scene_getter
        self.on_tools = on_tools
        self.ambient_mode = ambient_mode
        self._ws: Any = None
        self._recv_task: asyncio.Task[None] | None = None
        self._closed = False
        self._connected = False

    async def connect(self) -> None:
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            self._ws = await websockets.connect(
                self.ws_url,
                additional_headers=headers or None,
                max_size=16 * 1024 * 1024,
            )
            self._connected = True
            # Configure audio-only input + silent tool-calling (skip TTS to save VRAM & avoid interrupting teacher)
            await self._send_session_update()
            self._recv_task = asyncio.create_task(self._receive_loop())
            logger.info("Connected to MiniCPM-o realtime stream: %s", self.ws_url)
        except Exception as exc:
            logger.warning("Could not connect to MiniCPM-o realtime WS (%s): %s", self.ws_url, exc)
            self._connected = False

    async def _send_session_update(self) -> None:
        if not self._ws:
            return
        instructions = (
            f"{SYSTEM_PROMPT}\n"
            f"Chế độ hiện tại: {'SMART_AMBIENT' if self.ambient_mode else 'PUSH_TO_TALK'}.\n"
            f"Trạng thái bảng: {_scene_brief(self.scene_getter())}"
        )
        event = {
            "type": "session.update",
            "session": {
                "modalities": ["text"],  # silent visual-only output (no TTS)
                "instructions": instructions,
                "input_audio_format": "pcm16",
                "tools": TOOL_DEFINITIONS,
                "tool_choice": "auto",
                "turn_detection": {"type": "server_vad"} if self.ambient_mode else None,
            },
        }
        await self._ws.send(json.dumps(event))

    async def _receive_loop(self) -> None:
        try:
            async for raw in self._ws:
                if self._closed:
                    break
                if not isinstance(raw, str):
                    continue
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                mtype = msg.get("type", "")
                if mtype == "response.function_call_arguments.done":
                    fn_name = msg.get("name", "noop")
                    arg_str = msg.get("arguments", "{}")
                    try:
                        args = json.loads(arg_str) if isinstance(arg_str, str) else (arg_str or {})
                    except json.JSONDecodeError:
                        args = {}
                    call = parse_tool_call(fn_name, args)
                    await self.on_tools([call], None)
                elif mtype in (
                    "conversation.item.input_audio_transcription.completed",
                    "input_audio_transcription.completed",
                ):
                    transcript = (msg.get("transcript") or "").strip()
                    if transcript:
                        await self.on_tools([], transcript)
                elif mtype in ("response.text.done", "response.output_text.done"):
                    txt = (msg.get("text") or "").strip()
                    if txt:
                        # Some omni servers emit JSON tool payloads inside text events
                        extracted = _try_extract_json_tools(txt)
                        if extracted:
                            await self.on_tools(extracted, None)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.warning("MiniCPM-o WS receive loop ended: %s", exc)

    async def send_audio(self, pcm16_bytes: bytes) -> None:
        if not self._connected or not self._ws or self._closed:
            return
        b64 = base64.b64encode(pcm16_bytes).decode("ascii")
        try:
            await self._ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": b64}))
        except Exception:
            self._connected = False

    async def commit(self) -> None:
        if not self._connected or not self._ws or self._closed:
            return
        try:
            await self._ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
            await self._ws.send(json.dumps({"type": "response.create"}))
        except Exception:
            self._connected = False

    async def set_ambient(self, ambient: bool) -> None:
        self.ambient_mode = ambient
        if self._connected and self._ws:
            try:
                await self._send_session_update()
            except Exception:
                pass

    async def close(self) -> None:
        self._closed = True
        if self._recv_task:
            self._recv_task.cancel()
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass


def _try_extract_json_tools(text: str) -> list[ToolCall]:
    """Extract tool call dicts if a model emits inline JSON rather than native tool_calls."""
    text = text.strip()
    if not (text.startswith("{") or text.startswith("[")):
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return []
    items = parsed if isinstance(parsed, list) else [parsed]
    calls: list[ToolCall] = []
    for item in items:
        if isinstance(item, dict) and "name" in item:
            calls.append(parse_tool_call(str(item["name"]), item.get("arguments") or {}))
    return calls


class MiniCPMHttpAdapter:
    """OpenAI-compatible `/v1/chat/completions` adapter for MiniCPM-o 5.5."""

    def __init__(self, settings: Settings, name: str = "minicpm_http") -> None:
        self.settings = settings
        self.name = name

    async def parse_text(
        self,
        text: str,
        scene_state: SceneState,
        ambient_mode: bool = False,
    ) -> list[ToolCall]:
        url = f"{self.settings.minicpm_http_url.rstrip('/')}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.settings.minicpm_api_key:
            headers["Authorization"] = f"Bearer {self.settings.minicpm_api_key}"
        payload = {
            "model": self.settings.minicpm_model,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"{SYSTEM_PROMPT}\n"
                        f"Mode: {'SMART_AMBIENT' if ambient_mode else 'COMMAND'}.\n"
                        f"Scene: {_scene_brief(scene_state)}"
                    ),
                },
                {"role": "user", "content": text},
            ],
            "tools": [{"type": "function", "function": t["function"]} for t in TOOL_DEFINITIONS],
            "tool_choice": "auto",
        }
        try:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout_s) as client:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
            msg = data["choices"][0]["message"]
            tool_calls = msg.get("tool_calls") or []
            out: list[ToolCall] = []
            for tc in tool_calls:
                fn = tc.get("function") or {}
                fn_name = fn.get("name", "noop")
                raw_args = fn.get("arguments", "{}")
                args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                out.append(parse_tool_call(fn_name, args))
            if out:
                return out
            content = (msg.get("content") or "").strip()
            extracted = _try_extract_json_tools(content)
            if extracted:
                return extracted
        except Exception as exc:
            logger.warning("MiniCPM HTTP call failed, falling back to local parser: %s", exc)
        return parse_local_stem(text, scene_state, ambient_mode=ambient_mode)

    async def open_audio_session(
        self,
        scene_getter: Callable[[], SceneState],
        on_tools: ToolCallback,
        ambient_mode: bool = True,
    ) -> AudioStreamSession:
        return LocalAudioSession(on_tools=on_tools, ambient_mode=ambient_mode)


class MiniCPMRealtimeAdapter(MiniCPMHttpAdapter):
    """Full-duplex MiniCPM-o 5.5 adapter combining WS audio streaming + HTTP text fallback."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings=settings, name="minicpm_realtime")

    async def open_audio_session(
        self,
        scene_getter: Callable[[], SceneState],
        on_tools: ToolCallback,
        ambient_mode: bool = True,
    ) -> AudioStreamSession:
        session = MiniCPMRealtimeAudioSession(
            ws_url=self.settings.minicpm_ws_url,
            api_key=self.settings.minicpm_api_key,
            scene_getter=scene_getter,
            on_tools=on_tools,
            ambient_mode=ambient_mode,
        )
        await session.connect()
        return session


def create_adapter(settings: Settings) -> Any:
    if settings.model_backend == "minicpm_realtime":
        return MiniCPMRealtimeAdapter(settings)
    if settings.model_backend == "minicpm_http":
        return MiniCPMHttpAdapter(settings)
    return LocalAdapter()
