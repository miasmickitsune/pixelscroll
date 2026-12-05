from __future__ import annotations

import io
import json
import os
import shutil
import warnings
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import APP_VERSION, get_projects_root
from .db import catalog_connection, initialize_project_database, managed_connect
from .schemas import ProjectCreate, ProjectSettingsUpdate

DEFAULT_SETTINGS: dict[str, object] = {
    "narrator_voice_id": "af_heart",
    "narrator_speed": 1.0,
    "burn_subtitles": True,
    "video_zoom": 0.05,
    "framing": "fit",
    "subtitle_size": 42,
    "images_per_group": 3,
    "page_orient": "portrait",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _project_id() -> str:
    return f"proj-{uuid.uuid4().hex[:8]}"


def _row_to_dict(row: sqlite3.Row) -> dict[str, object]:
    return {key: row[key] for key in row.keys()}


def _read_project_settings(project_db: Path) -> dict[str, object]:
    conn = sqlite3.connect(project_db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT key, value FROM project_settings").fetchall()
        result: dict[str, object] = {}
        for row in rows:
            try:
                result[row["key"]] = json.loads(row["value"])
            except (TypeError, json.JSONDecodeError):
                result[row["key"]] = row["value"]
        return result
    finally:
        conn.close()


def _write_settings(project_db: Path, values: dict[str, object]) -> None:
    conn = sqlite3.connect(project_db)
    try:
        conn.execute("BEGIN IMMEDIATE")
        for key, value in values.items():
            conn.execute(
                "INSERT INTO project_settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()



# Project thumbnails are stored inside the project folder, not in the global catalog.
# This allows backups and project copies to retain the thumbnail with no migration.
THUMBNAIL_NAME = "thumbnail.webp"
MAX_THUMBNAIL_UPLOAD = 10 * 1024 * 1024
MAX_THUMBNAIL_PIXELS = 40_000_000


def _thumbnail_data(project_path: str | Path) -> dict[str, object]:
    thumbnail = Path(project_path) / THUMBNAIL_NAME
    try:
        if thumbnail.is_symlink() or not thumbnail.is_file():
            return {"has_thumbnail": False, "thumbnail_version": None}
        return {"has_thumbnail": True, "thumbnail_version": str(thumbnail.stat().st_mtime_ns)}
    except OSError:
        return {"has_thumbnail": False, "thumbnail_version": None}


def _touch_project(project: dict[str, object]) -> None:
    updated = now_iso()
    with catalog_connection() as conn:
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (updated, project["id"]))
    manifest_path = Path(str(project["project_path"])) / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["updated_at"] = updated
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        pass


def _thumbnail_project_directory(project_id: str) -> tuple[dict[str, object], Path]:
    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    if project_dir.parent != get_projects_root().resolve():
        raise HTTPException(status_code=409, detail="Project folder is outside the project library")
    return project, project_dir


def project_thumbnail_path(project_id: str) -> Path:
    _, project_dir = _thumbnail_project_directory(project_id)
    return project_dir / THUMBNAIL_NAME


def save_project_thumbnail(project_id: str, upload: UploadFile) -> dict[str, object]:
    project, project_dir = _thumbnail_project_directory(project_id)
    buffer = bytearray()
    while True:
        block = upload.file.read(1024 * 1024)
        if not block:
            break
        buffer.extend(block)
        if len(buffer) > MAX_THUMBNAIL_UPLOAD:
            raise HTTPException(status_code=413, detail="Thumbnail must be 10 MB or smaller")
    if not buffer:
        raise HTTPException(status_code=400, detail="Choose an image to upload")

    destination = project_dir / THUMBNAIL_NAME
    temporary = destination.with_name(f".thumbnail-{uuid.uuid4().hex}.tmp")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(buffer)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"}:
                    raise HTTPException(status_code=415, detail="Choose a PNG, JPEG or WebP image")
                if image.width * image.height > MAX_THUMBNAIL_PIXELS:
                    raise HTTPException(status_code=413, detail="Thumbnail image dimensions are too large")
                image = ImageOps.exif_transpose(image)
                image.thumbnail((1600, 900), Image.Resampling.LANCZOS)
                image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
                image.save(temporary, format="WEBP", quality=87, method=5)
        os.replace(temporary, destination)
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise HTTPException(status_code=400, detail="The thumbnail is not a valid image") from exc
    finally:
        temporary.unlink(missing_ok=True)

    _touch_project(project)
    return get_project(project_id)


def remove_project_thumbnail(project_id: str) -> dict[str, object]:
    project, project_dir = _thumbnail_project_directory(project_id)
    destination = project_dir / THUMBNAIL_NAME
    destination.unlink(missing_ok=True)
    _touch_project(project)
    return get_project(project_id)


def list_projects() -> list[dict[str, object]]:
    with catalog_connection() as conn:
        rows = conn.execute(
            "SELECT id, title, genre, mode, project_path, created_at, updated_at "
            "FROM projects ORDER BY updated_at DESC"
        ).fetchall()
    return [{**_row_to_dict(row), **_thumbnail_data(row["project_path"])} for row in rows]


def create_project(payload: ProjectCreate) -> dict[str, object]:
    project_id = _project_id()
    created = now_iso()
    mode = payload.mode or ("single_narrator" if payload.genre == "explainer" else "multi_voice")
    settings = dict(DEFAULT_SETTINGS)
    if payload.genre != "comic":
        settings["images_per_group"] = 1

    projects_root = get_projects_root()
    final_dir = projects_root / project_id
    staging_dir = projects_root / f".{project_id}.creating"
    if final_dir.exists() or staging_dir.exists():
        raise RuntimeError("A project folder with this identifier already exists")

    try:
        staging_dir.mkdir(parents=True, exist_ok=False)
        for folder in ("characters", "audio", "images", "video", "video/exports"):
            (staging_dir / folder).mkdir(parents=True, exist_ok=True)
        project_db = staging_dir / "project.sqlite"
        initialize_project_database(project_db)
        _write_settings(project_db, settings)

        manifest = {
            "format": "pixelscroll-project",
            "format_version": 1,
            "app_version": APP_VERSION,
            "project_id": project_id,
            "title": payload.title,
            "genre": payload.genre,
            "mode": mode,
            "created_at": created,
            "updated_at": created,
        }
        (staging_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        staging_dir.rename(final_dir)

        try:
            with catalog_connection() as conn:
                conn.execute(
                    "INSERT INTO projects(id, title, genre, mode, project_path, created_at, updated_at) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?)",
                    (project_id, payload.title, payload.genre, mode, str(final_dir), created, created),
                )
        except Exception:
            shutil.rmtree(final_dir, ignore_errors=True)
            raise
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    return get_project(project_id)


def get_project(project_id: str) -> dict[str, object]:
    with catalog_connection() as conn:
        row = conn.execute(
            "SELECT id, title, genre, mode, project_path, created_at, updated_at FROM projects WHERE id = ?",
            (project_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found")

    result = _row_to_dict(row)
    result.update(_thumbnail_data(row["project_path"]))
    project_path = Path(str(result["project_path"]))
    if not project_path.is_dir():
        raise HTTPException(status_code=409, detail="Project folder is missing. Use project recovery or restore.")
    project_db = project_path / "project.sqlite"
    result["settings"] = {"narrator_speed": 1.0, **_read_project_settings(project_db)}
    conn = sqlite3.connect(project_db)
    try:
        result["character_count"] = conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
        result["beat_count"] = conn.execute("SELECT COUNT(*) FROM beats").fetchone()[0]
    finally:
        conn.close()
    return result


def update_project_settings(project_id: str, payload: ProjectSettingsUpdate) -> dict[str, object]:
    project = get_project(project_id)
    project_db = Path(str(project["project_path"])) / "project.sqlite"
    updates = payload.model_dump(exclude_unset=True)
    if "narrator_speed" in updates and updates["narrator_speed"] is None:
        updates["narrator_speed"] = 1.0
    if not updates:
        return project
    _write_settings(project_db, updates)
    if "images_per_group" in updates:
        from .schemas import GroupingUpdate
        from .story_services import apply_grouping
        apply_grouping(project_id, GroupingUpdate(
            per_image=int(updates["images_per_group"]),
            orient=str(updates.get("page_orient", project["settings"].get("page_orient", "portrait"))),
        ))
    updated = now_iso()
    with catalog_connection() as conn:
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (updated, project_id))
    manifest_path = Path(str(project["project_path"])) / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["updated_at"] = updated
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        # The database remains authoritative; a damaged manifest is surfaced by diagnostics/import.
        pass
    return get_project(project_id)


def delete_project(project_id: str) -> dict[str, str]:
    project = get_project(project_id)
    project_db = Path(str(project["project_path"])) / "project.sqlite"
    if project_db.is_file():
        with managed_connect(project_db) as conn:
            active_job = conn.execute("SELECT id FROM job_runs WHERE state IN ('pending','running') LIMIT 1").fetchone()
        if active_job:
            raise HTTPException(status_code=409, detail="This project cannot be deleted while a production job is running. Pause or wait for the job to finish.")
    project_path = Path(str(project["project_path"])).resolve()
    root = get_projects_root().resolve()
    if project_path.parent != root or project_path == root:
        raise HTTPException(status_code=400, detail="Refusing to delete a project outside the project library")

    # Move first so a failed catalogue transaction can restore the original folder.
    tombstone = root / f".delete-{project_id}-{uuid.uuid4().hex[:8]}"
    project_path.rename(tombstone)
    try:
        with catalog_connection() as conn:
            cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            if cursor.rowcount != 1:
                raise HTTPException(status_code=404, detail="Project not found")
    except Exception:
        if tombstone.exists() and not project_path.exists():
            tombstone.rename(project_path)
        raise

    shutil.rmtree(tombstone, ignore_errors=True)
    return {"id": project_id, "status": "deleted"}
