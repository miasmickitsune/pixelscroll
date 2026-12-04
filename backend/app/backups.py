from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import stat
import tempfile
import uuid
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi import HTTPException, UploadFile

from .config import get_projects_root
from .db import catalog_connection, connect, initialize_project_database
from .services import now_iso

ARCHIVE_FORMAT = "pixelscroll-archive"
ARCHIVE_VERSION = 1
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024 * 1024  # 50 GiB
MAX_UNPACKED_BYTES = 100 * 1024 * 1024 * 1024  # 100 GiB
MAX_ARCHIVE_FILES = 100_000
CHUNK_SIZE = 1024 * 1024


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _snapshot_database(source: Path, destination: Path) -> None:
    src = sqlite3.connect(source, timeout=30)
    dst = sqlite3.connect(destination)
    try:
        src.backup(dst)
        result = dst.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise RuntimeError("The project database could not be backed up safely")
        dst.commit()
    finally:
        dst.close()
        src.close()


def _should_skip(relative: Path, include_exports: bool) -> bool:
    parts = relative.parts
    if any(part in {"_clips", "__pycache__", ".cache"} for part in parts):
        return True
    if not include_exports and len(parts) >= 2 and parts[0] == "video" and parts[1] == "exports":
        return True
    return False


def create_project_backup(project_id: str, include_exports: bool = True) -> Path:
    with catalog_connection() as conn:
        row = conn.execute(
            "SELECT id, title, genre, mode, project_path, created_at, updated_at FROM projects WHERE id = ?",
            (project_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found")

    project_dir = Path(row["project_path"]).resolve()
    projects_root = get_projects_root().resolve()
    if project_dir.parent != projects_root or not project_dir.is_dir():
        raise HTTPException(status_code=409, detail="Project folder is missing or outside the project library")

    temp_root = Path(tempfile.mkdtemp(prefix="pixelscroll-backup-"))
    snapshot_dir = temp_root / "snapshot"
    snapshot_dir.mkdir()
    safe_title = re.sub(r"[^A-Za-z0-9._ -]+", "_", str(row["title"])).strip(" ._") or "Pixelscroll Project"
    archive_path = temp_root / f"{safe_title}.pixelscroll"
    try:
        for item in project_dir.rglob("*"):
            relative = item.relative_to(project_dir)
            if _should_skip(relative, include_exports):
                continue
            if item.is_symlink():
                raise HTTPException(status_code=400, detail=f"Project contains an unsupported symbolic link: {relative}")
            if item.is_dir():
                (snapshot_dir / relative).mkdir(parents=True, exist_ok=True)
            elif item.is_file() and relative.as_posix() not in {"project.sqlite", "project.sqlite-wal", "project.sqlite-shm"}:
                destination = snapshot_dir / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, destination)

        source_db = project_dir / "project.sqlite"
        if not source_db.is_file():
            raise HTTPException(status_code=409, detail="Project database is missing")
        _snapshot_database(source_db, snapshot_dir / "project.sqlite")

        files: dict[str, str] = {}
        for item in sorted(snapshot_dir.rglob("*")):
            if item.is_file():
                files[item.relative_to(snapshot_dir).as_posix()] = _sha256(item)

        archive_manifest = {
            "format": ARCHIVE_FORMAT,
            "format_version": ARCHIVE_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project_id": project_id,
            "include_exports": include_exports,
            "files": files,
        }
        (snapshot_dir / "archive_manifest.json").write_text(
            json.dumps(archive_manifest, indent=2), encoding="utf-8"
        )

        with zipfile.ZipFile(archive_path, "w", allowZip64=True) as archive:
            for item in sorted(snapshot_dir.rglob("*")):
                if not item.is_file():
                    continue
                relative = item.relative_to(snapshot_dir).as_posix()
                compression = zipfile.ZIP_STORED if item.suffix.lower() in {
                    ".png", ".jpg", ".jpeg", ".webp", ".mp4", ".wav", ".mp3"
                } else zipfile.ZIP_DEFLATED
                archive.write(item, relative, compress_type=compression)
        return archive_path
    except Exception:
        shutil.rmtree(temp_root, ignore_errors=True)
        raise


def cleanup_backup(path: Path) -> None:
    shutil.rmtree(path.parent, ignore_errors=True)


def _safe_member_name(name: str) -> PurePosixPath:
    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)
    windows_reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if (
        not normalized
        or "\x00" in normalized
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in path.parts)
        or any(":" in part or part.endswith((".", " ")) or part.split(".")[0].upper() in windows_reserved for part in path.parts)
    ):
        raise HTTPException(status_code=400, detail="Backup contains an unsafe or non-portable file path")
    allowed_roots = {"manifest.json", "project.sqlite", "archive_manifest.json", "chatgpt_style.txt", "thumbnail.webp", "characters", "audio", "images", "video"}
    if path.parts[0] not in allowed_roots or (path.parts[0] == "thumbnail.webp" and len(path.parts) != 1):
        raise HTTPException(status_code=400, detail="Backup contains an unsupported project path")
    if path.parts[0].startswith("."):
        raise HTTPException(status_code=400, detail="Backup contains a hidden or temporary path")
    return path


