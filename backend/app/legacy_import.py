from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import stat
import tempfile
import uuid
import wave
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import APP_VERSION, get_projects_root
from .db import catalog_connection, initialize_project_database, managed_connect
from .pipelines.audio import audio_signature
from .services import DEFAULT_SETTINGS, get_project, now_iso

MAX_ARCHIVE_BYTES = 50 * 1024 * 1024 * 1024
MAX_UNPACKED_BYTES = 100 * 1024 * 1024 * 1024
MAX_ARCHIVE_FILES = 100_000
CHUNK_SIZE = 1024 * 1024
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def _safe_archive_path(name: str) -> PurePosixPath:
    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)
    reserved = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
    if (
        not normalized
        or "\x00" in normalized
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in path.parts)
        or any(
            ":" in part
            or part.endswith((".", " "))
            or part.split(".")[0].upper() in reserved
            for part in path.parts
        )
    ):
        raise HTTPException(status_code=400, detail="Legacy archive contains an unsafe file path")
    return path


def _extract_legacy_archive(archive: zipfile.ZipFile, destination: Path) -> None:
    infos = archive.infolist()
    if len(infos) > MAX_ARCHIVE_FILES:
        raise HTTPException(status_code=413, detail="Legacy archive contains too many files")

    total = 0
    seen: set[str] = set()
    for info in infos:
        safe = _safe_archive_path(info.filename.rstrip("/"))
        key = safe.as_posix().casefold()
        if key in seen:
            raise HTTPException(status_code=400, detail="Legacy archive contains duplicate file entries")
        seen.add(key)
        if info.file_size < 0 or info.file_size > MAX_UNPACKED_BYTES:
            raise HTTPException(status_code=413, detail="Legacy archive contains an oversized file")
        total += info.file_size
        if total > MAX_UNPACKED_BYTES:
            raise HTTPException(status_code=413, detail="Legacy archive expands beyond the allowed size")
        mode = (info.external_attr >> 16) & 0xFFFF
        if stat.S_ISLNK(mode):
            raise HTTPException(status_code=400, detail="Symbolic links are not supported in legacy archives")
        if info.file_size and info.compress_size == 0:
            raise HTTPException(status_code=400, detail="Legacy archive contains an invalid compressed entry")

    for info in infos:
        if info.is_dir():
            continue
        relative = _safe_archive_path(info.filename)
        target = destination.joinpath(*relative.parts)
        resolved = target.resolve()
        if destination.resolve() not in resolved.parents:
            raise HTTPException(status_code=400, detail="Legacy archive contains an unsafe path")
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info, "r") as source, target.open("xb") as output:
            shutil.copyfileobj(source, output, length=CHUNK_SIZE)


def _basename(value: object) -> str:
    raw = str(value or "").replace("\\", "/")
    return PurePosixPath(raw).name


def _find_asset(folder: Path, value: object, fallback_name: str | None = None) -> Path | None:
    if not folder.is_dir():
        return None
    names: list[str] = []
    candidate = _basename(value)
    if candidate:
        names.append(candidate)
    if fallback_name and fallback_name not in names:
        names.append(fallback_name)
    for name in names:
        if name in {"", ".", ".."}:
            continue
        path = (folder / name).resolve()
        if folder.resolve() in path.parents and path.is_file():
            return path
    return None


def _normalize_image(source: Path, destination: Path) -> bool:
    try:
        with Image.open(source) as image:
            converted = ImageOps.exif_transpose(image).convert("RGB")
            destination.parent.mkdir(parents=True, exist_ok=True)
            converted.save(destination, format="PNG", optimize=True)
        return True
    except (UnidentifiedImageError, OSError, ValueError):
        return False


