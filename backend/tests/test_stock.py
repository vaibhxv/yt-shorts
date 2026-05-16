"""Stock-footage (Pexels) fetcher tests.

We exercise the pure helpers directly (_pick_video) and mock httpx for the
end-to-end paths (search + download). No network is hit; respx ensures the
test suite stays hermetic.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import httpx
import pytest
import respx

from app.core.schemas import (
    BackgroundTheme,
    Beat,
    CaptionStyle,
    ScriptRequest,
    VideoType,
)


def _reload_stock(isolated_settings):
    # We mutate settings.pexels_api_key inside tests; pop the module so the
    # next import re-binds against the current settings.
    sys.modules.pop("app.pipeline.stock", None)
    return importlib.import_module("app.pipeline.stock")


def _script_with_prompts() -> ScriptRequest:
    return ScriptRequest(
        type=VideoType.EXPLAINER,
        title="t",
        voice="af_heart",
        background=BackgroundTheme.MINECRAFT,
        caption_style=CaptionStyle.TIKTOK_BOLD_CENTER,
        beats=[
            Beat(text="first", broll_prompt="colosseum"),
            Beat(text="second"),  # no prompt -> no fetch
            Beat(text="third", broll_prompt="medieval ruins"),
        ],
    )


def test_skip_when_no_api_key(isolated_settings, tmp_path: Path) -> None:
    stock = _reload_stock(isolated_settings)
    # Default settings have empty pexels_api_key.
    assert isolated_settings.pexels_api_key == ""
    out = stock.fetch_brolls(_script_with_prompts(), None, tmp_path)
    assert out == {}


def test_skip_when_no_prompts(isolated_settings, tmp_path: Path) -> None:
    stock = _reload_stock(isolated_settings)
    script = ScriptRequest(
        type=VideoType.EXPLAINER,
        title="t",
        voice="af_heart",
        background=BackgroundTheme.MINECRAFT,
        caption_style=CaptionStyle.TIKTOK_BOLD_CENTER,
        beats=[Beat(text="just text")],
    )
    out = stock.fetch_brolls(script, None, tmp_path)
    assert out == {}


def test_pick_video_prefers_720p_mp4_with_min_duration(isolated_settings) -> None:
    stock = _reload_stock(isolated_settings)
    videos = [
        {
            "duration": 2,  # too short, filtered
            "video_files": [
                {"link": "https://x/too-short.mp4", "width": 1280, "height": 720, "file_type": "video/mp4"}
            ],
        },
        {
            "duration": 12,
            "video_files": [
                {"link": "https://x/4k.mp4", "width": 3840, "height": 2160, "file_type": "video/mp4"},
                {"link": "https://x/720.mp4", "width": 1280, "height": 720, "file_type": "video/mp4"},
                {"link": "https://x/web.webm", "width": 1280, "height": 720, "file_type": "video/webm"},
                {"link": "https://x/small.mp4", "width": 320, "height": 180, "file_type": "video/mp4"},
            ],
        },
    ]
    # 720p (width_diff=560 from 720 target) actually loses to 4k (width_diff=3120).
    # Wait, abs(1280-720)=560, abs(3840-720)=3120, abs(320-720)=400. So 'small' wins
    # but it's filtered by min width 640. So 720 wins. Verify.
    chosen = stock._pick_video(videos)
    assert chosen == "https://x/720.mp4"


def test_pick_video_returns_none_when_no_candidates(isolated_settings) -> None:
    stock = _reload_stock(isolated_settings)
    assert stock._pick_video([]) is None
    assert (
        stock._pick_video(
            [
                {
                    "duration": 10,
                    "video_files": [
                        {"link": "x", "width": 320, "height": 180, "file_type": "video/mp4"}
                    ],
                }
            ]
        )
        is None
    )


@respx.mock
def test_fetch_brolls_happy_path(isolated_settings, tmp_path: Path) -> None:
    # Inject an API key into the live settings.
    from app.core import config

    config.settings = config.Settings(
        **{**config.settings.__dict__, "pexels_api_key": "TEST_KEY"}
    )
    stock = _reload_stock(isolated_settings)

    # Mock the search response for any portrait query.
    search_route = respx.get("https://api.pexels.com/videos/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "videos": [
                    {
                        "duration": 10,
                        "video_files": [
                            {
                                "link": "https://cdn.pexels.com/clip-720.mp4",
                                "width": 1280,
                                "height": 720,
                                "file_type": "video/mp4",
                            }
                        ],
                    }
                ]
            },
        )
    )
    # Mock the actual MP4 download with a tiny payload.
    payload = b"\x00\x00\x00\x20ftypisom" + b"x" * 1024
    download_route = respx.get("https://cdn.pexels.com/clip-720.mp4").mock(
        return_value=httpx.Response(200, content=payload)
    )

    out = stock.fetch_brolls(_script_with_prompts(), None, tmp_path)

    assert search_route.called
    assert download_route.called
    # Two beats had prompts -> two files.
    assert set(out.keys()) == {0, 2}
    for path in out.values():
        assert path.exists()
        assert path.stat().st_size == len(payload)


@respx.mock
def test_fetch_brolls_enforces_size_cap(isolated_settings, tmp_path: Path) -> None:
    from app.core import config

    config.settings = config.Settings(
        **{
            **config.settings.__dict__,
            "pexels_api_key": "TEST_KEY",
            "broll_max_bytes": 256,  # very small cap
        }
    )
    stock = _reload_stock(isolated_settings)

    respx.get("https://api.pexels.com/videos/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "videos": [
                    {
                        "duration": 10,
                        "video_files": [
                            {
                                "link": "https://cdn.pexels.com/oversize.mp4",
                                "width": 1280,
                                "height": 720,
                                "file_type": "video/mp4",
                            }
                        ],
                    }
                ]
            },
        )
    )
    # Server claims content-length larger than cap; should abort before bytes
    # are written.
    respx.get("https://cdn.pexels.com/oversize.mp4").mock(
        return_value=httpx.Response(
            200,
            content=b"x" * 4096,
            headers={"content-length": "4096"},
        )
    )

    script = ScriptRequest(
        type=VideoType.EXPLAINER,
        title="t",
        voice="af_heart",
        background=BackgroundTheme.MINECRAFT,
        caption_style=CaptionStyle.TIKTOK_BOLD_CENTER,
        beats=[Beat(text="x", broll_prompt="anything")],
    )
    out = stock.fetch_brolls(script, None, tmp_path)
    assert out == {}
    # The .part file should have been cleaned up.
    broll_dir = tmp_path / "broll"
    leftovers = [p for p in broll_dir.iterdir() if p.suffix == ".part"]
    assert leftovers == []


@respx.mock
def test_fetch_brolls_swallows_search_errors(isolated_settings, tmp_path: Path) -> None:
    from app.core import config

    config.settings = config.Settings(
        **{**config.settings.__dict__, "pexels_api_key": "TEST_KEY"}
    )
    stock = _reload_stock(isolated_settings)

    respx.get("https://api.pexels.com/videos/search").mock(
        return_value=httpx.Response(500, json={"error": "boom"})
    )

    out = stock.fetch_brolls(_script_with_prompts(), None, tmp_path)
    # Errors on stock are tolerated; we return nothing rather than failing
    # the whole job.
    assert out == {}


def test_api_key_never_logged(isolated_settings, tmp_path: Path, caplog) -> None:
    """The Pexels key must never appear in log records."""
    from app.core import config

    secret = "TOTALLY_SECRET_KEY"
    config.settings = config.Settings(
        **{**config.settings.__dict__, "pexels_api_key": secret}
    )
    stock = _reload_stock(isolated_settings)

    # Pure unit invocation that exercises the log path for missing prompts.
    script = ScriptRequest(
        type=VideoType.EXPLAINER,
        title="t",
        voice="af_heart",
        background=BackgroundTheme.MINECRAFT,
        caption_style=CaptionStyle.TIKTOK_BOLD_CENTER,
        beats=[Beat(text="just text")],
    )
    with caplog.at_level("DEBUG"):
        stock.fetch_brolls(script, None, tmp_path)
    for rec in caplog.records:
        assert secret not in rec.getMessage()


@pytest.fixture(autouse=True)
def _reset_stock_module():
    """Ensure each test starts with a fresh stock module so re-imports pick
    up the latest settings."""
    yield
    sys.modules.pop("app.pipeline.stock", None)