def _validate_archive(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    infos = archive.infolist()
    if len(infos) > MAX_ARCHIVE_FILES:
        raise HTTPException(status_code=413, detail="Backup contains too many files")
    total = 0
    seen: set[str] = set()
    for info in infos:
        path = _safe_member_name(info.filename.rstrip("/"))
        normalized = path.as_posix().casefold()
        if normalized in seen:
            raise HTTPException(status_code=400, detail="Backup contains duplicate file entries")
        seen.add(normalized)
        if info.file_size < 0 or info.file_size > MAX_UNPACKED_BYTES:
            raise HTTPException(status_code=413, detail="Backup contains an oversized file")
        total += info.file_size
        if total > MAX_UNPACKED_BYTES:
            raise HTTPException(status_code=413, detail="Backup expands beyond the allowed size")
        mode = (info.external_attr >> 16) & 0xFFFF
        if stat.S_ISLNK(mode):
            raise HTTPException(status_code=400, detail="Symbolic links are not supported in backups")
        if info.file_size and info.compress_size == 0:
            raise HTTPException(status_code=400, detail="Backup contains an invalid compressed entry")
    return infos


def _extract_validated(archive: zipfile.ZipFile, infos: list[zipfile.ZipInfo], destination: Path) -> None:
    for info in infos:
        if info.is_dir():
            continue
        relative = _safe_member_name(info.filename)
        target = destination.joinpath(*relative.parts)
        resolved = target.resolve()
        if destination.resolve() not in resolved.parents:
            raise HTTPException(status_code=400, detail="Backup contains an unsafe file path")
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info, "r") as source, target.open("xb") as output:
            shutil.copyfileobj(source, output, length=CHUNK_SIZE)


