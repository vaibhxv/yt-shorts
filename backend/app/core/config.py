"""Runtime configuration loaded from environment.

Kept dependency-free (no pydantic-settings) so the API can boot in test
environments without optional packages.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _env(name: str, default: str) -> str:
    v = os.environ.get(name)
    return v if v is not None and v != "" else default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    backend_root: Path = BACKEND_ROOT
    assets_dir: Path = BACKEND_ROOT / "assets"
    backgrounds_dir: Path = BACKEND_ROOT / "assets" / "backgrounds"
    fonts_dir: Path = BACKEND_ROOT / "assets" / "fonts"
    outputs_dir: Path = BACKEND_ROOT / "outputs"
    tmp_dir: Path = BACKEND_ROOT / "tmp"
    db_path: Path = BACKEND_ROOT / "data.sqlite"

    # External binaries.
    ffmpeg_bin: str = _env("FFMPEG_BIN", "ffmpeg")
    ffprobe_bin: str = _env("FFPROBE_BIN", "ffprobe")

    # Output canvas.
    out_width: int = 1080
    out_height: int = 1920
    out_fps: int = 30

    # B-roll (stock-footage) knobs. We fetch short clips from Pexels and
    # overlay them as PiP in the top third. Empty key disables the feature.
    pexels_api_key: str = _env("PEXELS_API_KEY", "")
    pexels_api_base: str = _env("PEXELS_API_BASE", "https://api.pexels.com")
    broll_max_bytes: int = _env_int("BROLL_MAX_BYTES", 60 * 1024 * 1024)  # 60 MiB
    broll_request_timeout_s: int = _env_int("BROLL_REQUEST_TIMEOUT_S", 30)
    broll_min_duration_s: float = 4.0

    # WhisperX: 'small' is the sweet spot for 6 GB cards (RTX 2060/2070).
    whisper_model: str = _env("WHISPER_MODEL", "small")

    # Encoder: 'auto' picks h264_nvenc when USE_NVENC=1 (NVIDIA only) else
    # libx264. 'libx264' or 'h264_nvenc' force an explicit encoder.
    video_encoder: str = _env("VIDEO_ENCODER", "auto")
    use_nvenc: bool = _env_bool("USE_NVENC", False)

    # Server.
    cors_origin: str = _env("CORS_ORIGIN", "http://localhost:5173")
    worker_concurrency: int = _env_int("WORKER_CONCURRENCY", 1)


settings = Settings()


def ensure_dirs() -> None:
    for d in (
        settings.assets_dir,
        settings.backgrounds_dir,
        settings.fonts_dir,
        settings.outputs_dir,
        settings.tmp_dir,
    ):
        d.mkdir(parents=True, exist_ok=True)
