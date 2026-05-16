"""Gameplay background clip picker.

Picks a random MP4 from ``assets/backgrounds/{theme}``, seeks to a random
start offset, loops it to match the voiceover duration, and produces a
prepared 1080x1920 H.264 silent clip ready to be the bottom layer of the
final compose.

Doing this as a discrete prep pass (rather than inside the compose
filtergraph) keeps the final ffmpeg command simpler and avoids ``stream_loop``
edge cases with mismatched input formats.
"""

from __future__ import annotations

import json
import logging
import random
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.core.schemas import ScriptRequest

log = logging.getLogger(__name__)

_VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".m4v")


@dataclass(frozen=True)
class BackgroundClip:
    source: Path
    prepared: Path
    duration_s: float


def prepare_background(
    script: ScriptRequest, target_duration_s: float, work: Path
) -> BackgroundClip:
    """Pick + prepare the background clip; return the prepared path."""

    theme = script.background.value
    theme_dir = settings.backgrounds_dir / theme
    if not theme_dir.is_dir():
        raise RuntimeError(f"Background theme directory missing: {theme_dir}")

    # Resolve and ensure the chosen path stays under the theme dir (defense
    # in depth even though the theme value is enum-validated).
    candidates: list[Path] = []
    theme_root = theme_dir.resolve()
    for p in sorted(theme_dir.iterdir()):
        if not p.is_file() or p.suffix.lower() not in _VIDEO_EXTS:
            continue
        rp = p.resolve()
        try:
            rp.relative_to(theme_root)
        except ValueError:
            continue
        candidates.append(rp)

    if not candidates:
        raise RuntimeError(
            f"No background clips found in {theme_dir}. "
            "Drop at least one MP4 (>= 60s) into that folder."
        )

    source = random.choice(candidates)
    src_duration = _probe_duration(source)
    log.info("background source=%s duration=%.1fs", source.name, src_duration)

    # Random start; leave at least 5 s of tail so the seek lands cleanly.
    max_start = max(0.0, src_duration - 5.0)
    start_offset = random.uniform(0.0, max_start)

    prepared = work / "background.mp4"
    _render_background(
        source=source,
        start_offset_s=start_offset,
        target_duration_s=target_duration_s,
        output=prepared,
    )

    return BackgroundClip(
        source=source, prepared=prepared, duration_s=target_duration_s
    )


def _probe_duration(path: Path) -> float:
    cmd = [
        settings.ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    res = subprocess.run(cmd, check=True, capture_output=True, text=True)  # noqa: S603
    try:
        info = json.loads(res.stdout)
        return float(info["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"ffprobe gave no duration for {path}") from exc


def _render_background(
    *,
    source: Path,
    start_offset_s: float,
    target_duration_s: float,
    output: Path,
) -> None:
    """Render the prepared background clip.

    - ``-ss`` before ``-i`` for fast input seek
    - ``-stream_loop -1`` loops the input as many times as needed
    - filter scales to fill 1080x1920 (cover) then center-crops
    - audio is dropped (-an) since Kokoro provides the only audio track
    """

    w = settings.out_width
    h = settings.out_height
    fps = settings.out_fps

    vf = (
        f"scale='if(gt(a,{w}/{h}),-2,{w})':'if(gt(a,{w}/{h}),{h},-2)',"
        f"crop={w}:{h},"
        f"fps={fps},"
        f"setsar=1"
    )

    from app.pipeline.encoding import video_codec_args

    cmd = [
        settings.ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-stream_loop",
        "-1",
        "-ss",
        f"{start_offset_s:.3f}",
        "-i",
        str(source),
        "-t",
        f"{target_duration_s:.3f}",
        "-an",
        "-vf",
        vf,
        *video_codec_args(fast=True),
        "-movflags",
        "+faststart",
        str(output),
    ]
    log.debug("background ffmpeg: %s", " ".join(cmd))
    subprocess.run(cmd, check=True)  # noqa: S603
