"""Path-traversal guard for the video download route."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

from fastapi.testclient import TestClient


def _client(isolated_settings):
    for mod in ["app.api.jobs", "app.main"]:
        sys.modules.pop(mod, None)
    main = importlib.import_module("app.main")
    return TestClient(main.app), isolated_settings


def test_traversal_in_job_id_rejected(isolated_settings) -> None:
    client, _ = _client(isolated_settings)
    with client:
        # Job id regex only allows lowercase hex of length 32.
        r = client.get("/api/jobs/" + "a" * 31)  # short
        assert r.status_code == 400
        r = client.get("/api/jobs/" + "ZZZZ" * 8)  # uppercase / not hex
        assert r.status_code == 400


def test_output_must_be_under_outputs_dir(isolated_settings) -> None:
    """If the DB row points outside outputs/ we 403 (defense in depth)."""

    client, settings = _client(isolated_settings)
    from app.core.jobs import get_store
    from app.core.schemas import (
        BackgroundTheme,
        Beat,
        CaptionStyle,
        ScriptRequest,
        VideoType,
    )

    store = get_store()
    script = ScriptRequest(
        type=VideoType.EXPLAINER,
        title="t",
        voice="af_heart",
        background=BackgroundTheme.MINECRAFT,
        caption_style=CaptionStyle.TIKTOK_BOLD_CENTER,
        beats=[Beat(text="hi")],
    )
    jid = store.create(script)

    # Force a bogus output_path that escapes the sandbox.
    rogue = Path("/etc/passwd")
    store._conn.execute(  # type: ignore[attr-defined]
        "UPDATE jobs SET status=?, output_path=?, updated_at=? WHERE id=?",
        ("done", str(rogue), "2025-01-01T00:00:00+00:00", jid),
    )

    with client:
        r = client.get(f"/api/jobs/{jid}/video")
        assert r.status_code in {403, 404}

    _ = settings  # silence unused
