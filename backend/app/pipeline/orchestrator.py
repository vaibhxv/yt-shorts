"""Pipeline orchestration.

Runs the 7 steps for one job. Imports the heavy modules lazily so the
API/worker can boot without the optional ML extras installed.
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from app.core.config import settings
from app.core.jobs import get_store
from app.core.schemas import (
    Beat,
    JobProgressStep,
    JobStatusValue,
    ScriptRequest,
)

log = logging.getLogger(__name__)


def _job_workdir(job_id: str) -> Path:
    d = settings.tmp_dir / job_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def run_pipeline_sync(job_id: str) -> None:
    """Run the full pipeline for one job. Blocking; meant for thread offload."""

    store = get_store()
    script = store.get_script(job_id)
    if script is None:
        raise RuntimeError(f"job {job_id} not found")

    work = _job_workdir(job_id)
    try:
        from app.pipeline.tts import synthesize_beats
        from app.pipeline.align import align_words
        from app.pipeline.stock import fetch_brolls
        from app.pipeline.background import prepare_background
        from app.pipeline.captions import write_ass
        from app.pipeline.compose import compose_video

        # 1. TTS
        store.update_progress(
            job_id,
            step=JobProgressStep.TTS,
            progress=0.05,
            message="Synthesizing voiceover",
        )
        tts_result = synthesize_beats(script, work)

        # 2. Alignment
        store.update_progress(
            job_id,
            step=JobProgressStep.ALIGN,
            progress=0.25,
            message="Aligning words",
        )
        words = align_words(tts_result, script, work)

        # 3. B-roll: fetch stock clips from Pexels for each beat that has a
        # broll_prompt. Cheap (HTTP fetch, no GPU pressure) so it's safe to
        # run for every prompt-bearing beat. Silently skipped if no API key.
        broll_count = sum(1 for b in script.beats if b.broll_prompt)
        if broll_count:
            store.update_progress(
                job_id,
                step=JobProgressStep.BROLL,
                progress=0.35,
                message=f"Fetching b-roll (0/{broll_count})",
            )

            def _on_broll_done(i: int) -> None:
                # Span 0.35 -> 0.65 across b-roll fetch.
                frac = (i + 1) / broll_count
                store.update_progress(
                    job_id,
                    step=JobProgressStep.BROLL,
                    progress=0.35 + 0.30 * frac,
                    message=f"Fetching b-roll ({i + 1}/{broll_count})",
                )

            brolls = fetch_brolls(script, tts_result, work, on_complete=_on_broll_done)
        else:
            brolls = {}

        # 4. Background
        store.update_progress(
            job_id,
            step=JobProgressStep.BACKGROUND,
            progress=0.70,
            message="Preparing background",
        )
        bg = prepare_background(script, tts_result.total_duration, work)

        # 5. Captions
        store.update_progress(
            job_id,
            step=JobProgressStep.CAPTIONS,
            progress=0.80,
            message="Generating captions",
        )
        subs_path = write_ass(words, script.caption_style, work)

        # 6. Compose
        store.update_progress(
            job_id,
            step=JobProgressStep.COMPOSE,
            progress=0.90,
            message="Composing final video",
        )
        out_path = settings.outputs_dir / f"{job_id}.mp4"
        compose_video(
            background_clip=bg,
            voice_wav=tts_result.combined_wav,
            brolls=brolls,
            subs_ass=subs_path,
            total_duration=tts_result.total_duration,
            output=out_path,
            tts=tts_result,
            word_timings=words,
        )

        store.mark_done(job_id, out_path)
        log.info("job %s done -> %s", job_id, out_path)
    except Exception:
        # Surface to caller; worker marks failed.
        raise
    finally:
        _write_job_manifest(work, job_id, script)


def _write_job_manifest(work: Path, job_id: str, script: ScriptRequest) -> None:
    """Drop a small manifest in the workdir for post-mortem debugging."""
    try:
        manifest = {
            "job_id": job_id,
            "title": script.title,
            "type": script.type.value,
            "background": script.background.value,
            "voice": script.voice,
            "beats": [
                {
                    "text": b.text,
                    "broll_prompt": b.broll_prompt,
                }
                for b in script.beats
            ],
        }
        (work / "manifest.json").write_text(json.dumps(manifest, indent=2))
    except Exception:  # noqa: BLE001
        # Best-effort; never fail the job over a manifest.
        log.exception("failed to write manifest for %s", job_id)


def cleanup_job_workdir(job_id: str) -> None:
    """Remove a job's tmp workdir. Used by maintenance / tests."""
    work = settings.tmp_dir / job_id
    if work.is_dir():
        shutil.rmtree(work, ignore_errors=True)


__all__ = [
    "run_pipeline_sync",
    "cleanup_job_workdir",
    "Beat",
    "JobStatusValue",
]