def restore_project_backup(upload: UploadFile) -> dict[str, Any]:
    temp_root = Path(tempfile.mkdtemp(prefix="pixelscroll-restore-"))
    archive_path = temp_root / "upload.pixelscroll"
    staging_dir: Path | None = None
    projects_root = get_projects_root().resolve()
    try:
        size = 0
        with archive_path.open("wb") as target:
            while True:
                chunk = upload.file.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_ARCHIVE_BYTES:
                    raise HTTPException(status_code=413, detail="Backup file exceeds the 50 GiB limit")
                target.write(chunk)

        try:
            archive = zipfile.ZipFile(archive_path, "r")
        except zipfile.BadZipFile as exc:
            raise HTTPException(status_code=400, detail="This is not a valid Pixelscroll backup archive") from exc

        with archive:
            infos = _validate_archive(archive)
            names = {info.filename.rstrip("/") for info in infos if not info.is_dir()}
            if "archive_manifest.json" not in names or "manifest.json" not in names or "project.sqlite" not in names:
                raise HTTPException(status_code=400, detail="Backup is missing required project files")

            staging_dir = projects_root / f".restore-{uuid.uuid4().hex}.tmp"
            staging_dir.mkdir(parents=True, exist_ok=False)
            _extract_validated(archive, infos, staging_dir)

        archive_manifest_path = staging_dir / "archive_manifest.json"
        try:
            archive_manifest = json.loads(archive_manifest_path.read_text(encoding="utf-8"))
            manifest = json.loads((staging_dir / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Backup metadata is invalid") from exc

        if archive_manifest.get("format") != ARCHIVE_FORMAT or archive_manifest.get("format_version") != ARCHIVE_VERSION:
            raise HTTPException(status_code=400, detail="Unsupported Pixelscroll backup version")
        if archive_manifest.get("project_id") != manifest.get("project_id"):
            raise HTTPException(status_code=400, detail="Backup project identifiers do not match")
        expected_files = archive_manifest.get("files")
        if not isinstance(expected_files, dict):
            raise HTTPException(status_code=400, detail="Backup checksum manifest is missing")
        actual_files = {
            item.relative_to(staging_dir).as_posix()
            for item in staging_dir.rglob("*")
            if item.is_file() and item.name != "archive_manifest.json"
        }
        if actual_files != set(expected_files):
            raise HTTPException(status_code=400, detail="Backup file list does not match its checksum manifest")
        for relative, expected_hash in expected_files.items():
            safe_relative = _safe_member_name(str(relative))
            file_path = staging_dir.joinpath(*safe_relative.parts)
            if not file_path.is_file() or _sha256(file_path) != expected_hash:
                raise HTTPException(status_code=400, detail=f"Backup verification failed for {relative}")

        required = {"project_id", "title", "genre", "mode"}
        if not required.issubset(manifest):
            raise HTTPException(status_code=400, detail="Project manifest is incomplete")
        if manifest["genre"] not in {"storyteller", "explainer", "comic"}:
            raise HTTPException(status_code=400, detail="Backup contains an unknown project type")
        if manifest["mode"] not in {"single_narrator", "multi_voice"}:
            raise HTTPException(status_code=400, detail="Backup contains an unknown narration mode")

        db_path = staging_dir / "project.sqlite"
        try:
            db = connect(db_path)
            integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            db.close()
        except sqlite3.DatabaseError as exc:
            raise HTTPException(status_code=400, detail="Project database is invalid") from exc
        if integrity != "ok" or not {"project_settings", "characters", "beats", "image_versions", "job_runs"}.issubset(tables):
            raise HTTPException(status_code=400, detail="Project database failed validation")

        original_id = str(manifest["project_id"])
        if not re.fullmatch(r"proj-[0-9a-f]{8}", original_id):
            raise HTTPException(status_code=400, detail="Project ID in backup is invalid")
        title = str(manifest["title"]).strip()
        if not title or len(title) > 120:
            raise HTTPException(status_code=400, detail="Project title in backup is invalid")
        manifest["title"] = title
        project_id = original_id
        with catalog_connection() as conn:
            collision = conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone()
        if collision:
            project_id = f"proj-{uuid.uuid4().hex[:8]}"
            manifest["project_id"] = project_id
            (staging_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        archive_manifest_path.unlink(missing_ok=True)
        final_dir = projects_root / project_id
        if final_dir.exists():
            raise HTTPException(status_code=409, detail="A project folder with this ID already exists")
        manifest["updated_at"] = now_iso()
        (staging_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        initialize_project_database(staging_dir / "project.sqlite")
        staging_dir.rename(final_dir)

        created = str(manifest.get("created_at") or now_iso())
        try:
            datetime.fromisoformat(created.replace("Z", "+00:00"))
        except ValueError:
            created = now_iso()
        updated = now_iso()
        try:
            with catalog_connection() as conn:
                conn.execute(
                    "INSERT INTO projects(id, title, genre, mode, project_path, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
                    (project_id, str(manifest["title"]), str(manifest["genre"]), str(manifest["mode"]), str(final_dir), created, updated),
                )
        except Exception:
            shutil.rmtree(final_dir, ignore_errors=True)
            raise

        with sqlite3.connect(final_dir / "project.sqlite") as db:
            characters = db.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
            beats = db.execute("SELECT COUNT(*) FROM beats").fetchone()[0]
        return {
            "id": project_id,
            "title": str(manifest["title"]),
            "genre": str(manifest["genre"]),
            "mode": str(manifest["mode"]),
            "project_path": str(final_dir),
            "created_at": created,
            "updated_at": updated,
            "character_count": characters,
            "beat_count": beats,
            "restored_with_new_id": project_id != original_id,
        }
    except Exception:
        if staging_dir and staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
