"""Configuration for STEM Voice 3D backend."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

BACKEND_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseModel):
    """Runtime settings loaded from environment variables."""

    model_backend: Literal["local", "minicpm_realtime", "minicpm_http"] = Field(
        default="local"
    )
    minicpm_ws_url: str = Field(default="ws://127.0.0.1:8099/v1/realtime?duplex=1")
    minicpm_http_url: str = Field(default="http://127.0.0.1:8099/v1")
    minicpm_model: str = Field(default="openbmb/MiniCPM-o-5_5")
    minicpm_api_key: str = Field(default="")
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    static_dir: Path = Field(default=PROJECT_ROOT / "frontend" / "dist")
    max_history: int = Field(default=50)
    request_timeout_s: float = Field(default=15.0)

    @classmethod
    def from_env(cls) -> "Settings":
        raw_backend = os.getenv("MODEL_BACKEND", "local").strip().lower()
        if raw_backend not in ("local", "minicpm_realtime", "minicpm_http"):
            raw_backend = "local"
        static_env = os.getenv("STATIC_DIR")
        static_dir = Path(static_env) if static_env else (PROJECT_ROOT / "frontend" / "dist")
        try:
            port = int(os.getenv("PORT", "8000"))
        except ValueError:
            port = 8000
        return cls(
            model_backend=raw_backend,  # type: ignore[arg-type]
            minicpm_ws_url=os.getenv(
                "MINICPM_WS_URL", "ws://127.0.0.1:8099/v1/realtime?duplex=1"
            ),
            minicpm_http_url=os.getenv("MINICPM_HTTP_URL", "http://127.0.0.1:8099/v1"),
            minicpm_model=os.getenv("MINICPM_MODEL", "openbmb/MiniCPM-o-5_5"),
            minicpm_api_key=os.getenv("MINICPM_API_KEY", ""),
            host=os.getenv("HOST", "0.0.0.0"),
            port=port,
            static_dir=static_dir,
        )


settings = Settings.from_env()
