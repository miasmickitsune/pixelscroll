from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any


def emit(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event, ensure_ascii=False) + "\n")
        stream.flush()


def audio_signature(text: str, voice_id: str, speed: float) -> str:
    raw = f"{text}|{voice_id}|{speed:.4f}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def acquire_process_lock(lock_path: Path, control_path: Path, events_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    stream = lock_path.open("a+b")
    if stream.tell() == 0:
        stream.write(b"\0")
        stream.flush()
    emit(events_path, {"type": "log", "level": "info", "message": "Waiting for the local narration engine…"})
    while True:
        if control_path.exists():
            stream.close()
            return None
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return stream
        except (OSError, BlockingIOError):
            time.sleep(0.4)


def release_process_lock(stream) -> None:
    if stream is None:
        return
    try:
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
    finally:
        stream.close()


def run_audition(payload, output_dir: Path, events_path: Path, control_path: Path) -> int:
    lock = acquire_process_lock(Path(payload["lock_path"]), control_path, events_path)
    if lock is None:
        return 75
    try:
        import numpy as np
        import soundfile as sf
        from kokoro import KPipeline
        sample = payload["audition"]
        voice, speed = sample["voice_id"], float(sample["speed"])
        chunks = []
        for _, _, audio in KPipeline(lang_code=voice[0])(sample["text"], voice=voice, speed=speed):
            value = audio.detach().cpu().numpy() if hasattr(audio, "detach") else audio
            array = np.asarray(value, dtype=np.float32).reshape(-1)
            if array.size:
                chunks.append(array)
        if not chunks:
            raise RuntimeError("Kokoro returned no audition audio.")
        samples = np.concatenate(chunks)
        if not np.isfinite(samples).all():
            raise RuntimeError("Kokoro returned invalid audio samples.")
        sf.write(str(output_dir / "audition.wav"), samples, 24_000, subtype="PCM_16")
        return 0
    finally:
        release_process_lock(lock)