def _safe_int(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _safe_float(value: object, default: float) -> float:
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else default
    except (TypeError, ValueError, OverflowError):
        return default


def _legacy_shot_files(images_dir: Path, old_beat_id: str, shot_index: int) -> dict[int, Path]:
    if not images_dir.is_dir():
        return {}
    escaped = re.escape(old_beat_id)
    if shot_index == 0:
        pattern = re.compile(rf"^{escaped}(?:_v(?P<attempt>\d+))?\.(?:png|jpe?g|webp)$", re.IGNORECASE)
    else:
        pattern = re.compile(
            rf"^{escaped}(?:_v(?P<attempt>\d+))?_extra{shot_index}\.(?:png|jpe?g|webp)$",
            re.IGNORECASE,
        )
    found: dict[int, Path] = {}
    for path in images_dir.iterdir():
        if not path.is_file():
            continue
        match = pattern.match(path.name)
        if match:
            attempt = _safe_int(match.group("attempt"), 0)
            found[attempt] = path
    return found


def _import_image_versions(
    conn: sqlite3.Connection,
    project_dir: Path,
    images_dir: Path,
    old_beat: dict[str, Any],
    new_beat_id: str,
    now: str,
) -> tuple[bool, int]:
    old_id = str(old_beat.get("id") or "")
    extra_scenes = old_beat.get("extra_scene_descriptions")
    if not isinstance(extra_scenes, list):
        extra_scenes = []
    shot_count = 1 + len([item for item in extra_scenes if str(item).strip()])

    active_attempt = max(0, _safe_int(old_beat.get("image_attempt"), 0))
    any_imported = False
    primary_active_version = 0

    for shot_index in range(shot_count):
        attempts = _legacy_shot_files(images_dir, old_id, shot_index)
        referenced = old_beat.get("image_path") if shot_index == 0 else (
            old_beat.get("extra_image_paths", [])[shot_index - 1]
            if isinstance(old_beat.get("extra_image_paths"), list)
            and len(old_beat.get("extra_image_paths", [])) >= shot_index
            else None
        )
        referenced_path = _find_asset(images_dir, referenced)
        if referenced_path and referenced_path not in attempts.values():
            attempts[active_attempt] = referenced_path
        if not attempts:
            continue

        active_attempt_for_shot = active_attempt if active_attempt in attempts else max(attempts)
        imported_for_shot: list[tuple[int, str]] = []
        for attempt, source in sorted(attempts.items()):
            if source.suffix.lower() not in _IMAGE_EXTENSIONS:
                continue
            suffix = "" if shot_index == 0 else f"_extra{shot_index}"
            filename = f"{new_beat_id}{'_v' + str(attempt) if attempt > 0 else ''}{suffix}.png"
            destination = project_dir / "images" / filename
            if not _normalize_image(source, destination):
                continue
            version_number = attempt + 1
            imported_for_shot.append((version_number, f"images/{filename}"))

        if not imported_for_shot:
            continue

        active_version = active_attempt_for_shot + 1
        if active_version not in {version for version, _ in imported_for_shot}:
            active_version = max(version for version, _ in imported_for_shot)
        for version_number, relative_path in imported_for_shot:
            conn.execute(
                "INSERT INTO image_versions(id,beat_id,shot_index,version_number,relative_path,is_active,created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    f"img-{uuid.uuid4().hex[:10]}",
                    new_beat_id,
                    shot_index,
                    version_number,
                    relative_path,
                    int(version_number == active_version),
                    now,
                ),
            )
        any_imported = True
        if shot_index == 0:
            primary_active_version = active_version

    return any_imported, primary_active_version


def _audio_is_compatible(path: Path) -> bool:
    try:
        with wave.open(str(path), "rb") as audio:
            return (
                audio.getnchannels() == 1
                and audio.getsampwidth() == 2
                and audio.getframerate() == 24_000
                and audio.getnframes() > 0
            )
    except (wave.Error, OSError):
        return False


def _voice_for_import(
    mode: str,
    narrator_voice: str,
    primary_character_id: str | None,
    characters: dict[str, dict[str, Any]],
) -> tuple[str, float]:
    if mode == "multi_voice" and primary_character_id:
        character = characters.get(primary_character_id)
        if character and character.get("voice_id"):
            return str(character["voice_id"]), _safe_float(character.get("voice_speed"), 1.0)
    return narrator_voice, 1.0


