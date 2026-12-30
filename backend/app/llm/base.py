"""Protocol for pluggable omni-modal inference backends."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from app.schemas.scene import SceneState
from app.schemas.tools import ToolCall

ToolCallback = Callable[[list[ToolCall], str | None], Awaitable[None]]


class AudioStreamSession(Protocol):
    async def send_audio(self, pcm16_bytes: bytes) -> None: ...
    async def commit(self) -> None: ...
    async def set_ambient(self, ambient: bool) -> None: ...
    async def close(self) -> None: ...


class OmniModelAdapter(Protocol):
    name: str

    async def parse_text(
        self,
        text: str,
        scene_state: SceneState,
        ambient_mode: bool = False,
    ) -> list[ToolCall]: ...

    async def open_audio_session(
        self,
        scene_getter: Callable[[], SceneState],
        on_tools: ToolCallback,
        ambient_mode: bool = True,
    ) -> AudioStreamSession: ...
