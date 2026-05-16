"""Pydantic models for the public API.

Strict validation is essential because every downstream step (ffmpeg, the
LTX-2.3 subprocess, the file system) trusts these values. We rely on enums
and length caps so untrusted input can never escape into a shell, a file
path, or a runaway model invocation.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class VideoType(str, Enum):
    EXPLAINER = "explainer"
    CLIPPING = "clipping"


class BackgroundTheme(str, Enum):
    MINECRAFT = "minecraft"
    SUBWAY = "subway"
    GTA = "gta"


class CaptionStyle(str, Enum):
    TIKTOK_BOLD_CENTER = "tiktok_bold_center"
    TIKTOK_BOLD_BOTTOM = "tiktok_bold_bottom"


# Kokoro voice IDs that we explicitly support. Kept as a closed allow-list
# so unknown voices can't be passed through and break TTS at runtime.
KOKORO_VOICES = (
    "af_heart",
    "af_bella",
    "af_nicole",
    "am_adam",
    "am_michael",
    "bf_emma",
    "bm_george",
)
KokoroVoice = Annotated[str, Field(pattern=rf"^({'|'.join(KOKORO_VOICES)})$")]


class Beat(BaseModel):
    """One spoken segment of the script."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, Field(min_length=1, max_length=280)]
    broll_prompt: Annotated[str | None, Field(default=None, max_length=500)] = None

    @field_validator("text")
    @classmethod
    def _strip_control_chars(cls, v: str) -> str:
        # Strip ASCII control chars (except whitespace) that could mess up
        # subtitle rendering and forced alignment.
        cleaned = "".join(c for c in v if c >= " " or c in "\t\n")
        cleaned = cleaned.strip()
        if not cleaned:
            raise ValueError("text cannot be blank after stripping")
        return cleaned

    @field_validator("broll_prompt")
    @classmethod
    def _normalize_broll(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = "".join(c for c in v if c >= " " or c in "\t\n").strip()
        return cleaned or None


class ScriptRequest(BaseModel):
    """Top-level input to POST /api/jobs."""

    model_config = ConfigDict(extra="forbid")

    type: VideoType
    title: Annotated[str, Field(min_length=1, max_length=120)]
    voice: KokoroVoice = "af_heart"
    background: BackgroundTheme
    caption_style: CaptionStyle = CaptionStyle.TIKTOK_BOLD_CENTER
    beats: Annotated[list[Beat], Field(min_length=1, max_length=20)]

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str) -> str:
        cleaned = "".join(c for c in v if c >= " " or c in "\t").strip()
        if not cleaned:
            raise ValueError("title cannot be blank")
        return cleaned


class JobStatusValue(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class JobProgressStep(str, Enum):
    QUEUED = "queued"
    TTS = "tts"
    ALIGN = "align"
    BROLL = "broll"
    BACKGROUND = "background"
    CAPTIONS = "captions"
    COMPOSE = "compose"
    DONE = "done"


class JobStatus(BaseModel):
    id: str
    status: JobStatusValue
    step: JobProgressStep
    progress: Annotated[float, Field(ge=0.0, le=1.0)]
    message: str = ""
    error: str | None = None
    created_at: datetime
    updated_at: datetime
    has_video: bool = False


class JobCreated(BaseModel):
    id: str
    status: Literal[JobStatusValue.PENDING] = JobStatusValue.PENDING