def import_legacy_project(upload: UploadFile) -> dict[str, Any]:
    """Import a ZIP of the previous Pixelscroll data/projects/<id> folder."""
    temp_root = Path(tempfile.mkdtemp(prefix="pixelscroll-legacy-import-"))
    archive_path = temp_root / "legacy.zip"
    extracted = temp_root / "extracted"
    extracted.mkdir()
    staging_dir: Path | None = None
    final_dir: Path | None = None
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
                    raise HTTPException(status_code=413, detail="Legacy archive exceeds the 50 GiB limit")
                target.write(chunk)

        try:
            archive = zipfile.ZipFile(archive_path, "r")
        except zipfile.BadZipFile as exc:
            raise HTTPException(status_code=400, detail="Choose a valid ZIP of a previous Pixelscroll project folder") from exc

        with archive:
            _extract_legacy_archive(archive, extracted)

        metadata_files = list(extracted.rglob("project.json"))
        if len(metadata_files) != 1:
            raise HTTPException(
                status_code=400,
                detail="Legacy archive must contain exactly one project.json file",
            )
        metadata_path = metadata_files[0]
        legacy_root = metadata_path.parent
        try:
            legacy = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Legacy project.json is invalid or unreadable") from exc
        if not isinstance(legacy, dict):
            raise HTTPException(status_code=400, detail="Legacy project metadata must be a JSON object")

        title = str(legacy.get("title") or legacy_root.name).strip()[:160]
        genre = str(legacy.get("genre") or "storyteller")
        if genre not in {"storyteller", "explainer", "comic"}:
            raise HTTPException(status_code=400, detail=f"Unsupported legacy project type: {genre}")
        mode = str(legacy.get("mode") or ("single_narrator" if genre == "explainer" else "multi_voice"))
        if mode not in {"single_narrator", "multi_voice"}:
            mode = "single_narrator" if genre == "explainer" else "multi_voice"

        old_characters = legacy.get("characters") if isinstance(legacy.get("characters"), list) else []
        old_beats = legacy.get("beats") if isinstance(legacy.get("beats"), list) else []
        if not title:
            raise HTTPException(status_code=400, detail="Legacy project title is empty")

        project_id = f"proj-{uuid.uuid4().hex[:8]}"
        now = now_iso()
        staging_dir = projects_root / f".{project_id}.importing"
        final_dir = projects_root / project_id
        if staging_dir.exists() or final_dir.exists():
            raise RuntimeError("A project folder with this identifier already exists")

        staging_dir.mkdir(parents=True, exist_ok=False)
        for folder in ("characters", "audio", "images", "video", "video/exports"):
            (staging_dir / folder).mkdir(parents=True, exist_ok=True)
        project_db = staging_dir / "project.sqlite"
        initialize_project_database(project_db)

        settings = dict(DEFAULT_SETTINGS)
        settings.update({
            "narrator_voice_id": str(legacy.get("narrator_voice_id") or "af_heart"),
            "burn_subtitles": bool(legacy.get("burn_subtitles", True)),
            "video_zoom": max(0.0, min(0.15, _safe_float(legacy.get("video_zoom"), 0.05))),
            "framing": "fill" if legacy.get("framing") == "fill" else "fit",
            "subtitle_size": max(20, min(80, _safe_int(legacy.get("subtitle_size"), 42))),
            "images_per_group": max(1, min(4, _safe_int(legacy.get("images_per_group"), 1))),
            "page_orient": "landscape" if legacy.get("page_orient") == "landscape" else "portrait",
        })
        if genre != "comic" and "images_per_group" not in legacy:
            settings["images_per_group"] = 1

        narrator_voice = str(settings["narrator_voice_id"])
        characters_dir = legacy_root / "characters"
        audio_dir = legacy_root / "audio"
        images_dir = legacy_root / "images"
        video_dir = legacy_root / "video"

        character_map: dict[str, str] = {}
        imported_characters: dict[str, dict[str, Any]] = {}
        with managed_connect(project_db) as conn:
            for index, old_character in enumerate(old_characters):
                if not isinstance(old_character, dict):
                    continue
                name = str(old_character.get("name") or "").strip()
                if not name:
                    continue
                old_id = str(old_character.get("id") or f"legacy-char-{index}")
                if old_id in character_map:
                    old_id = f"{old_id}-{index}"
                new_id = f"char-{uuid.uuid4().hex[:8]}"
                description = str(old_character.get("description") or "")
                key_traits = str(old_character.get("key_traits") or "")
                voice_id = old_character.get("voice_id")
                voice_id = str(voice_id) if voice_id else None
                voice_speed = max(0.5, min(2.0, _safe_float(old_character.get("voice_speed"), 1.0)))
                reference_image = None
                source_sheet = _find_asset(characters_dir, old_character.get("reference_image"))
                if source_sheet:
                    destination = staging_dir / "characters" / f"{new_id}.png"
                    if _normalize_image(source_sheet, destination):
                        reference_image = f"characters/{destination.name}"

                conn.execute(
                    "INSERT INTO characters(id,name,description,key_traits,voice_id,voice_speed,reference_image,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (new_id, name, description, key_traits, voice_id, voice_speed, reference_image, now, now),
                )
                character_map[old_id] = new_id
                imported_characters[new_id] = {
                    "voice_id": voice_id,
                    "voice_speed": voice_speed,
                }

            normalized_beats: list[dict[str, Any]] = []
            for index, old_beat in enumerate(old_beats):
                if not isinstance(old_beat, dict):
                    continue
                normalized = dict(old_beat)
                normalized["_legacy_index"] = index
                normalized["kind"] = normalized.get("kind") if normalized.get("kind") in {"beat", "intro", "outro"} else "beat"
                normalized_beats.append(normalized)

            normalized_beats.sort(key=lambda beat: (
                0 if beat["kind"] == "intro" else 2 if beat["kind"] == "outro" else 1,
                _safe_int(beat.get("order"), beat["_legacy_index"]),
                beat["_legacy_index"],
            ))

            old_to_new_beat: dict[str, str] = {}
            beat_records: list[tuple[dict[str, Any], str, str]] = []
            previous_unit: str | None = None
            has_explicit_holds = any("hold_image" in beat for beat in normalized_beats)

            for order, old_beat in enumerate(normalized_beats):
                old_id = str(old_beat.get("id") or f"legacy-beat-{order}")
                new_id = f"beat-{uuid.uuid4().hex[:8]}"
                old_to_new_beat[old_id] = new_id

                kind = old_beat["kind"]
                if kind in {"intro", "outro"}:
                    unit_id = f"unit-{uuid.uuid4().hex[:10]}"
                    previous_unit = None
                elif bool(old_beat.get("hold_image")) and previous_unit:
                    unit_id = previous_unit
                else:
                    unit_id = f"unit-{uuid.uuid4().hex[:10]}"
                    previous_unit = unit_id

                old_character_ids = old_beat.get("character_ids")
                if not isinstance(old_character_ids, list):
                    old_character_ids = []
                mapped_character_ids = list(dict.fromkeys(
                    character_map[str(old_id)] for old_id in old_character_ids if str(old_id) in character_map
                ))
                old_primary = old_beat.get("primary_character_id")
                primary_id = character_map.get(str(old_primary)) if old_primary else None
                if primary_id not in mapped_character_ids:
                    primary_id = mapped_character_ids[0] if mapped_character_ids else None

                text = str(old_beat.get("text") or "")
                scene = str(old_beat.get("scene_description") or "")
                extras = old_beat.get("extra_scene_descriptions")
                if not isinstance(extras, list):
                    extras = []
                extras = [str(item) for item in extras if str(item).strip()]
                hold_sec = max(0.1, min(3600.0, _safe_float(old_beat.get("hold_sec"), 4.0)))
                sort_order = _safe_int(old_beat.get("order"), order)

                conn.execute(
                    "INSERT INTO beats(id,text,scene_description,kind,image_unit_id,primary_character_id,character_ids,"
                    "extra_scene_descriptions,hold_sec,duration_sec,audio_path,audio_sig,audio_error,audio_status,"
                    "image_status,image_error,image_attempt,sort_order,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        new_id, text, scene, kind, unit_id, primary_id, json.dumps(mapped_character_ids),
                        json.dumps(extras), hold_sec, None, None, None, None, "pending", "pending", None, 0,
                        order, now, now,
                    ),
                )
                beat_records.append((old_beat, new_id, unit_id))

            # Sort order is normalized to the imported sequence, including intro/outro placement.
            conn.execute("UPDATE beats SET sort_order = sort_order + 100000")
            for order, (_, new_id, _) in enumerate(beat_records):
                conn.execute("UPDATE beats SET sort_order=? WHERE id=?", (order, new_id))

            # Preserve the old explicit grouping. If no hold flags existed, derive it from the old setting.
            if not has_explicit_holds and settings["images_per_group"] > 1:
                from .story_services import _apply_grouping_conn
                _apply_grouping_conn(conn, int(settings["images_per_group"]))

            for old_beat, new_id, unit_id in beat_records:
                kind = old_beat.get("kind", "beat")
                if kind == "beat":
                    source_audio = _find_asset(audio_dir, old_beat.get("audio_path"), f"{old_beat.get('id')}.wav")
                    if source_audio and _audio_is_compatible(source_audio):
                        character_ids = json.loads(conn.execute("SELECT character_ids FROM beats WHERE id=?", (new_id,)).fetchone()[0])
                        primary_id = conn.execute("SELECT primary_character_id FROM beats WHERE id=?", (new_id,)).fetchone()[0]
                        voice_id, speed = _voice_for_import(mode, narrator_voice, primary_id, imported_characters)
                        text = str(old_beat.get("text") or "").strip()
                        expected_sig = audio_signature(text, voice_id, speed)
                        old_sig = str(old_beat.get("audio_sig") or "")
                        if text and old_sig == expected_sig:
                            destination = staging_dir / "audio" / f"{new_id}.wav"
                            shutil.copy2(source_audio, destination)
                            with wave.open(str(destination), "rb") as audio:
                                duration = audio.getnframes() / audio.getframerate()
                            conn.execute(
                                "UPDATE beats SET audio_path=?,audio_sig=?,duration_sec=?,audio_status='done',audio_error=NULL WHERE id=?",
                                (f"audio/{destination.name}", expected_sig, duration, new_id),
                            )
                else:
                    conn.execute(
                        "UPDATE beats SET duration_sec=?,audio_status='done',audio_error=NULL WHERE id=?",
                        (max(0.1, min(3600.0, _safe_float(old_beat.get("hold_sec"), 4.0))), new_id),
                    )

                has_images, active_version = _import_image_versions(
                    conn, staging_dir, images_dir, old_beat, new_id, now
                )
                if has_images:
                    conn.execute(
                        "UPDATE beats SET image_status='done',image_error=NULL,image_attempt=? WHERE id=?",
                        (max(0, active_version - 1), new_id),
                    )
                elif old_beat.get("image_status") == "failed":
                    conn.execute(
                        "UPDATE beats SET image_status='failed',image_error=? WHERE id=?",
                        (str(old_beat.get("image_error") or "Legacy image generation failed")[:1000], new_id),
                    )

            # A shared image unit is complete only if its lead has a primary active image.
            units = conn.execute(
                "SELECT image_unit_id,MIN(sort_order) AS lead_order FROM beats GROUP BY image_unit_id"
            ).fetchall()
            for unit in units:
                lead = conn.execute(
                    "SELECT id FROM beats WHERE image_unit_id=? ORDER BY sort_order LIMIT 1",
                    (unit["image_unit_id"],),
                ).fetchone()
                active = conn.execute(
                    "SELECT id FROM image_versions WHERE beat_id=? AND shot_index=0 AND is_active=1",
                    (lead["id"],),
                ).fetchone()
                conn.execute(
                    "UPDATE beats SET image_status=?,image_error=NULL WHERE image_unit_id=?",
                    ("done" if active else "pending", unit["image_unit_id"]),
                )

            # Store settings and art direction.
            for key, value in settings.items():
                conn.execute(
                    "INSERT INTO project_settings(key,value) VALUES(?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, json.dumps(value)),
                )
            style_file = legacy_root / "chatgpt_style.txt"
            if style_file.is_file():
                style_text = style_file.read_text(encoding="utf-8").strip()
                if style_text:
                    conn.execute(
                        "INSERT INTO project_settings(key,value) VALUES('image_style',?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (json.dumps(style_text),),
                    )

        # Preserve the previous final export and captions when present.
        legacy_video = video_dir / "output.mp4"
        if legacy_video.is_file():
            shutil.copy2(legacy_video, staging_dir / "video" / "exports" / "output.mp4")
        legacy_captions = video_dir / "captions.ass"
        if legacy_captions.is_file():
            shutil.copy2(legacy_captions, staging_dir / "video" / "captions.ass")

        manifest = {
            "format": "pixelscroll-project",
            "format_version": 1,
            "app_version": APP_VERSION,
            "project_id": project_id,
            "title": title,
            "genre": genre,
            "mode": mode,
            "created_at": now,
            "updated_at": now,
            "imported_from": "legacy-pixelscroll",
            "legacy_project_id": str(legacy.get("id") or ""),
        }
        (staging_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        staging_dir.rename(final_dir)

        try:
            with catalog_connection() as catalog:
                catalog.execute(
                    "INSERT INTO projects(id,title,genre,mode,project_path,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                    (project_id, title, genre, mode, str(final_dir), now, now),
                )
        except Exception:
            shutil.rmtree(final_dir, ignore_errors=True)
            raise

        return get_project(project_id)
    except HTTPException:
        if staging_dir and staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    except Exception as exc:
        if staging_dir and staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        if final_dir and final_dir.exists():
            shutil.rmtree(final_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=f"Legacy project import failed: {str(exc)[:500]}") from exc
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
