"""Shared ffmpeg encoder selection.

Centralises the libx264 vs h264_nvenc decision so background prep and final
compose stay in sync. NVENC dramatically shortens compose time on NVIDIA
GPUs (a 2060 will easily 4x its compose speed).

Selection rules:
- VIDEO_ENCODER=libx264  -> always libx264
- VIDEO_ENCODER=h264_nvenc -> always NVENC
- VIDEO_ENCODER=auto (default):
    USE_NVENC=1 -> h264_nvenc
    otherwise   -> libx264

NVENC quality is controlled with -cq (similar role to CRF for libx264). We
use 19 to match libx264 CRF 19 in visual terms.
"""

from __future__ import annotations

from app.core.config import settings


def use_nvenc() -> bool:
    enc = settings.video_encoder.strip().lower()
    if enc == "libx264":
        return False
    if enc == "h264_nvenc":
        return True
    # auto
    return bool(settings.use_nvenc)


def video_codec_args(*, fast: bool = False) -> list[str]:
    """Return the encoder flag block. ``fast`` picks lower-quality presets
    for intermediate passes (e.g., background prep)."""

    if use_nvenc():
        preset = "p4" if fast else "p5"  # p1=fastest, p7=slowest
        return [
            "-c:v",
            "h264_nvenc",
            "-preset",
            preset,
            "-rc",
            "vbr",
            "-cq",
            "20" if fast else "19",
            "-b:v",
            "0",
            "-pix_fmt",
            "yuv420p",
            "-profile:v",
            "high",
        ]
    preset = "veryfast" if fast else "medium"
    return [
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        "20" if fast else "19",
        "-pix_fmt",
        "yuv420p",
        "-profile:v",
        "high",
        "-level",
        "4.1",
    ]
