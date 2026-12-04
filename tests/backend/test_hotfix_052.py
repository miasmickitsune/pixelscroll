"""Regressions for Pixelscroll 0.5.2: staged video jobs and custom styles."""
from __future__ import annotations

import threading
from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.main import app


def test_make_video_stage_context_forwards_worker_state(monkeypatch):
    seen = []

    class FakeContext:
        job_id = "job-regression-52"
        project_id = "project-52"
        db_path = Path("test.sqlite")
        pause_event = threading.Event()

        def report(self, progress, message):
            seen.append(("progress", progress, message))

        def log(self, message, level="info"):
            seen.append(("log", message, level))

        def check_pause(self):
            seen.append(("pause_check",))

    parent = FakeContext()

    def fake_audio(project_id, context, force=False):
        assert project_id == parent.project_id
        assert context.job_id == parent.job_id
        assert context.project_id == parent.project_id
        assert context.pause_event is parent.pause_event
        assert context.db_path == parent.db_path
        context.report(0.5, "audio midpoint")
        context.log("audio ok")
        context.check_pause()

    def fake_video(project_id, context, force=False):
        assert context.job_id == parent.job_id
        assert context.pause_event is parent.pause_event
        context.report(0.5, "video midpoint")
        context.check_pause()

    def run_worker(project_id, kind, worker):
        assert kind == "full_pipeline"
        worker(parent)
        return {"id": parent.job_id, "state": "done"}

    monkeypatch.setattr(main, "generate_project_audio", fake_audio)
    monkeypatch.setattr(main, "assemble_project_video", fake_video)
    monkeypatch.setattr(main, "start_job", run_worker)

    result = main.generate_full(parent.project_id)
    assert result["state"] == "done"
    assert ("progress", 0.225, "Narration: audio midpoint") in seen
    assert ("progress", 0.7250000000000001, "Video: video midpoint") in seen
    assert ("log", "audio ok", "info") in seen
    assert seen.count(("pause_check",)) == 3


def test_custom_art_style_updates_scene_and_character_prompts(tmp_path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Style Test", "genre": "storyteller"}).json()
        project_id = project["id"]
        character = client.post(
            f"/api/projects/{project_id}/characters",
            json={"name": "Mira", "description": "Short hair, green jacket", "key_traits": "red scarf"},
        )
        assert character.status_code == 201, character.text
        beat = client.post(
            f"/api/projects/{project_id}/beats",
            json={"text": "Mira finds a key.", "scene_description": "An old brass key on a desk."},
        )
        assert beat.status_code == 201, beat.text

        style = "Hand-painted gouache on textured cream paper; sage and copper colors, no watermarks."
        saved = client.put(f"/api/projects/{project_id}/images/style", json={"style": style})
        assert saved.status_code == 200, saved.text
        plan = saved.json()
        assert plan["style"] == style
        assert style in plan["opening_message"]
        assert style in plan["characters"][0]["prompt"]
        assert style in plan["units"][0]["prompt"]

        fetched = client.get(f"/api/projects/{project_id}/images/plan")
        assert fetched.status_code == 200
        assert fetched.json()["style"] == style
