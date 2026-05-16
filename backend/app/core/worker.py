"""In-process async job queue.

A single worker task pulls job IDs off an asyncio.Queue and runs the
synchronous pipeline in a thread (to keep the FastAPI event loop free for
status polling). For MVP single-user usage this is plenty; swap in Celery /
RQ later if we ever need multi-process workers.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional

from app.core.config import settings
from app.core.jobs import get_store
from app.core.schemas import JobProgressStep, JobStatusValue

log = logging.getLogger(__name__)


class JobQueue:
    def __init__(self, concurrency: int = 1) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._concurrency = max(1, concurrency)
        self._tasks: list[asyncio.Task] = []
        self._stopped = asyncio.Event()

    async def enqueue(self, job_id: str) -> None:
        await self._queue.put(job_id)

    def enqueue_nowait(self, job_id: str) -> None:
        self._queue.put_nowait(job_id)

    async def _worker_loop(self, worker_idx: int) -> None:
        store = get_store()
        log.info("worker %d started", worker_idx)
        while not self._stopped.is_set():
            try:
                job_id = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            log.info("worker %d picked up job %s", worker_idx, job_id)
            try:
                # Import locally so the API can boot without ML deps installed.
                from app.pipeline.orchestrator import run_pipeline_sync

                store.update_progress(
                    job_id,
                    step=JobProgressStep.TTS,
                    progress=0.01,
                    message="Starting",
                    status=JobStatusValue.RUNNING,
                )
                await asyncio.to_thread(run_pipeline_sync, job_id)
            except Exception as exc:  # noqa: BLE001
                log.exception("job %s failed", job_id)
                # Don't leak full tracebacks via the API; keep a short reason.
                store.mark_failed(job_id, f"{type(exc).__name__}: {exc}")
            finally:
                self._queue.task_done()

    def start(self) -> None:
        # Call from inside a running loop (e.g. FastAPI lifespan). We use
        # the currently-running loop rather than the deprecated
        # asyncio.get_event_loop() to stay compatible with Python 3.12+.
        loop = asyncio.get_running_loop()
        for i in range(self._concurrency):
            self._tasks.append(loop.create_task(self._worker_loop(i)))

    async def stop(self) -> None:
        self._stopped.set()
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            try:
                await t
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        self._tasks.clear()


_queue: Optional[JobQueue] = None


def get_queue() -> JobQueue:
    global _queue
    if _queue is None:
        _queue = JobQueue(concurrency=settings.worker_concurrency)
    return _queue


@asynccontextmanager
async def queue_lifespan():
    q = get_queue()
    q.start()
    # Re-queue jobs that were pending when the server last stopped.
    store = get_store()
    for jid in store.list_pending_ids():
        await q.enqueue(jid)
    try:
        yield q
    finally:
        await q.stop()
