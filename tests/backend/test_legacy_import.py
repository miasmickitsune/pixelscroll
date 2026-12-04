from __future__ import annotations

import io
import json
import wave
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.pipelines.audio import audio_signature


def _wav_bytes() -> bytes:
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24_000)
        wav.writeframes(b"\x00\x00" * 24_000)
    return stream.getvalue()


def _png_bytes(color: tuple[int, int, int]) -> bytes:
    stream = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(stream, format="PNG")
    return stream.getvalue()


def _legacy_archive() -> bytes:
    beat_text = "Mira enters the harbor."
    voice_id = "af_bella"
    speed = 1.05
    project = {
        "id": "proj-old12345",
        "title": "The Old Harbor",
        "genre": "comic",
        "mode": "multi_voice",
        "narrator_voice_id": "af_heart",
        "burn_subtitles": True,
        "video_zoom": 0.07,
        "framing": "fit",
        "images_per_group": 3,
        "page_orient": "portrait",
        "subtitle_size": 44,
        "characters": [{
            "id": "char-old1",
            "name": "Mira",
            "description": "A young sailor in a blue coat.",
            "key_traits": "silver pendant, short black hair",
            "voice_id": voice_id,
            "voice_speed": speed,
            "reference_image": "mira.png",
        }],
        "beats": [
            {
                "id": "beat-old1", "text": beat_text, "character_ids": ["char-old1"],
                "primary_character_id": "char-old1", "scene_description": "Wide harbor view.",
                "extra_scene_descriptions": [], "hold_image": False, "kind": "beat",
                "hold_sec": 4.0, "audio_sig": audio_signature(beat_text, voice_id, speed),
                "duration_sec": 1.0, "audio_path": r"C:\old\audio\beat-old1.wav",
                "audio_status": "done", "image_path": r"C:\old\images\beat-old1_v1.png",
                "extra_image_paths": [], "image_status": "done", "image_attempt": 1, "order": 0,
            },
            {
                "id": "beat-old2", "text": "A ship emerges from the fog.",
                "character_ids": ["char-old1"], "primary_character_id": "char-old1",
                "scene_description": "A ship appears behind Mira.", "extra_scene_descriptions": [],
                "hold_image": True, "kind": "beat", "hold_sec": 4.0,
                "audio_sig": None, "duration_sec": None, "audio_path": None,
                "audio_status": "pending", "image_path": None, "extra_image_paths": [],
                "image_status": "pending", "image_attempt": 0, "order": 1,
            },
            {
                "id": "beat-old3", "text": "The water begins to glow.",
                "character_ids": [], "primary_character_id": None,
                "scene_description": "Blue light beneath the water.",
                "extra_scene_descriptions": ["Close-up of glowing ripples."],
                "hold_image": False, "kind": "beat", "hold_sec": 4.0,
                "audio_sig": None, "duration_sec": None, "audio_path": None,
                "audio_status": "pending", "image_path": r"C:\old\images\beat-old3.png",
                "extra_image_paths": [r"C:\old\images\beat-old3_extra1.png"],
                "image_status": "done", "image_attempt": 0, "order": 2,
            },
        ],
    }

    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("OldProject/project.json", json.dumps(project))
        archive.writestr("OldProject/chatgpt_style.txt", "Painterly blue-hour illustration.")
        archive.writestr("OldProject/characters/mira.png", _png_bytes((20, 80, 140)))
        archive.writestr("OldProject/audio/beat-old1.wav", _wav_bytes())
        archive.writestr("OldProject/images/beat-old1.png", _png_bytes((100, 20, 20)))
        archive.writestr("OldProject/images/beat-old1_v1.png", _png_bytes((20, 100, 20)))
        archive.writestr("OldProject/images/beat-old3.png", _png_bytes((20, 20, 100)))
        archive.writestr("OldProject/images/beat-old3_extra1.png", _png_bytes((100, 100, 20)))
        archive.writestr("OldProject/video/output.mp4", b"legacy-video-placeholder")
        archive.writestr("OldProject/video/captions.ass", "[Script Info]\n")
    return memory.getvalue()


def test_legacy_project_import_preserves_project_and_assets(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        response = client.post(
            "/api/projects/import-legacy",
            files={"file": ("old-project.zip", _legacy_archive(), "application/zip")},
        )
        assert response.status_code == 201, response.text
        project = response.json()
        assert project["title"] == "The Old Harbor"
        assert project["genre"] == "comic"
        assert project["settings"]["images_per_group"] == 3

        project_dir = Path(project["project_path"])
        assert (project_dir / "manifest.json").is_file()
        assert list((project_dir / "characters").glob("*.png"))
        assert (project_dir / "video/exports/output.mp4").read_bytes() == b"legacy-video-placeholder"
        assert (project_dir / "video/captions.ass").read_text() == "[Script Info]\n"
        assert (project_dir / "chatgpt_style.txt").exists() is False
        assert client.get(f"/api/projects/{project['id']}").status_code == 200

        import sqlite3
        connection = sqlite3.connect(project_dir / "project.sqlite")
        connection.row_factory = sqlite3.Row
        try:
            characters = connection.execute("SELECT * FROM characters").fetchall()
            beats = connection.execute("SELECT * FROM beats ORDER BY sort_order").fetchall()
            images = connection.execute("SELECT * FROM image_versions ORDER BY beat_id,shot_index,version_number").fetchall()
            settings = {row["key"]: json.loads(row["value"]) for row in connection.execute("SELECT key,value FROM project_settings")}
        finally:
            connection.close()

        assert len(characters) == 1
        assert characters[0]["name"] == "Mira"
        assert characters[0]["reference_image"].startswith("characters/")
        assert len(beats) == 3
        assert beats[0]["audio_status"] == "done"
        assert beats[0]["audio_path"].startswith("audio/")
        assert beats[0]["image_unit_id"] == beats[1]["image_unit_id"]
        assert beats[2]["image_unit_id"] != beats[1]["image_unit_id"]
        assert any(row["shot_index"] == 1 for row in images)
        active_primary = [row for row in images if row["beat_id"] == beats[0]["id"] and row["shot_index"] == 0 and row["is_active"]]
        assert len(active_primary) == 1 and active_primary[0]["version_number"] == 2
        assert settings["image_style"] == "Painterly blue-hour illustration."


def test_legacy_import_rejects_path_traversal(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w") as archive:
        archive.writestr("../project.json", "{}")
    with TestClient(app) as client:
        response = client.post(
            "/api/projects/import-legacy",
            files={"file": ("unsafe.zip", archive_bytes.getvalue(), "application/zip")},
        )
    assert response.status_code == 400
    assert not (tmp_path / "project.json").exists()


def test_legacy_import_rejects_invalid_metadata(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w") as archive:
        archive.writestr("Project/project.json", "{not json")
    with TestClient(app) as client:
        response = client.post(
            "/api/projects/import-legacy",
            files={"file": ("invalid.zip", archive_bytes.getvalue(), "application/zip")},
        )
    assert response.status_code == 400
    assert "invalid" in response.json()["detail"].lower()
