from __future__ import annotations

import math
import sqlite3
import struct
import subprocess
import threading
import time
import wave
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.db import managed_connect
from app.jobs import get_job, mark_interrupted_jobs, start_job
from app.main import app
from app.pipelines.assemble import _ass_time, _split_sentences, _wrap_caption, assemble_project_video, get_video_info
from app.pipelines.audio import audio_signature


class DummyContext:
    def check_pause(self):
        return None

    def report(self, progress: float, message: str):
        return None

    def log(self, message: str, level: str = "info"):
        return None


def _make_wav(path: Path, duration: float = 1.2):
    path.parent.mkdir(parents=True, exist_ok=True)
    sample_rate = 24_000
    count = int(sample_rate * duration)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        frames = b"".join(
            struct.pack("<h", int(5000 * math.sin(2 * math.pi * 220 * i / sample_rate)))
            for i in range(count)
        )
        output.writeframes(frames)


def test_cors_allows_frontend_put_requests(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        response = client.options(
            "/api/projects/proj-test/images/style",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "content-type",
            },
        )
    assert response.status_code == 200
    assert "PUT" in response.headers.get("access-control-allow-methods", "")


def test_audio_video_status_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Production Status", "genre": "storyteller"}).json()
        diagnostics = client.get("/api/system/diagnostics")
        assert diagnostics.status_code == 200
        assert "kokoro_available" in diagnostics.json()
        if __import__("shutil").which("ffmpeg"):
            assert diagnostics.json()["ffmpeg_libx264_available"] is True
            assert diagnostics.json()["ffmpeg_subtitles_available"] is True
        audio = client.get(f"/api/projects/{project['id']}/audio")
        video = client.get(f"/api/projects/{project['id']}/video")
        assert audio.status_code == 200
        assert audio.json() == []
        assert video.status_code == 200
        assert video.json()["available"] is False
        assert client.get(f"/api/projects/{project['id']}/video/preview").status_code == 404


def test_job_runner_persists_progress_and_logs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Job Test", "genre": "explainer"}).json()
        def worker(context):
            context.report(0.4, "Preparing test output")
            context.report(0.8, "Finishing test output")
        created = start_job(project["id"], "test", worker)
        deadline = time.monotonic() + 3
        latest = created
        while time.monotonic() < deadline:
            latest = get_job(project["id"], created["id"])
            if latest["state"] in {"done", "error", "paused"}:
                break
            time.sleep(0.02)
        assert latest["state"] == "done"
        assert latest["progress"] == 1.0
        assert any("Preparing test output" in event["message"] for event in latest["logs"])


def test_job_runner_prevents_parallel_jobs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    release = threading.Event()
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Single Job", "genre": "comic"}).json()
        first = start_job(project["id"], "blocking", lambda context: release.wait(2))
        with pytest.raises(HTTPException) as error:
            start_job(project["id"], "second", lambda context: None)
        assert error.value.status_code == 409
        release.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            latest = get_job(project["id"], first["id"])
            if latest["state"] == "done":
                break
            time.sleep(0.02)
        assert latest["state"] == "done"


def test_running_jobs_are_marked_interrupted_on_startup(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Interrupted Job", "genre": "storyteller"}).json()
        db_path = Path(project["project_path"]) / "project.sqlite"
        with managed_connect(db_path) as conn:
            conn.execute(
                "INSERT INTO job_runs(id,kind,state,progress,message,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                ("job-test-interrupt", "video", "running", 0.3, "Rendering", "2026-01-01", "2026-01-01"),
            )
        mark_interrupted_jobs()
        job = get_job(project["id"], "job-test-interrupt")
        assert job["state"] == "interrupted"
        assert any("Interrupted by application shutdown" in event["message"] for event in job["logs"])


def test_caption_helpers_keep_cues_readable():
    assert _ass_time(65.239) == "0:01:05.24"
    cues = _split_sentences("First sentence. " + "A very long sentence " * 8)
    assert all(len(cue) <= 84 for cue in cues)
    wrapped = _wrap_caption("A short line that should wrap cleanly across two lines without overflowing the caption area.")
    assert r"\N" in wrapped


@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="FFmpeg is not installed")
def test_video_pipeline_renders_a_complete_single_beat(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Render Test", "genre": "storyteller"}).json()
        beat = client.post(
            f"/api/projects/{project['id']}/beats",
            json={"text": "A small lighthouse watches over the harbour.", "scene_description": "A lighthouse at dusk."},
        ).json()
        image = BytesIO()
        Image.new("RGB", (1280, 720), (55, 80, 130)).save(image, format="PNG")
        upload = client.post(
            f"/api/projects/{project['id']}/image-units/{beat['image_unit_id']}/image",
            files={"file": ("scene.png", image.getvalue(), "image/png")},
        )
        assert upload.status_code == 200

        project_dir = Path(project["project_path"])
        audio_path = project_dir / "audio" / f"{beat['id']}.wav"
        _make_wav(audio_path)
        with sqlite3.connect(project_dir / "project.sqlite") as conn:
            conn.execute(
                "UPDATE beats SET audio_path=?,audio_sig=?,audio_status='done',duration_sec=? WHERE id=?",
                (f"audio/{beat['id']}.wav", audio_signature("A small lighthouse watches over the harbour.", "af_heart", 1.0), 1.2, beat["id"]),
            )

        output = assemble_project_video(project["id"], DummyContext(), force=True)
        assert output.is_file()
        assert output.stat().st_size > 10_000
        assert get_video_info(project["id"])["available"] is True
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "json", str(output)],
            capture_output=True, text=True, check=True,
        )
        assert '"codec_type": "video"' in probe.stdout
        assert '"codec_type": "audio"' in probe.stdout
        assert '"width": 1920' in probe.stdout


