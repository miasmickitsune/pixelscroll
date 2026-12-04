from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from fastapi import HTTPException

from .db import catalog_connection, initialize_project_database, managed_connect
from .services import get_project


class PauseRequested(Exception):
    """Raised by a cooperative worker when a pause was requested."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _project_db(project_id: str) -> Path:
    project = get_project(project_id)
    path = Path(str(project["project_path"])) / "project.sqlite"
    if not path.is_file():
        raise HTTPException(status_code=409, detail="Project database is missing")
    return path


@dataclass
class JobContext:
    project_id: str
    job_id: str
    pause_event: threading.Event
    db_path: Path

    def check_pause(self) -> None:
        if self.pause_event.is_set():
            raise PauseRequested()

    def report(self, progress: float, message: str) -> None:
        with managed_connect(self.db_path) as conn:
            conn.execute(
                "UPDATE job_runs SET progress=?, message=?, updated_at=? WHERE id=?",
                (max(0.0, min(1.0, float(progress))), message[:500], _now(), self.job_id),
            )
        self.log(message)

    def log(self, message: str, level: str = "info") -> None:
        with managed_connect(self.db_path) as conn:
            next_index = conn.execute(
                "SELECT COALESCE(MAX(event_index),0)+1 FROM job_events WHERE job_id=?",
                (self.job_id,),
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO job_events(job_id,event_index,level,message,created_at) VALUES(?,?,?,?,?)",
                (self.job_id, int(next_index), level, str(message)[:2000], _now()),
            )


_logger = logging.getLogger("pixelscroll.jobs")
_active_lock = threading.RLock()
_active: dict[str, tuple[threading.Thread, threading.Event]] = {}


def _update_job(project_id: str, job_id: str, **values: object) -> None:
    path = _project_db(project_id)
    values["updated_at"] = _now()
    assignments = ", ".join(f"{key}=?" for key in values)
    with managed_connect(path) as conn:
        conn.execute(f"UPDATE job_runs SET {assignments} WHERE id=?", (*values.values(), job_id))


def _run(project_id: str, job_id: str, pause_event: threading.Event, worker: Callable[[JobContext], None]) -> None:
    context = JobContext(project_id, job_id, pause_event, _project_db(project_id))
    try:
        _update_job(project_id, job_id, state="running", message="Starting…")
        context.log("Job started")
        worker(context)
        _update_job(project_id, job_id, state="done", progress=1.0, message="Completed", error=None)
        context.log("Job completed", "success")
    except PauseRequested:
        _update_job(project_id, job_id, state="paused", message="Paused safely")
        context.log("Pause requested; the job stopped at a safe checkpoint", "warning")
    except Exception as exc:
        _logger.exception("Production job %s failed", job_id)
        _update_job(project_id, job_id, state="error", message="Job failed", error=str(exc)[:2000])
        try:
            context.log(f"Error: {exc}", "error")
        except Exception:
            pass
    finally:
        with _active_lock:
            _active.pop(job_id, None)


def start_job(project_id: str, kind: str, worker: Callable[[JobContext], None]) -> dict[str, object]:
    path = _project_db(project_id)
    with _active_lock:
        with managed_connect(path) as conn:
            active = conn.execute(
                "SELECT id FROM job_runs WHERE state IN ('pending','running') LIMIT 1"
            ).fetchone()
            if active:
                raise HTTPException(status_code=409, detail="A production job is already running for this project")
            job_id = f"job-{uuid.uuid4().hex[:10]}"
            now = _now()
            conn.execute(
                "INSERT INTO job_runs(id,kind,state,progress,message,error,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                (job_id, kind, "pending", 0.0, "Queued", None, now, now),
            )
        pause_event = threading.Event()
        thread = threading.Thread(
            target=_run,
            args=(project_id, job_id, pause_event, worker),
            name=f"Pixelscroll-{kind}-{job_id}",
            daemon=True,
        )
        _active[job_id] = (thread, pause_event)
        thread.start()
    return get_job(project_id, job_id)


def get_job(project_id: str, job_id: str) -> dict[str, object]:
    path = _project_db(project_id)
    with managed_connect(path) as conn:
        row = conn.execute("SELECT * FROM job_runs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Job not found")
        events = conn.execute(
            "SELECT event_index,level,message,created_at FROM job_events WHERE job_id=? ORDER BY event_index DESC LIMIT 100",
            (job_id,),
        ).fetchall()
    result = {key: row[key] for key in row.keys()}
    result["logs"] = [dict(event) for event in reversed(events)]
    return result


def latest_job(project_id: str) -> dict[str, object] | None:
    path = _project_db(project_id)
    with managed_connect(path) as conn:
        row = conn.execute("SELECT id FROM job_runs ORDER BY created_at DESC LIMIT 1").fetchone()
    return get_job(project_id, row["id"]) if row else None


def pause_job(project_id: str, job_id: str) -> dict[str, object]:
    get_job(project_id, job_id)
    with _active_lock:
        active = _active.get(job_id)
        if not active:
            raise HTTPException(status_code=409, detail="This job is not currently running")
        active[1].set()
    return get_job(project_id, job_id)


def mark_interrupted_jobs() -> None:
    """Mark jobs left running by a previous process as interrupted on startup."""
    with catalog_connection() as catalog:
        rows = catalog.execute("SELECT project_path FROM projects").fetchall()
    for row in rows:
        db_path = Path(row["project_path"]) / "project.sqlite"
        if not db_path.is_file():
            continue
        try:
            initialize_project_database(db_path)
            with managed_connect(db_path) as conn:
                running = conn.execute(
                    "SELECT id FROM job_runs WHERE state IN ('pending','running')"
                ).fetchall()
                if running:
                    conn.execute(
                        "UPDATE job_runs SET state='interrupted', message='Application closed before this job finished', updated_at=? WHERE state IN ('pending','running')",
                        (_now(),),
                    )
                    for item in running:
                        next_index = conn.execute(
                            "SELECT COALESCE(MAX(event_index),0)+1 FROM job_events WHERE job_id=?",
                            (item["id"],),
                        ).fetchone()[0]
                        conn.execute(
                            "INSERT INTO job_events(job_id,event_index,level,message,created_at) VALUES(?,?,?,?,?)",
                            (item["id"], int(next_index), "warning", "Interrupted by application shutdown", _now()),
                        )
        except Exception:
            _logger.exception("Could not inspect job history for project database %s", db_path)


def any_running() -> bool:
    """Return whether any project currently has a pending or running job."""
    with catalog_connection() as catalog:
        rows = catalog.execute("SELECT project_path FROM projects").fetchall()
    for row in rows:
        db_path = Path(row["project_path"]) / "project.sqlite"
        if not db_path.is_file():
            continue
        try:
            with managed_connect(db_path) as conn:
                active = conn.execute("SELECT 1 FROM job_runs WHERE state IN ('pending','running') LIMIT 1").fetchone()
            if active:
                return True
        except Exception:
            _logger.exception("Could not inspect active jobs for project database %s", db_path)
    return False
