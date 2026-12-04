from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from app.db import initialize_project_database, managed_connect
from app.pipelines.audio import audio_signature


def _make_audio_project(tmp_path: Path) -> tuple[Path, Path]:
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    (project_dir / "audio").mkdir()
    db_path = project_dir / "project.sqlite"
    initialize_project_database(db_path)
    with managed_connect(db_path) as conn:
        conn.execute(
            "INSERT INTO project_settings(key,value) VALUES(?,?)",
            ("narrator_voice_id", json.dumps("af_heart")),
        )
        conn.execute(
            "INSERT INTO beats(id,text,scene_description,kind,character_ids,extra_scene_descriptions,"
            "hold_sec,audio_status,sort_order,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("beat-1", "A small test sentence.", "", "beat", "[]", "[]", 4.0, "pending", 0, "2026-01-01", "2026-01-01"),
        )
    return project_dir, db_path


def _fake_kokoro(tmp_path: Path) -> Path:
    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    (stub_dir / "kokoro.py").write_text(
        "import numpy as np\n"
        "class KPipeline:\n"
        "    def __init__(self, lang_code): self.lang_code = lang_code\n"
        "    def __call__(self, text, voice, speed):\n"
        "        yield text, 'test-phonemes', np.full(24000, 0.1, dtype=np.float32)\n",
        encoding="utf-8",
    )
    return stub_dir


def _run_worker(tmp_path: Path, project_dir: Path, db_path: Path, *, pause: bool = False, mode: str = "single_narrator"):
    worker = Path(__file__).resolve().parents[2] / "backend" / "worker" / "audio_worker.py"
    events = tmp_path / "events.jsonl"
    control = tmp_path / "pause.request"
    if pause:
        control.write_text("pause", encoding="ascii")
    payload = {
        "db_path": str(db_path),
        "project_dir": str(project_dir),
        "mode": mode,
        "force": False,
        "beat_ids": None,
        "lock_path": str(tmp_path / "audio-inference.lock"),
    }
    payload_path = tmp_path / "payload.json"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")
    env = dict(os.environ)
    stub_dir = _fake_kokoro(tmp_path)
    env["PYTHONPATH"] = str(stub_dir) + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run(
        [sys.executable, str(worker), "--payload", str(payload_path), "--events", str(events), "--control", str(control)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    event_rows = [json.loads(line) for line in events.read_text(encoding="utf-8").splitlines()] if events.exists() else []
    return result, event_rows


def test_isolated_audio_worker_generates_wav_and_updates_project_database(tmp_path: Path):
    project_dir, db_path = _make_audio_project(tmp_path)
    result, events = _run_worker(tmp_path, project_dir, db_path)
    assert result.returncode == 0, result.stderr
    assert (project_dir / "audio" / "beat-1.wav").is_file()
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT audio_status,audio_path,audio_sig,duration_sec FROM beats WHERE id='beat-1'").fetchone()
    assert row[0] == "done"
    assert row[1] == "audio/beat-1.wav"
    assert row[2] == audio_signature("A small test sentence.", "af_heart", 1.0)
    assert row[3] == 1.0
    assert any(event["type"] == "complete" for event in events)


def test_isolated_audio_worker_honours_pause_before_start(tmp_path: Path):
    project_dir, db_path = _make_audio_project(tmp_path)
    result, events = _run_worker(tmp_path, project_dir, db_path, pause=True)
    assert result.returncode == 75
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT audio_status FROM beats WHERE id='beat-1'").fetchone()
    assert row[0] == "pending"
    assert any(event["type"] == "paused" for event in events)

def test_isolated_worker_uses_global_speed(tmp_path):
    project_dir, db_path = _make_audio_project(tmp_path)
    with managed_connect(db_path) as conn:
        conn.execute("INSERT INTO project_settings(key,value) VALUES(?,?)", ("narrator_speed", json.dumps(0.9)))
    result, _ = _run_worker(tmp_path, project_dir, db_path)
    assert result.returncode == 0, result.stderr
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT audio_sig FROM beats").fetchone()[0] == audio_signature("A small test sentence.", "af_heart", 0.9)


def test_worker_audition_has_no_project_database(tmp_path):
    import wave
    worker = Path(__file__).resolve().parents[2] / "backend" / "worker" / "audio_worker.py"
    payload = tmp_path / "payload.json"
    payload.write_text(json.dumps({"audition": {"text": "Custom sample", "voice_id": "am_onyx", "speed": 0.9},
                                   "lock_path": str(tmp_path / "audio.lock")}))
    env = dict(os.environ)
    env["PYTHONPATH"] = str(_fake_kokoro(tmp_path)) + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run([sys.executable, str(worker), "--payload", str(payload),
                             "--events", str(tmp_path / "events.jsonl"), "--control", str(tmp_path / "pause.request")],
                            capture_output=True, text=True, env=env, timeout=60)
    assert result.returncode == 0, result.stderr
    with wave.open(str(tmp_path / "audition.wav"), "rb") as audio:
        assert audio.getframerate() == 24000
        assert audio.getnframes() == 24000
    assert not list(tmp_path.rglob("*.sqlite"))