def test_kokoro_audio_pipeline_with_stubbed_engine(tmp_path: Path, monkeypatch):
    import sys
    import types
    import numpy as np

    from app.pipelines import audio as audio_pipeline
    from app.pipelines.audio import generate_project_audio, list_audio_assets

    calls = {"pipeline": 0, "inference": 0}

    class FakePipeline:
        def __init__(self, lang_code: str):
            calls["pipeline"] += 1
            assert lang_code == "a"

        def __call__(self, text: str, voice: str, speed: float):
            calls["inference"] += 1
            yield (None, None, np.full(24_000, 0.05, dtype=np.float32))

    fake_module = types.ModuleType("kokoro")
    fake_module.KPipeline = FakePipeline
    monkeypatch.setitem(sys.modules, "kokoro", fake_module)
    audio_pipeline._pipeline_cache.clear()
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))

    class Context:
        def check_pause(self):
            return None
        def report(self, progress: float, message: str):
            return None
        def log(self, message: str, level: str = "info"):
            return None

    try:
        with TestClient(app) as client:
            project = client.post("/api/projects", json={"title": "Kokoro Stub", "genre": "storyteller"}).json()
            beat = client.post(
                f"/api/projects/{project['id']}/beats",
                json={"text": "The lantern flickered in the rain.", "scene_description": "A lantern in a storm."},
            ).json()
            second_beat = client.post(
                f"/api/projects/{project['id']}/beats",
                json={"text": "A ship appeared beyond the harbour wall.", "scene_description": "A ship in the fog."},
            ).json()
            generate_project_audio(project["id"], Context(), force=False, beat_ids={beat["id"]})
            assets = list_audio_assets(project["id"])
            assert assets[0]["audio_available"] is True
            assert assets[0]["audio_status"] == "done"
            assert assets[0]["duration_sec"] == pytest.approx(1.0, abs=0.02)
            assert assets[1]["beat_id"] == second_beat["id"]
            assert assets[1]["audio_available"] is False
            assert calls["pipeline"] == 1
            assert calls["inference"] == 1

            # A second pass with unchanged narration reuses the existing WAV.
            generate_project_audio(project["id"], Context(), force=False, beat_ids={beat["id"]})
            assert calls["inference"] == 1

            changed = client.patch(f"/api/projects/{project['id']}/beats/{beat['id']}", json={"text": "The lantern went dark."})
            assert changed.status_code == 200
            stale_assets = list_audio_assets(project["id"])
            assert stale_assets[0]["audio_available"] is True
            assert stale_assets[0]["audio_current"] is False
            generate_project_audio(project["id"], Context(), force=False, beat_ids={beat["id"]})
            assert calls["inference"] == 2
            assert list_audio_assets(project["id"])[0]["audio_current"] is True
    finally:
        audio_pipeline._pipeline_cache.clear()


@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="FFmpeg is not installed")
def test_video_crossfade_preserves_combined_narration_duration(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Crossfade Test", "genre": "storyteller"}).json()
        beats = []
        for index, duration in enumerate((1.2, 1.5), start=1):
            beat = client.post(
                f"/api/projects/{project['id']}/beats",
                json={"text": f"Narration line {index}.", "scene_description": f"Scene {index}."},
            ).json()
            image = BytesIO()
            Image.new("RGB", (1280, 720), (40 * index, 70, 120)).save(image, format="PNG")
            upload = client.post(
                f"/api/projects/{project['id']}/image-units/{beat['image_unit_id']}/image",
                files={"file": (f"scene-{index}.png", image.getvalue(), "image/png")},
            )
            assert upload.status_code == 200
            project_dir = Path(project["project_path"])
            audio_path = project_dir / "audio" / f"{beat['id']}.wav"
            _make_wav(audio_path, duration)
            with sqlite3.connect(project_dir / "project.sqlite") as conn:
                conn.execute(
                    "UPDATE beats SET audio_path=?,audio_sig=?,audio_status='done',duration_sec=? WHERE id=?",
                    (f"audio/{beat['id']}.wav", audio_signature(f"Narration line {index}.", "af_heart", 1.0), duration, beat["id"]),
                )
            beats.append(beat)

        output = assemble_project_video(project["id"], DummyContext(), force=True)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(output)],
            capture_output=True, text=True, check=True,
        )
        assert float(probe.stdout.strip()) == pytest.approx(2.7, abs=0.06)


def test_project_cannot_be_deleted_while_a_job_is_running(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    release = threading.Event()
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Protected Project", "genre": "storyteller"}).json()
        job = start_job(project["id"], "blocking", lambda context: release.wait(2))
        response = client.delete(f"/api/projects/{project['id']}")
        assert response.status_code == 409
        assert "production job is running" in response.json()["detail"].lower()
        release.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            latest = get_job(project["id"], job["id"])
            if latest["state"] == "done":
                break
            time.sleep(0.02)
        deleted = client.delete(f"/api/projects/{project['id']}")
        assert deleted.status_code == 200
