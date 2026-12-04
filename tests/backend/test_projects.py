from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_project_lifecycle(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        created = client.post(
            "/api/projects",
            json={"title": "The Glass Harbor", "genre": "comic"},
        )
        assert created.status_code == 201, created.text
        project = created.json()
        assert project["title"] == "The Glass Harbor"
        assert project["mode"] == "multi_voice"
        assert project["settings"]["images_per_group"] == 3

        folder = Path(project["project_path"])
        assert (folder / "manifest.json").is_file()
        assert (folder / "project.sqlite").is_file()
        for name in ("characters", "audio", "images", "video", "video/exports"):
            assert (folder / name).is_dir()

        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["project_id"] == project["id"]

        updated = client.patch(
            f"/api/projects/{project['id']}/settings",
            json={"video_zoom": 0.08, "subtitle_size": 48, "burn_subtitles": False},
        )
        assert updated.status_code == 200
        assert updated.json()["settings"]["video_zoom"] == 0.08
        assert updated.json()["settings"]["subtitle_size"] == 48
        assert updated.json()["settings"]["burn_subtitles"] is False

        listed = client.get("/api/projects")
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        deleted = client.delete(f"/api/projects/{project['id']}")
        assert deleted.status_code == 200
        assert deleted.json()["status"] == "deleted"
        assert not folder.exists()
        assert client.get(f"/api/projects/{project['id']}").status_code == 404


def test_explainer_defaults_to_single_narrator(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        response = client.post(
            "/api/projects",
            json={"title": "A Small Explanation", "genre": "explainer"},
        )
        assert response.status_code == 201
        project = response.json()
        assert project["mode"] == "single_narrator"
        assert project["settings"]["images_per_group"] == 1


def test_invalid_settings_are_rejected(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        response = client.post(
            "/api/projects",
            json={"title": "Test", "genre": "storyteller"},
        )
        project_id = response.json()["id"]
        bad = client.patch(
            f"/api/projects/{project_id}/settings",
            json={"video_zoom": 0.8, "images_per_group": 8},
        )
        assert bad.status_code == 422


def test_project_backup_restore_round_trip(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        created = client.post(
            "/api/projects",
            json={"title": "A Backup Story", "genre": "storyteller"},
        )
        assert created.status_code == 201
        original = created.json()
        project_dir = Path(original["project_path"])
        (project_dir / "characters" / "hero.png").write_bytes(b"character-sheet")
        (project_dir / "images" / "scene.png").write_bytes(b"scene-image")
        (project_dir / "video" / "exports" / "final.mp4").write_bytes(b"final-video")

        backup = client.get(f"/api/projects/{original['id']}/backup")
        assert backup.status_code == 200
        assert backup.headers["content-type"].startswith("application/zip")
        assert backup.content[:2] == b"PK"

        restored_response = client.post(
            "/api/projects/restore",
            files={"file": ("A Backup Story.pixelscroll", backup.content, "application/zip")},
        )
        assert restored_response.status_code == 201, restored_response.text
        restored = restored_response.json()
        assert restored["id"] != original["id"]
        assert restored["restored_with_new_id"] is True
        restored_dir = Path(restored["project_path"])
        assert (restored_dir / "characters" / "hero.png").read_bytes() == b"character-sheet"
        assert (restored_dir / "images" / "scene.png").read_bytes() == b"scene-image"
        assert (restored_dir / "video" / "exports" / "final.mp4").read_bytes() == b"final-video"
        assert restored["settings"]["images_per_group"] == 1


def test_restore_rejects_path_traversal(tmp_path: Path, monkeypatch):
    import io
    import zipfile

    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    malicious = io.BytesIO()
    with zipfile.ZipFile(malicious, "w") as archive:
        archive.writestr("../outside.txt", "not safe")
    with TestClient(app) as client:
        response = client.post(
            "/api/projects/restore",
            files={"file": ("bad.pixelscroll", malicious.getvalue(), "application/zip")},
        )
    assert response.status_code == 400
    assert not (tmp_path / "outside.txt").exists()


def test_backup_can_exclude_video_exports(tmp_path: Path, monkeypatch):
    import io
    import zipfile

    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        created = client.post("/api/projects", json={"title": "No Export", "genre": "comic"})
        project = created.json()
        project_dir = Path(project["project_path"])
        (project_dir / "video" / "exports" / "large.mp4").write_bytes(b"video")
        response = client.get(f"/api/projects/{project['id']}/backup?include_exports=false")
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            names = set(archive.namelist())
        assert "video/exports/large.mp4" not in names
        assert "manifest.json" in names


def test_restore_rejects_tampered_backup_file(tmp_path: Path, monkeypatch):
    import io
    import zipfile

    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        created = client.post("/api/projects", json={"title": "Checksum Test", "genre": "explainer"})
        project = created.json()
        backup = client.get(f"/api/projects/{project['id']}/backup")
        assert backup.status_code == 200

        tampered = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(backup.content), "r") as source, zipfile.ZipFile(tampered, "w") as target:
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename == "manifest.json":
                    data += b" "
                target.writestr(item, data)

        response = client.post(
            "/api/projects/restore",
            files={"file": ("tampered.pixelscroll", tampered.getvalue(), "application/zip")},
        )
    assert response.status_code == 400
    assert "verification failed" in response.json()["detail"].lower()


def test_character_crud_and_reference_sheet(tmp_path: Path, monkeypatch):
    from io import BytesIO
    from PIL import Image

    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    image = BytesIO()
    Image.new("RGB", (32, 48), (120, 80, 180)).save(image, format="PNG")
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Character Test", "genre": "storyteller"}).json()
        created = client.post(f"/api/projects/{project['id']}/characters", json={
            "name": "Mira", "description": "A young traveller", "key_traits": "silver eye, red scarf",
            "voice_id": None, "voice_speed": 1.0,
        })
        assert created.status_code == 201, created.text
        character = created.json()
        assert character["name"] == "Mira"

        upload = client.post(
            f"/api/projects/{project['id']}/characters/{character['id']}/reference-image",
            files={"file": ("mira.png", image.getvalue(), "image/png")},
        )
        assert upload.status_code == 200, upload.text
        assert upload.json()["reference_image"].endswith(".png")
        fetched = client.get(f"/api/projects/{project['id']}/characters/{character['id']}/reference-image")
        assert fetched.status_code == 200
        assert fetched.headers["content-type"].startswith("image/png")

        updated = client.patch(f"/api/projects/{project['id']}/characters/{character['id']}", json={"name": "Mira Vale"})
        assert updated.status_code == 200
        assert updated.json()["name"] == "Mira Vale"
        deleted = client.delete(f"/api/projects/{project['id']}/characters/{character['id']}")
        assert deleted.status_code == 200
        assert client.get(f"/api/projects/{project['id']}/characters").json() == []


def test_script_json_ingestion_appends_and_groups_beats(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Beat Test", "genre": "comic"}).json()
        payload = {
            "characters": [{"name": "Mira", "description": "Young traveller", "key_traits": "red scarf"}],
            "beats": [
                {"text": "Mira enters the station.", "character_names": ["Mira"], "primary_character_name": "Mira", "scene_description": "Wide shot of a station"},
                {"text": "She looks around.", "character_names": ["Mira"], "primary_character_name": "Mira", "scene_description": "Close-up"},
                {"text": "A train arrives.", "character_names": [], "primary_character_name": None, "scene_description": "Train entering platform"},
                {"text": "The doors open.", "character_names": [], "primary_character_name": None, "scene_description": "Train doors open"},
            ],
        }
        response = client.post(f"/api/projects/{project['id']}/beats/ingest-json", json={"raw_json": json.dumps(payload)})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["created_characters"] == 1
        assert result["appended_beats"] == 4
        beats = result["beats"]
        assert beats[0]["image_unit_id"] == beats[1]["image_unit_id"] == beats[2]["image_unit_id"]
        assert beats[3]["image_unit_id"] != beats[2]["image_unit_id"]
        assert beats[1]["hold_image"] is True
        assert beats[0]["character_ids"] == [result["characters"][0]["id"]]

        second = client.post(f"/api/projects/{project['id']}/beats/ingest-json", json={"raw_json": json.dumps({"characters": [], "beats": [{"text": "A new beat", "character_names": [], "scene_description": "A road"}]})})
        assert second.status_code == 200
        assert second.json()["appended_beats"] == 1
        assert len(client.get(f"/api/projects/{project['id']}/beats").json()) == 5


def test_beat_edit_share_previous_and_grouping_endpoint(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Grouping Test", "genre": "storyteller"}).json()
        first = client.post(f"/api/projects/{project['id']}/beats", json={"text": "First"}).json()
        second = client.post(f"/api/projects/{project['id']}/beats", json={"text": "Second"}).json()
        changed = client.patch(f"/api/projects/{project['id']}/beats/{second['id']}", json={"share_previous_image": True})
        assert changed.status_code == 200, changed.text
        assert changed.json()["image_unit_id"] == first["image_unit_id"]
        assert changed.json()["hold_image"] is True

        grouped = client.post(f"/api/projects/{project['id']}/grouping", json={"per_image": 1, "orient": "portrait"})
        assert grouped.status_code == 200
        assert grouped.json()["beats"][0]["image_unit_id"] != grouped.json()["beats"][1]["image_unit_id"]


def test_script_prompt_endpoint_returns_project_specific_prompt(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        response = client.get("/api/prompts/script-to-json?genre=explainer")
        assert response.status_code == 200
        assert "one narration line per beat" in response.json()["prompt"]
