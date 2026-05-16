"""SQLite-backed job store.

Thread-safe: the connection is created with ``check_same_thread=False`` and
all mutations are serialized through a ``threading.Lock``. SQLite is more
than fast enough for a single-user local app, and using the stdlib avoids
another dependency.

We intentionally store the script payload as a JSON blob so the worker can
pick up where it left off without depending on in-memory state.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.core.config import settings
from app.core.schemas import (
    JobProgressStep,
    JobStatus,
    JobStatusValue,
    ScriptRequest,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    step TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0.0,
    message TEXT NOT NULL DEFAULT '',
    error TEXT,
    script_json TEXT NOT NULL,
    output_path TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStore:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            str(db_path), check_same_thread=False, isolation_level=None
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_SCHEMA)

    def create(self, script: ScriptRequest) -> str:
        job_id = uuid.uuid4().hex
        now = _utcnow_iso()
        payload = script.model_dump_json()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (id, status, step, progress, message, script_json,
                                  created_at, updated_at)
                VALUES (?, ?, ?, 0.0, '', ?, ?, ?)
                """,
                (
                    job_id,
                    JobStatusValue.PENDING.value,
                    JobProgressStep.QUEUED.value,
                    payload,
                    now,
                    now,
                ),
            )
        return job_id

    def get(self, job_id: str) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_status(self, job_id: str) -> Optional[JobStatus]:
        row = self.get(job_id)
        if not row:
            return None
        return JobStatus(
            id=row["id"],
            status=JobStatusValue(row["status"]),
            step=JobProgressStep(row["step"]),
            progress=float(row["progress"]),
            message=row["message"] or "",
            error=row["error"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            has_video=bool(row["output_path"]),
        )

    def get_script(self, job_id: str) -> Optional[ScriptRequest]:
        row = self.get(job_id)
        if not row:
            return None
        return ScriptRequest.model_validate(json.loads(row["script_json"]))

    def get_output_path(self, job_id: str) -> Optional[Path]:
        row = self.get(job_id)
        if not row or not row["output_path"]:
            return None
        return Path(row["output_path"])

    def update_progress(
        self,
        job_id: str,
        *,
        step: JobProgressStep,
        progress: float,
        message: str = "",
        status: JobStatusValue = JobStatusValue.RUNNING,
    ) -> None:
        progress = max(0.0, min(1.0, float(progress)))
        with self._lock:
            self._conn.execute(
                """
                UPDATE jobs SET status = ?, step = ?, progress = ?, message = ?,
                                updated_at = ?
                WHERE id = ?
                """,
                (status.value, step.value, progress, message, _utcnow_iso(), job_id),
            )

    def mark_done(self, job_id: str, output_path: Path) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE jobs SET status = ?, step = ?, progress = 1.0,
                                message = 'Done', output_path = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    JobStatusValue.DONE.value,
                    JobProgressStep.DONE.value,
                    str(output_path),
                    _utcnow_iso(),
                    job_id,
                ),
            )

    def mark_failed(self, job_id: str, error: str) -> None:
        # Truncate to keep error messages bounded in the DB.
        truncated = error[:2000]
        with self._lock:
            self._conn.execute(
                """
                UPDATE jobs SET status = ?, error = ?, updated_at = ?
                WHERE id = ?
                """,
                (JobStatusValue.FAILED.value, truncated, _utcnow_iso(), job_id),
            )

    def list_pending_ids(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id FROM jobs WHERE status = ? ORDER BY created_at ASC",
                (JobStatusValue.PENDING.value,),
            ).fetchall()
        return [r["id"] for r in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()


_store: Optional[JobStore] = None


def get_store() -> JobStore:
    global _store
    if _store is None:
        _store = JobStore(settings.db_path)
    return _store
