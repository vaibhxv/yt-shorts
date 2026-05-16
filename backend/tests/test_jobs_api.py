from __future__ import annotations

import importlib

from fastapi.testclient import TestClient


def _good_payload() -> dict:
    return {
        "type": "explainer",
        "title": "Test",
        "voice": "af_heart",
        "background": "minecraft",
        "beats": [{"text": "Hello world."}],
    }


def _client(isolated_settings):
    # Stub the orchestrator so create_job doesn't try to actually run TTS.
    # The worker imports run_pipeline_sync *locally* inside its loop, so
    # patching the attribute on the already-imported module is sufficient.
    import sys

    import app.pipeline.orchestrator as orch

    def _noop(job_id: str) -> None:
        # Simulate a successful pipeline run: mark the job done with a
        # plausible (but empty) output path so video-not-found tests can
        # observe a state distinct from failure.
        from app.core.jobs import get_store

        store = get_store()
        out = isolated_settings.outputs_dir / f"{job_id}.mp4"
        # We don't actually create the file; the path-safety test exercises
        # the missing-file branch (404).
        store.mark_done(job_id, out)

    orch.run_pipeline_sync = _noop  # type: ignore[assignment]
    sys.modules["app.pipeline.orchestrator"] = orch
    main = importlib.import_module("app.main")
    _ = isolated_settings  # keep fixture alive for the duration
    return TestClient(main.app)


def test_create_then_fetch(isolated_settings):
    client = _client(isolated_settings)
    with client:
        r = client.post("/api/jobs", json=_good_payload())
        assert r.status_code == 201, r.text
        job_id = r.json()["id"]
        assert len(job_id) == 32

        r2 = client.get(f"/api/jobs/{job_id}")
        assert r2.status_code == 200
        body = r2.json()
        assert body["id"] == job_id
        assert body["status"] in {"pending", "running", "done", "failed"}


def test_invalid_job_id_rejected(isolated_settings):
    client = _client(isolated_settings)
    with client:
        r = client.get("/api/jobs/..%2F..%2Fetc%2Fpasswd")
        assert r.status_code in {400, 404}
        r = client.get("/api/jobs/short")
        assert r.status_code == 400


def test_video_404_before_done(isolated_settings):
    client = _client(isolated_settings)
    with client:
        r = client.post("/api/jobs", json=_good_payload())
        job_id = r.json()["id"]
        r2 = client.get(f"/api/jobs/{job_id}/video")
        # pending -> conflict; no output_path -> 409 since job not done
        assert r2.status_code in {404, 409}


def test_schema_endpoint(isolated_settings):
    client = _client(isolated_settings)
    with client:
        r = client.get("/api/schema")
        assert r.status_code == 200
        schema = r.json()
        assert schema["type"] == "object"
        assert "beats" in schema["properties"]


def test_health(isolated_settings):
    client = _client(isolated_settings)
    with client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["ok"] is True
