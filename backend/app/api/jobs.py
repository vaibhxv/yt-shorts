"""Jobs API.

POST /api/jobs        create + enqueue a generation job
GET  /api/jobs/{id}   poll status
GET  /api/jobs/{id}/video  download the produced MP4
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response, status
from fastapi.responses import FileResponse

from app.core.config import settings
from app.core.jobs import get_store
from app.core.schemas import JobCreated, JobStatus, JobStatusValue, ScriptRequest
from app.core.worker import get_queue

router = APIRouter()

_JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def _validate_job_id(job_id: str) -> str:
    if not _JOB_ID_RE.fullmatch(job_id):
        raise HTTPException(status_code=400, detail="Invalid job id")
    return job_id


@router.post("/jobs", response_model=JobCreated, status_code=status.HTTP_201_CREATED)
async def create_job(script: ScriptRequest) -> JobCreated:
    store = get_store()
    job_id = store.create(script)
    await get_queue().enqueue(job_id)
    return JobCreated(id=job_id)


@router.get("/jobs/{job_id}", response_model=JobStatus)
async def get_job(job_id: str) -> JobStatus:
    job_id = _validate_job_id(job_id)
    status_ = get_store().get_status(job_id)
    if status_ is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return status_


@router.get("/jobs/{job_id}/video")
async def get_job_video(job_id: str) -> Response:
    job_id = _validate_job_id(job_id)
    store = get_store()
    job_status = store.get_status(job_id)
    if job_status is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job_status.status != JobStatusValue.DONE:
        raise HTTPException(status_code=409, detail="Job not finished yet")

    raw_path = store.get_output_path(job_id)
    if raw_path is None:
        raise HTTPException(status_code=404, detail="Output not available")

    # Path-traversal guard: resolve and require the path to live inside the
    # outputs directory. The path comes from our own DB but we still verify;
    # defense in depth.
    outputs_root = settings.outputs_dir.resolve()
    resolved = Path(raw_path).resolve()
    try:
        resolved.relative_to(outputs_root)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Path escapes outputs dir") from exc

    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="Output file missing on disk")

    return FileResponse(
        path=str(resolved),
        media_type="video/mp4",
        filename=f"{job_id}.mp4",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
