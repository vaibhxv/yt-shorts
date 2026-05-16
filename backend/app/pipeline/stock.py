"""B-roll via Pexels Videos API.

Replaces the LTX-2.3 local diffusion path: on a 6 GB GPU (RTX 2060) local
text-to-video is impractical, and stock footage is what most faceless
YouTube Shorts use anyway. The user-supplied ``broll_prompt`` is treated
as a search query; we pick the best portrait/landscape clip and download
it to a job-local file for ffmpeg to overlay.

Design constraints:
- All HTTP calls are bounded by a timeout and a hard byte cap (see
  ``settings.broll_max_bytes``) to prevent runaway downloads.
- The API key lives only in process env (loaded into settings); it is
  never logged and never echoed in errors.
- Output filenames are derived from the beat index, not from the query
  (which is untrusted user input).
- If the API key is missing or any single request fails, that beat's
  b-roll is silently skipped; the rest of the video still renders.

Pexels free tier: 200 requests/hour, 20,000/month. Sign up at
https://www.pexels.com/api/ to get a key.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Optional, TYPE_CHECKING

import httpx

from app.core.config import settings
from app.core.schemas import ScriptRequest

if TYPE_CHECKING:
    from app.pipeline.tts import TTSResult

log = logging.getLogger(__name__)

_PEXELS_SEARCH_PATH = "/videos/search"


def fetch_brolls(
    script: ScriptRequest,
    tts: "TTSResult | None",
    work: Path,
    on_complete: Optional[Callable[[int], None]] = None,
) -> dict[int, Path]:
    """Fetch + download a stock clip per beat that has a broll_prompt.

    Returns ``{beat_index: local_mp4_path}``. Beats whose fetch failed or
    that have no prompt are absent from the result.
    """

    api_key = settings.pexels_api_key
    targets: list[tuple[int, str]] = [
        (i, beat.broll_prompt)
        for i, beat in enumerate(script.beats)
        if beat.broll_prompt
    ]
    if not targets:
        return {}

    if not api_key:
        log.info("PEXELS_API_KEY not set; skipping b-roll for %d beat(s)", len(targets))
        return {}

    out_dir = work / "broll"
    out_dir.mkdir(parents=True, exist_ok=True)

    timeout = httpx.Timeout(settings.broll_request_timeout_s)
    headers = {
        "Authorization": api_key,
        "Accept": "application/json",
        "User-Agent": "ytshorts-gen/0.1",
    }

    produced: dict[int, Path] = {}
    with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True) as client:
        for idx, (beat_i, query) in enumerate(targets):
            out_file = out_dir / f"beat_{beat_i:03d}.mp4"
            try:
                video_url = _search_best_clip(client, query)
                if not video_url:
                    log.warning("no Pexels result for beat %d query=%r", beat_i, query)
                else:
                    _download_capped(client, video_url, out_file, settings.broll_max_bytes)
                    if out_file.is_file() and out_file.stat().st_size > 0:
                        produced[beat_i] = out_file
                    else:
                        log.warning("downloaded empty file for beat %d", beat_i)
            except httpx.HTTPError as e:
                log.warning("HTTP error fetching b-roll for beat %d: %s", beat_i, e)
            except _DownloadTooLarge as e:
                log.warning("b-roll for beat %d exceeded size cap: %s", beat_i, e)
            except Exception:  # noqa: BLE001
                log.exception("unexpected error fetching b-roll for beat %d", beat_i)
            finally:
                if on_complete is not None:
                    try:
                        on_complete(idx)
                    except Exception:  # noqa: BLE001
                        log.exception("on_complete callback raised")

    _ = tts  # kept for symmetry with the old LTX signature
    return produced


class _DownloadTooLarge(Exception):
    pass


def _search_best_clip(client: httpx.Client, query: str) -> Optional[str]:
    """Hit Pexels' search endpoint and return the best video URL.

    "Best" means: portrait orientation when available (matches our 9:16
    canvas), at least ``broll_min_duration_s`` long, smallest file that's
    still >= 720p wide. Falls back to landscape if no portrait results.
    """
    url = settings.pexels_api_base.rstrip("/") + _PEXELS_SEARCH_PATH

    # Try portrait first.
    portrait = _query_videos(client, url, query, orientation="portrait")
    chosen = _pick_video(portrait)
    if chosen is None:
        landscape = _query_videos(client, url, query, orientation="landscape")
        chosen = _pick_video(landscape)
    return chosen


def _query_videos(
    client: httpx.Client, url: str, query: str, *, orientation: str
) -> list[dict]:
    params = {
        "query": query,
        "per_page": 10,
        "orientation": orientation,
        "size": "medium",
    }
    res = client.get(url, params=params)
    res.raise_for_status()
    body = res.json()
    videos = body.get("videos") or []
    if not isinstance(videos, list):
        return []
    return videos


def _pick_video(videos: list[dict]) -> Optional[str]:
    candidates: list[tuple[int, int, str]] = []  # (width_diff, size_proxy, url)
    for v in videos:
        duration = float(v.get("duration") or 0)
        if duration < settings.broll_min_duration_s:
            continue
        files = v.get("video_files") or []
        for f in files:
            link = f.get("link")
            w = int(f.get("width") or 0)
            h = int(f.get("height") or 0)
            file_type = (f.get("file_type") or "").lower()
            if not link or not file_type.startswith("video/mp4"):
                continue
            if w < 640 or h < 360:
                continue
            # Prefer ~720p width; smaller files download faster on free tier.
            width_diff = abs(w - 720)
            size_proxy = w * h
            candidates.append((width_diff, size_proxy, link))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][2]


def _download_capped(
    client: httpx.Client, url: str, out: Path, max_bytes: int
) -> None:
    """Stream a URL to disk with a hard byte cap.

    httpx is used in streaming mode so we never buffer the whole file in
    memory. We abort and delete the partial file if the cap is breached.
    """
    written = 0
    tmp = out.with_suffix(out.suffix + ".part")
    try:
        with client.stream("GET", url) as resp:
            resp.raise_for_status()
            # Pexels CDN returns Content-Length; reject early if obviously too big.
            cl = resp.headers.get("content-length")
            if cl is not None:
                try:
                    if int(cl) > max_bytes:
                        raise _DownloadTooLarge(f"content-length={cl} > {max_bytes}")
                except ValueError:
                    pass
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    written += len(chunk)
                    if written > max_bytes:
                        raise _DownloadTooLarge(
                            f"exceeded cap after {written} bytes (cap={max_bytes})"
                        )
                    fh.write(chunk)
        tmp.replace(out)
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise
