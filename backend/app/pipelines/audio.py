from __future__ import annotations

import hashlib
import atexit
import json
import os
import sqlite3
import sys
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from ..db import managed_connect
from ..config import get_data_root
from ..runtime_manager import get_audio_python_path, get_audio_worker_path, check_audio_python
from ..services import get_project
from ..jobs import JobContext, PauseRequested

_SAMPLE_RATE = 24_000
_pipeline_cache: dict[str, Any] = {}
_pipeline_lock = threading.Lock()
_inference_lock = threading.RLock()
_child_process_lock = threading.RLock()
_child_processes: set[subprocess.Popen] = set()


def _terminate_audio_children() -> None:
    with _child_process_lock:
        children = list(_child_processes)
    for child in children:
        try:
            if child.poll() is None:
                child.kill()
        except OSError:
            pass


atexit.register(_terminate_audio_children)


def audio_signature(text: str, voice_id: str, speed: float) -> str:
    raw = f"{text}|{voice_id}|{speed:.4f}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def _get_pipeline(language_code: str):
    with _pipeline_lock:
        if language_code not in _pipeline_cache:
            try:
                from kokoro import KPipeline
            except ImportError as exc:
                raise RuntimeError(
                    "The Kokoro package is not installed in the active Python runtime. Install backend/requirements-audio.txt, then restart Pixelscroll."
                ) from exc
            _pipeline_cache[language_code] = KPipeline(lang_code=language_code)
        return _pipeline_cache[language_code]


def _audio_array(value: Any):
    import numpy as np
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    result = np.asarray(value, dtype=np.float32).reshape(-1)
    if result.size == 0:
        raise RuntimeError("Kokoro returned an empty audio segment")
    return result


def _voice_for_beat(project: dict[str, Any], settings: dict[str, Any], beat: sqlite3.Row, characters: dict[str, sqlite3.Row]) -> tuple[str, float]:
    narrator = str(settings.get("narrator_voice_id") or "af_heart")
    if project["mode"] == "multi_voice" and beat["primary_character_id"]:
        character = characters.get(str(beat["primary_character_id"]))
        if character and character["voice_id"]:
            return str(character["voice_id"]), float(character["voice_speed"] or 1.0)
    return narrator, float(settings.get("narrator_speed") or 1.0)


def _generate_project_audio_isolated(
    project_id: str,
    context: JobContext,
    python_exe: Path,
    worker_script: Path,
    force: bool,
    beat_ids: set[str] | None,
) -> None:
    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    runtime_dir = get_data_root() / "Runtime"
    jobs_dir = runtime_dir / "audio-jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=f"{context.job_id}-", dir=jobs_dir) as temporary:
        temp_dir = Path(temporary)
        payload_path = temp_dir / "payload.json"
        events_path = temp_dir / "events.jsonl"
        control_path = temp_dir / "pause.request"
        output_log = temp_dir / "worker.log"
        payload = {
            "db_path": str(project_dir / "project.sqlite"),
            "project_dir": str(project_dir),
            "mode": project["mode"],
            "force": force,
            "beat_ids": sorted(beat_ids) if beat_ids else None,
            "lock_path": str(runtime_dir / "audio-inference.lock"),
        }
        payload_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        env = dict(os.environ)
        model_dir = get_data_root() / "Models" / "HuggingFace"
        env["HF_HOME"] = str(model_dir)
        env["HF_HUB_CACHE"] = str(model_dir / "hub")
        env["TOKENIZERS_PARALLELISM"] = "false"
        env["PYTHONUTF8"] = "1"
        env["OMP_NUM_THREADS"] = str(max(1, min(4, (os.cpu_count() or 2) // 2)))
        env["MKL_NUM_THREADS"] = env["OMP_NUM_THREADS"]

        command = [
            str(python_exe), str(worker_script),
            "--payload", str(payload_path),
            "--events", str(events_path),
            "--control", str(control_path),
        ]
        context.report(0.0, "Starting isolated narration engine")
        last_error: str | None = None
        read_offset = 0
        pending = ""
        started = time.monotonic()

        with output_log.open("w", encoding="utf-8") as log_stream:
            try:
                process = subprocess.Popen(
                    command,
                    cwd=str(project_dir),
                    env=env,
                    stdout=log_stream,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                with _child_process_lock:
                    _child_processes.add(process)
            except OSError as exc:
                raise RuntimeError(f"Could not start the isolated narration worker: {exc}") from exc

            try:
                while process.poll() is None:
                    if context.pause_event.is_set() and not control_path.exists():
                        control_path.write_text("pause", encoding="ascii")

                    if events_path.is_file():
                        with events_path.open("r", encoding="utf-8") as event_stream:
                            event_stream.seek(read_offset)
                            pending += event_stream.read()
                            read_offset = event_stream.tell()
                        complete_lines = pending.split("\n")
                        pending = complete_lines.pop()
                        for line in complete_lines:
                            if not line.strip():
                                continue
                            try:
                                event = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            event_type = event.get("type")
                            if event_type == "progress":
                                context.report(float(event.get("progress") or 0), str(event.get("message") or "Generating narration"))
                            elif event_type == "log":
                                context.log(str(event.get("message") or ""), str(event.get("level") or "info"))
                            elif event_type == "error":
                                last_error = str(event.get("message") or "Narration worker failed")
                            elif event_type == "paused":
                                context.log(str(event.get("message") or "Narration paused"), "warning")

                    if time.monotonic() - started > 6 * 60 * 60:
                        process.kill()
                        raise RuntimeError("The narration worker exceeded the six-hour safety timeout.")
                    time.sleep(0.25)

                # Drain the final events after the worker exits.
                if events_path.is_file():
                    with events_path.open("r", encoding="utf-8") as event_stream:
                        event_stream.seek(read_offset)
                        pending += event_stream.read()
                    for line in pending.splitlines():
                        if not line.strip():
                            continue
                        try:
                            event = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if event.get("type") == "progress":
                            context.report(float(event.get("progress") or 0), str(event.get("message") or "Generating narration"))
                        elif event.get("type") == "log":
                            context.log(str(event.get("message") or ""), str(event.get("level") or "info"))
                        elif event.get("type") == "error":
                            last_error = str(event.get("message") or "Narration worker failed")
                        elif event.get("type") == "paused":
                            context.log(str(event.get("message") or "Narration paused"), "warning")

                return_code = process.wait(timeout=10)
            except Exception:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=10)
                raise
            finally:
                with _child_process_lock:
                    _child_processes.discard(process)

        if return_code == 75:
            raise PauseRequested()
        if return_code != 0:
            try:
                diagnostic = output_log.read_text(encoding="utf-8", errors="replace")[-1800:]
            except OSError:
                diagnostic = ""
            raise RuntimeError(last_error or diagnostic or f"Isolated narration worker exited with code {return_code}.")


def generate_project_audio(
    project_id: str,
    context: JobContext,
    force: bool = False,
    beat_ids: set[str] | None = None,
) -> None:
    """Use the managed audio runtime in a child process when it is installed.

    The in-process implementation remains available for development and tests.
    """
    python_exe = get_audio_python_path()
    if python_exe:
        healthy, diagnostic = check_audio_python(python_exe, force=True)
        if not healthy:
            raise RuntimeError(
                "The narration Python launcher is broken or cannot access its base interpreter. "
                "Open Local tools and choose Repair local tools. "
                f"Diagnostic: {diagnostic or 'Python could not start'}"
            )
        worker_script = get_audio_worker_path()
        if not worker_script:
            raise RuntimeError("The isolated narration worker is missing from this Pixelscroll build.")
        return _generate_project_audio_isolated(
            project_id, context, python_exe, worker_script, force, beat_ids
        )
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        raise RuntimeError("The local narration engine is not installed. Open Settings and choose Install local tools.")
    return _generate_project_audio_in_process(project_id, context, force, beat_ids)


def _generate_project_audio_in_process(project_id: str, context: JobContext, force: bool = False, beat_ids: set[str] | None = None) -> None:
    try:
        import numpy as np
        import soundfile as sf
    except ImportError as exc:
        raise RuntimeError(
            "The local audio dependencies are missing. Install backend/requirements-audio.txt in the active Python runtime, then restart Pixelscroll."
        ) from exc

    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    db_path = project_dir / "project.sqlite"
    with managed_connect(db_path) as conn:
        settings = {row["key"]: json.loads(row["value"]) for row in conn.execute("SELECT key,value FROM project_settings")}
        all_beats = conn.execute("SELECT * FROM beats ORDER BY sort_order, created_at").fetchall()
        characters = {row["id"]: row for row in conn.execute("SELECT * FROM characters").fetchall()}

    if not all_beats:
        raise RuntimeError("There are no beats to narrate. Import a script or add a beat first.")
    if beat_ids is not None:
        known_ids = {str(beat["id"]) for beat in all_beats}
        unknown_ids = beat_ids - known_ids
        if unknown_ids:
            raise RuntimeError("One or more selected beats no longer exist. Refresh the project and try again.")
        beats = [beat for beat in all_beats if str(beat["id"]) in beat_ids]
    else:
        beats = all_beats
    if not beats:
        raise RuntimeError("No narration beats were selected")

    total = max(1, len(beats))
    completed = 0
    failures: list[str] = []
    context.report(0.0, "Preparing English narration")

    for beat in beats:
        context.check_pause()
        if beat["kind"] in ("intro", "outro"):
            with managed_connect(db_path) as conn:
                conn.execute(
                    "UPDATE beats SET duration_sec=?, audio_path=NULL, audio_sig=NULL, audio_status='done', audio_error=NULL, updated_at=datetime('now') WHERE id=?",
                    (float(beat["hold_sec"] or 4.0), beat["id"]),
                )
            completed += 1
            context.report(completed / total, f"Prepared {beat['kind']} card")
            continue

        text = str(beat["text"] or "").strip()
        if not text:
            message = "This beat has no narration text"
            failures.append(f"Beat {beat['sort_order'] + 1}: {message}")
            with managed_connect(db_path) as conn:
                conn.execute("UPDATE beats SET audio_status='failed', audio_error=?, updated_at=datetime('now') WHERE id=?", (message, beat["id"]))
            completed += 1
            context.report(completed / total, f"Skipped empty beat {beat['sort_order'] + 1}")
            continue

        voice_id, speed = _voice_for_beat(project, settings, beat, characters)
        if not voice_id or voice_id[0] not in ("a", "b"):
            message = f"Unsupported Kokoro voice '{voice_id}'"
            failures.append(f"Beat {beat['sort_order'] + 1}: {message}")
            with managed_connect(db_path) as conn:
                conn.execute("UPDATE beats SET audio_status='failed', audio_error=?, updated_at=datetime('now') WHERE id=?", (message, beat["id"]))
            completed += 1
            context.report(completed / total, f"Skipped beat {beat['sort_order'] + 1}: unsupported voice")
            continue
        signature = audio_signature(text, voice_id, speed)
        relative = f"audio/{beat['id']}.wav"
        output = project_dir / relative
        if not force and beat["audio_status"] == "done" and beat["audio_sig"] == signature and output.is_file():
            completed += 1
            context.report(completed / total, f"Narration already current · beat {beat['sort_order'] + 1}")
            continue

        try:
            pipeline = _get_pipeline(voice_id[0])
            chunks = []
            # Kokoro pipelines share model state; serialize inference across projects.
            with _inference_lock:
                for _graphemes, _phonemes, audio in pipeline(text, voice=voice_id, speed=speed):
                    chunks.append(_audio_array(audio))
            if not chunks:
                raise RuntimeError("Kokoro did not return any audio chunks")
            samples = np.concatenate(chunks)
            if not np.isfinite(samples).all():
                raise RuntimeError("Kokoro returned invalid audio samples")
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_suffix(".tmp.wav")
            sf.write(str(temporary), samples, _SAMPLE_RATE, subtype="PCM_16", format="WAV")
            temporary.replace(output)
            duration = len(samples) / _SAMPLE_RATE
            with managed_connect(db_path) as conn:
                conn.execute(
                    "UPDATE beats SET audio_path=?, audio_sig=?, duration_sec=?, audio_status='done', audio_error=NULL, updated_at=datetime('now') WHERE id=?",
                    (relative, signature, duration, beat["id"]),
                )
            context.log(f"Narration generated · beat {beat['sort_order'] + 1} · {duration:.1f}s")
        except Exception as exc:
            message = str(exc)[:1000]
            failures.append(f"Beat {beat['sort_order'] + 1}: {message}")
            with managed_connect(db_path) as conn:
                conn.execute("UPDATE beats SET audio_status='failed', audio_error=?, updated_at=datetime('now') WHERE id=?", (message, beat["id"]))
            context.log(f"Beat {beat['sort_order'] + 1} failed: {message}", "error")

        completed += 1
        context.report(completed / total, f"Narration {completed}/{total} beats processed")

    if failures:
        raise RuntimeError(f"Narration finished with {len(failures)} error(s). First error: {failures[0]}")
    context.report(1.0, "Narration complete")


def list_audio_assets(project_id: str) -> list[dict[str, Any]]:
    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    with managed_connect(project_dir / "project.sqlite") as conn:
        settings = {row["key"]: json.loads(row["value"]) for row in conn.execute("SELECT key,value FROM project_settings")}
        rows = conn.execute(
            "SELECT id,text,kind,duration_sec,audio_path,audio_sig,audio_status,audio_error,sort_order,primary_character_id FROM beats ORDER BY sort_order,created_at"
        ).fetchall()
        characters = {row["id"]: row for row in conn.execute("SELECT * FROM characters").fetchall()}
    result = []
    for row in rows:
        path = (project_dir / row["audio_path"]).resolve() if row["audio_path"] else None
        exists = bool(path and project_dir in path.parents and path.is_file())
        current = False
        if row["kind"] == "beat" and row["audio_status"] == "done" and exists:
            voice_id, speed = _voice_for_beat(project, settings, row, characters)
            current = row["audio_sig"] == audio_signature(str(row["text"] or "").strip(), voice_id, speed)
        elif row["kind"] in ("intro", "outro"):
            current = row["audio_status"] == "done"
        result.append({
            "beat_id": row["id"], "text": row["text"], "kind": row["kind"],
            "duration_sec": row["duration_sec"], "audio_status": row["audio_status"],
            "audio_error": row["audio_error"], "audio_available": exists, "audio_current": current,
            "audio_url": f"/api/projects/{project_id}/beats/{row['id']}/audio" if exists else None,
            "sort_order": row["sort_order"],
        })
    return result


def get_audio_path(project_id: str, beat_id: str) -> Path:
    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    with managed_connect(project_dir / "project.sqlite") as conn:
        row = conn.execute("SELECT audio_path FROM beats WHERE id=?", (beat_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Beat not found")
    if not row["audio_path"]:
        raise HTTPException(status_code=404, detail="This beat has no generated narration")
    path = (project_dir / row["audio_path"]).resolve()
    if project_dir not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="The narration file is missing")
    return path


_audition_lock = threading.Lock()


def audition_voice(text: str, voice_id: str, speed: float) -> bytes:
    """Generate an isolated, disposable sample; never alter project assets."""
    if not _audition_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A voice audition is already running.")
    try:
        return _audition_voice(text, voice_id, speed)
    finally:
        _audition_lock.release()


def _audition_voice(text: str, voice_id: str, speed: float) -> bytes:
    python_exe = get_audio_python_path()
    if python_exe:
        healthy, diagnostic = check_audio_python(python_exe, force=True)
        if not healthy:
            raise HTTPException(status_code=503, detail="Repair local narration tools before auditioning.")
        worker = get_audio_worker_path()
        if not worker:
            raise HTTPException(status_code=503, detail="The isolated narration worker is missing.")
        root = get_data_root() / "Runtime"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="audition-", dir=root) as temporary:
            directory = Path(temporary)
            payload = directory / "payload.json"
            events = directory / "events.jsonl"
            control = directory / "pause.request"
            payload.write_text(json.dumps({"audition": {"text": text, "voice_id": voice_id, "speed": speed},
                                          "lock_path": str(root / "audio-inference.lock")}), encoding="utf-8")
            env = dict(os.environ)
            model_dir = get_data_root() / "Models" / "HuggingFace"
            env.update(HF_HOME=str(model_dir), HF_HUB_CACHE=str(model_dir / "hub"),
                       TOKENIZERS_PARALLELISM="false", PYTHONUTF8="1",
                       OMP_NUM_THREADS=str(max(1, min(4, (os.cpu_count() or 2) // 2))))
            env["MKL_NUM_THREADS"] = env["OMP_NUM_THREADS"]
            try:
                with (directory / "worker.log").open("w", encoding="utf-8") as log:
                    process = subprocess.Popen([str(python_exe), str(worker), "--payload", str(payload),
                                                "--events", str(events), "--control", str(control)],
                                               cwd=str(directory), env=env, stdout=log, stderr=subprocess.STDOUT,
                                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    with _child_process_lock:
                        _child_processes.add(process)
                    try:
                        code = process.wait(timeout=180)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                        raise HTTPException(status_code=504, detail="Voice audition timed out; try again when narration is idle.")
                    finally:
                        with _child_process_lock:
                            _child_processes.discard(process)
            except OSError as exc:
                raise HTTPException(status_code=503, detail="Could not start the narration engine.") from exc
            output = directory / "audition.wav"
            if code or not output.is_file():
                detail = "Voice audition failed. Check local narration tools and selected voice."
                if events.is_file():
                    for line in events.read_text(encoding="utf-8").splitlines():
                        try:
                            event = json.loads(line)
                            if event.get("type") == "error":
                                detail = str(event.get("message") or detail)[:500]
                        except json.JSONDecodeError:
                            continue
                raise HTTPException(status_code=422, detail=detail)
            return output.read_bytes()
    if getattr(sys, "frozen", False):
        raise HTTPException(status_code=503, detail="Install local narration tools before auditioning.")
    try:
        import io
        import numpy as np
        import soundfile as sf
        with _inference_lock:
            chunks = [_audio_array(audio) for _, _, audio in _get_pipeline(voice_id[0])(text, voice=voice_id, speed=speed)]
        if not chunks:
            raise RuntimeError("No audition audio returned.")
        samples = np.concatenate(chunks)
        if not np.isfinite(samples).all():
            raise RuntimeError("Invalid audio samples.")
        buffer = io.BytesIO()
        sf.write(buffer, samples, _SAMPLE_RATE, format="WAV", subtype="PCM_16")
        return buffer.getvalue()
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Voice audition failed: {str(exc)[:400]}") from exc
