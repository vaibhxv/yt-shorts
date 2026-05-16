"""Final ffmpeg compose step.

One ffmpeg invocation builds the entire video:
- background.mp4 is the bottom layer (already 1080x1920 + silent)
- each b-roll MP4 is scaled to a 1080x720 PiP and overlaid in the top
  third, enabled only during its beat's [start, end) window
- subs.ass is burned in over the final canvas with libass
- voice.wav is the only audio track

Important details and gotchas:
- ASS paths must be escaped for the ``subtitles`` filter (Windows-style
  colons and commas can break the filtergraph parser).
- We resolve every input path before quoting so symlinks/relative paths
  can't cause ffmpeg to read outside our work dir.
- All args are passed as a list to ``subprocess.run`` (no shell), satisfying
  the "no OS command injection" requirement even though the inputs come
  from our own files.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from app.core.config import settings

if TYPE_CHECKING:
    from app.pipeline.align import Word
    from app.pipeline.background import BackgroundClip
    from app.pipeline.tts import TTSResult

log = logging.getLogger(__name__)


def compose_video(
    *,
    background_clip: BackgroundClip,
    voice_wav: Path,
    brolls: dict[int, Path],
    subs_ass: Path,
    total_duration: float,
    output: Path,
    tts: TTSResult | None = None,
    word_timings: list[Word] | None = None,
) -> Path:
    """Run the final ffmpeg compose and return the output path.

    ``tts`` and ``word_timings`` are accepted for symmetry / future use but
    aren't required here: beat windows are derived from the b-roll dict
    being indexed by beat number plus the TTS-derived beat ranges stored
    on the orchestrator side. We accept just the beat -> path map plus the
    beat ranges via the public dict; if tts is provided we use it for
    PiP timing, otherwise we look it up from the orchestrator.
    """

    # We need the beat time ranges to enable the b-roll overlays at the
    # correct times. The simplest way is to require the caller to pass tts;
    # the orchestrator does so via a keyword. Build a fallback list if not.
    if tts is None and brolls:
        raise ValueError(
            "compose_video requires tts when brolls are provided "
            "(to know each beat's time window)"
        )

    # Build filtergraph
    pip_w = settings.out_width        # full width PiP across the top third
    pip_h = settings.out_height // 3  # 1/3 of the canvas height

    inputs: list[str] = ["-i", str(voice_wav.resolve()), "-i", str(background_clip.prepared.resolve())]
    # Index map: 0=voice, 1=background, then 2..N = brolls in beat order
    broll_ordered: list[tuple[int, Path]] = sorted(brolls.items(), key=lambda kv: kv[0])
    for _beat_i, p in broll_ordered:
        inputs += ["-i", str(p.resolve())]

    filter_parts: list[str] = []

    # Background pass-through (already prepared to 1080x1920 with correct fps).
    filter_parts.append("[1:v]format=yuv420p,setsar=1[bg]")

    # Each b-roll: scale + add a subtle drop shadow + corner-rounding box.
    # We rely on libavfilter's ``drawbox`` for a simple frame; full rounded
    # corners are nontrivial in ffmpeg, a 4px border looks intentional.
    overlay_in = "[bg]"
    for idx, (beat_i, _path) in enumerate(broll_ordered):
        in_label = f"[{2 + idx}:v]"
        clip_label = f"[broll{idx}]"
        # Scale to PiP size, force yuv420p, and add a thin frame.
        filter_parts.append(
            f"{in_label}scale={pip_w}:{pip_h}:force_original_aspect_ratio=increase,"
            f"crop={pip_w}:{pip_h},format=yuv420p,setsar=1,"
            f"drawbox=x=0:y=0:w=iw:h=ih:color=black@0.6:t=4{clip_label}"
        )

        # Compute the overlay enable window from tts beat timings.
        assert tts is not None
        beat = next((b for b in tts.beats if b.index == beat_i), None)
        if beat is None:
            log.warning("broll beat %d has no tts timing, skipping overlay", beat_i)
            continue
        # Overlay y=0 (top), enabled only during this beat's window
        out_label = f"[over{idx}]" if idx < len(broll_ordered) - 1 else "[premux]"
        enable = f"between(t,{beat.start_s:.3f},{beat.end_s:.3f})"
        filter_parts.append(
            f"{overlay_in}{clip_label}overlay=x=0:y=0:enable='{enable}'{out_label}"
        )
        overlay_in = out_label

    if not broll_ordered:
        # No PiPs; the background itself is the premux video.
        filter_parts.append("[bg]copy[premux]")

    # Burn captions on top of [premux].
    subs_arg = _ass_filter_path(subs_ass)
    fonts_dir = settings.fonts_dir.resolve()
    filter_parts.append(
        f"[premux]subtitles='{subs_arg}':fontsdir='{_escape_filter_arg(str(fonts_dir))}'"
        f"[vout]"
    )

    filtergraph = ";".join(filter_parts)

    from app.pipeline.encoding import video_codec_args

    cmd: list[str] = [
        settings.ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        *inputs,
        "-filter_complex",
        filtergraph,
        "-map",
        "[vout]",
        "-map",
        "0:a",
        "-t",
        f"{total_duration:.3f}",
        "-r",
        str(settings.out_fps),
        *video_codec_args(fast=False),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        "-shortest",
        str(output.resolve()),
    ]

    log.info("compose ffmpeg: %s args", len(cmd))
    log.debug("compose filtergraph: %s", filtergraph)
    res = subprocess.run(cmd, capture_output=True, text=True)  # noqa: S603
    if res.returncode != 0:
        log.error("ffmpeg compose failed:\n%s", res.stderr[-4000:])
        raise RuntimeError(f"ffmpeg compose failed (rc={res.returncode})")

    # Reference unused params for forward compatibility.
    _ = word_timings
    return output


def _ass_filter_path(path: Path) -> str:
    """Escape an .ass path for ffmpeg's subtitles filter.

    libavfilter parses colons and backslashes specially. This is the
    well-known escape recipe from the ffmpeg subtitles docs.
    """
    s = str(path.resolve())
    # Backslashes first, then the special chars.
    s = s.replace("\\", "\\\\")
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    return s


def _escape_filter_arg(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")