def run(payload_path: Path, events_path: Path, control_path: Path) -> int:
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    if payload.get("audition"):
        return run_audition(payload, payload_path.parent, events_path, control_path)
    db_path = Path(payload["db_path"]).resolve()
    project_dir = Path(payload["project_dir"]).resolve()
    project_mode = str(payload.get("mode") or "single_narrator")
    force = bool(payload.get("force"))
    selected_ids = set(payload["beat_ids"]) if payload.get("beat_ids") else None
    lock_path = Path(payload["lock_path"]).resolve()

    lock_stream = acquire_process_lock(lock_path, control_path, events_path)
    if lock_stream is None:
        emit(events_path, {"type": "paused", "message": "Paused before narration started."})
        return 75

    try:
        import numpy as np
        import soundfile as sf
        from kokoro import KPipeline

        conn = sqlite3.connect(db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        try:
            settings = {
                row["key"]: json.loads(row["value"])
                for row in conn.execute("SELECT key,value FROM project_settings")
            }
            all_beats = conn.execute(
                "SELECT * FROM beats ORDER BY sort_order, created_at"
            ).fetchall()
            characters = {
                row["id"]: row for row in conn.execute("SELECT * FROM characters")
            }

            if not all_beats:
                raise RuntimeError("There are no beats to narrate. Import a script or add a beat first.")
            if selected_ids is not None:
                known_ids = {str(beat["id"]) for beat in all_beats}
                if selected_ids - known_ids:
                    raise RuntimeError("One or more selected beats no longer exist. Refresh the project and try again.")
                beats = [beat for beat in all_beats if str(beat["id"]) in selected_ids]
            else:
                beats = all_beats
            if not beats:
                raise RuntimeError("No narration beats were selected.")

            narrator_voice = str(settings.get("narrator_voice_id") or "af_heart")
            pipeline_cache: dict[str, Any] = {}
            failures: list[str] = []
            completed = 0
            total = max(1, len(beats))
            emit(events_path, {"type": "progress", "progress": 0.0, "message": "Preparing English narration"})

            for beat in beats:
                if control_path.exists():
                    emit(events_path, {"type": "paused", "message": "Paused safely after the previous beat."})
                    return 75

                beat_id = str(beat["id"])
                kind = str(beat["kind"])
                if kind in ("intro", "outro"):
                    conn.execute(
                        "UPDATE beats SET duration_sec=?, audio_path=NULL, audio_sig=NULL, "
                        "audio_status='done', audio_error=NULL, updated_at=datetime('now') WHERE id=?",
                        (float(beat["hold_sec"] or 4.0), beat_id),
                    )
                    conn.commit()
                    completed += 1
                    emit(events_path, {"type": "progress", "progress": completed / total, "message": f"Prepared {kind} card"})
                    continue

                text = str(beat["text"] or "").strip()
                if not text:
                    message = "This beat has no narration text"
                    failures.append(f"Beat {beat['sort_order'] + 1}: {message}")
                    conn.execute(
                        "UPDATE beats SET audio_status='failed', audio_error=?, updated_at=datetime('now') WHERE id=?",
                        (message, beat_id),
                    )
                    conn.commit()
                    completed += 1
                    emit(events_path, {"type": "log", "level": "error", "message": f"Beat {beat['sort_order'] + 1}: {message}"})
                    emit(events_path, {"type": "progress", "progress": completed / total, "message": f"Skipped empty beat {beat['sort_order'] + 1}"})
                    continue

                voice_id = narrator_voice
                speed = float(settings.get("narrator_speed") or 1.0)
                primary_id = beat["primary_character_id"]
                if project_mode == "multi_voice" and primary_id:
                    character = characters.get(str(primary_id))
                    if character and character["voice_id"]:
                        voice_id = str(character["voice_id"])
                        speed = float(character["voice_speed"] or 1.0)

                if not voice_id or voice_id[0] not in ("a", "b"):
                    message = f"Unsupported Kokoro voice '{voice_id}'"
                    failures.append(f"Beat {beat['sort_order'] + 1}: {message}")
                    conn.execute(
                        "UPDATE beats SET audio_status='failed', audio_error=?, updated_at=datetime('now') WHERE id=?",
                        (message, beat_id),
                    )
                    conn.commit()
                    completed += 1
                    emit(events_path, {"type": "log", "level": "error", "message": f"Beat {beat['sort_order'] + 1}: {message}"})
                    emit(events_path, {"type": "progress", "progress": completed / total, "message": f"Skipped beat {beat['sort_order'] + 1}: unsupported voice"})
                    continue

                signature = audio_signature(text, voice_id, speed)
                relative = f"audio/{beat_id}.wav"
                output = (project_dir / relative).resolve()
                if project_dir not in output.parents:
                    raise RuntimeError("A beat resolved to an unsafe audio destination.")
                if (
                    not force
                    and beat["audio_status"] == "done"
                    and beat["audio_sig"] == signature
                    and output.is_file()
                ):
                    completed += 1
                    emit(events_path, {"type": "progress", "progress": completed / total, "message": f"Narration already current · beat {beat['sort_order'] + 1}"})
                    continue

                try:
                    language_code = voice_id[0]
                    if language_code not in pipeline_cache:
                        emit(events_path, {"type": "log", "level": "info", "message": f"Loading {('American' if language_code == 'a' else 'British')} English voice engine…"})
                        pipeline_cache[language_code] = KPipeline(lang_code=language_code)
                    chunks = []
                    for _graphemes, _phonemes, audio in pipeline_cache[language_code](text, voice=voice_id, speed=speed):
                        value = audio.detach().cpu().numpy() if hasattr(audio, "detach") else audio
                        samples = np.asarray(value, dtype=np.float32).reshape(-1)
                        if samples.size:
                            chunks.append(samples)
                    if not chunks:
                        raise RuntimeError("Kokoro did not return any audio chunks.")
                    samples = np.concatenate(chunks)
                    if not np.isfinite(samples).all():
                        raise RuntimeError("Kokoro returned invalid audio samples.")
                    output.parent.mkdir(parents=True, exist_ok=True)
                    temporary = output.with_suffix(".tmp.wav")
                    sf.write(str(temporary), samples, 24_000, subtype="PCM_16", format="WAV")
                    temporary.replace(output)
                    duration = len(samples) / 24_000
                    conn.execute(
                        "UPDATE beats SET audio_path=?, audio_sig=?, duration_sec=?, audio_status='done', "
                        "audio_error=NULL, updated_at=datetime('now') WHERE id=?",
                        (relative, signature, duration, beat_id),
                    )
                    conn.commit()
                    emit(events_path, {"type": "log", "level": "success", "message": f"Narration generated · beat {beat['sort_order'] + 1} · {duration:.1f}s"})
                except Exception as exc:
                    message = str(exc)[:1000]
                    failures.append(f"Beat {beat['sort_order'] + 1}: {message}")
                    conn.execute(
                        "UPDATE beats SET audio_status='failed', audio_error=?, updated_at=datetime('now') WHERE id=?",
                        (message, beat_id),
                    )
                    conn.commit()
                    emit(events_path, {"type": "log", "level": "error", "message": f"Beat {beat['sort_order'] + 1} failed: {message}"})
                finally:
                    temporary = output.with_suffix(".tmp.wav")
                    if temporary.exists():
                        try:
                            temporary.unlink()
                        except OSError:
                            pass

                completed += 1
                emit(events_path, {"type": "progress", "progress": completed / total, "message": f"Narration {completed}/{total} beats processed"})

            if failures:
                message = f"Narration finished with {len(failures)} error(s). First error: {failures[0]}"
                emit(events_path, {"type": "error", "message": message})
                return 1
            emit(events_path, {"type": "complete", "progress": 1.0, "message": "Narration complete"})
            return 0
        finally:
            conn.close()
    finally:
        release_process_lock(lock_stream)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--payload", required=True)
    parser.add_argument("--events", required=True)
    parser.add_argument("--control", required=True)
    args = parser.parse_args()
    try:
        return run(Path(args.payload), Path(args.events), Path(args.control))
    except Exception as exc:
        emit(Path(args.events), {"type": "error", "message": str(exc)[:2000]})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
