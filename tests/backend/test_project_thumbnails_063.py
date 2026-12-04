from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


def sample_image(format: str = "PNG", size: tuple[int, int] = (1000, 600)) -> bytes:
    payload = io.BytesIO()
    Image.new("RGB", size, (81, 100, 145)).save(payload, format=format)
    return payload.getvalue()


def test_thumbnail_upload_replace_remove_and_backup(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "A Novel Episode", "genre": "storyteller"}).json()
        id = project["id"]
        assert project["has_thumbnail"] is False
        assert project["thumbnail_version"] is None
        assert client.get(f"/api/projects/{id}/thumbnail").status_code == 404

        first = client.post(f"/api/projects/{id}/thumbnail", files={"file": ("cover.png", sample_image(), "image/png")})
        assert first.status_code == 200, first.text
        assert first.json()["has_thumbnail"] is True
        assert first.json()["thumbnail_version"]
        asset = client.get(f"/api/projects/{id}/thumbnail")
        assert asset.status_code == 200
        assert asset.headers["content-type"].startswith("image/webp")
        assert asset.headers["cache-control"] == "no-store"
        with Image.open(io.BytesIO(asset.content)) as image:
            assert image.width == 1000
            assert image.height == 600
        listed = client.get("/api/projects").json()
        assert listed[0]["has_thumbnail"] is True
        assert listed[0]["thumbnail_version"]

        backup = client.get(f"/api/projects/{id}/backup")
        assert backup.status_code == 200
        with zipfile.ZipFile(io.BytesIO(backup.content)) as archive:
            assert "thumbnail.webp" in archive.namelist()
            original_thumb = archive.read("thumbnail.webp")
        restored = client.post("/api/projects/restore", files={"file": ("episode.pixelscroll", backup.content, "application/zip")})
        assert restored.status_code == 201, restored.text
        restored_id = restored.json()["id"]
        assert restored_id != id
        assert restored.json()["has_thumbnail"] is True
        assert client.get(f"/api/projects/{restored_id}/thumbnail").content == original_thumb

        replaced = client.post(f"/api/projects/{id}/thumbnail", files={"file": ("next.jpg", sample_image("JPEG", (200, 200)), "image/jpeg")})
        assert replaced.status_code == 200
        with Image.open(io.BytesIO(client.get(f"/api/projects/{id}/thumbnail").content)) as image:
            assert image.size == (200, 200)
        removed = client.delete(f"/api/projects/{id}/thumbnail")
        assert removed.status_code == 200
        assert removed.json()["has_thumbnail"] is False
        assert client.get(f"/api/projects/{id}/thumbnail").status_code == 404
        assert client.get(f"/api/projects/{restored_id}/thumbnail").status_code == 200


def test_thumbnail_validation_keeps_existing_asset(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"title": "Validation", "genre": "explainer"}).json()
        url = f"/api/projects/{project['id']}/thumbnail"
        client.post(url, files={"file": ("cover.png", sample_image(), "image/png")})
        original = client.get(url).content
        assert client.post(url, files={"file": ("fake.png", b"not an image", "image/png")}).status_code == 400
        assert client.post(url, files={"file": ("too-large.png", b"a" * (10 * 1024 * 1024 + 1), "image/png")}).status_code == 413
        assert client.post(url, files={"file": ("empty.png", b"", "image/png")}).status_code == 400
        assert client.get(url).content == original
