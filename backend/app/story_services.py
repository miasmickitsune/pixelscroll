from __future__ import annotations

import json
import re
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .db import connect
from .schemas import BeatCreate, BeatUpdate, CharacterCreate, CharacterUpdate, GroupingUpdate
from .services import get_project, _write_settings

MAX_SHEET_BYTES = 25 * 1024 * 1024


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _project_db(project_id: str) -> tuple[dict[str, Any], Path]:
    project = get_project(project_id)
    path = Path(str(project["project_path"])) / "project.sqlite"
    if not path.is_file():
        raise HTTPException(status_code=409, detail="Project database is missing")
    return project, path


def _dict(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def _character_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [_dict(row) for row in conn.execute("SELECT * FROM characters ORDER BY name COLLATE NOCASE").fetchall()]


def list_characters(project_id: str) -> list[dict[str, Any]]:
    _, db_path = _project_db(project_id)
    conn = connect(db_path)
    try:
        return _character_rows(conn)
    finally:
        conn.close()


def create_character(project_id: str, payload: CharacterCreate) -> dict[str, Any]:
    project, db_path = _project_db(project_id)
    if project["genre"] == "explainer":
        # Explainer characters are optional mascots; the same model is used.
        pass
    conn = connect(db_path)
    now = _now()
    character_id = f"char-{uuid.uuid4().hex[:8]}"
    try:
        duplicate = conn.execute("SELECT id FROM characters WHERE lower(name)=lower(?)", (payload.name,)).fetchone()
        if duplicate:
            raise HTTPException(status_code=409, detail="A character with this name already exists")
        conn.execute(
            "INSERT INTO characters(id,name,description,key_traits,voice_id,voice_speed,reference_image,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (character_id, payload.name, payload.description, payload.key_traits, payload.voice_id,
             payload.voice_speed, None, now, now),
        )
        conn.commit()
        return _dict(conn.execute("SELECT * FROM characters WHERE id=?", (character_id,)).fetchone())
    finally:
        conn.close()


def update_character(project_id: str, character_id: str, payload: CharacterUpdate) -> dict[str, Any]:
    _, db_path = _project_db(project_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No character changes were supplied")
    conn = connect(db_path)
    try:
        current = conn.execute("SELECT * FROM characters WHERE id=?", (character_id,)).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail="Character not found")
        if "name" in updates and updates["name"] is not None:
            duplicate = conn.execute(
                "SELECT id FROM characters WHERE lower(name)=lower(?) AND id<>?",
                (updates["name"], character_id),
            ).fetchone()
            if duplicate:
                raise HTTPException(status_code=409, detail="A character with this name already exists")
        updates["updated_at"] = _now()
        columns = ", ".join(f"{key}=?" for key in updates)
        conn.execute(
            f"UPDATE characters SET {columns} WHERE id=?",
            (*updates.values(), character_id),
        )
        conn.commit()
        return _dict(conn.execute("SELECT * FROM characters WHERE id=?", (character_id,)).fetchone())
    finally:
        conn.close()


def delete_character(project_id: str, character_id: str) -> dict[str, str]:
    _, db_path = _project_db(project_id)
    conn = connect(db_path)
    try:
        current = conn.execute("SELECT reference_image FROM characters WHERE id=?", (character_id,)).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail="Character not found")
        rows = conn.execute("SELECT id, character_ids, primary_character_id FROM beats").fetchall()
        for row in rows:
            try:
                ids = json.loads(row["character_ids"] or "[]")
            except json.JSONDecodeError:
                ids = []
            ids = [item for item in ids if item != character_id]
            primary = None if row["primary_character_id"] == character_id else row["primary_character_id"]
            conn.execute(
                "UPDATE beats SET character_ids=?, primary_character_id=? WHERE id=?",
                (json.dumps(ids), primary, row["id"]),
            )
        conn.execute("DELETE FROM characters WHERE id=?", (character_id,))
        conn.commit()
    finally:
        conn.close()
    if current["reference_image"]:
        _, project_db = _project_db(project_id)
        project_dir = project_db.parent.resolve()
        sheet = (project_dir / current["reference_image"]).resolve()
        if project_dir in sheet.parents and sheet.is_file():
            sheet.unlink(missing_ok=True)
    return {"id": character_id, "status": "deleted"}


def save_character_sheet(project_id: str, character_id: str, upload: UploadFile) -> dict[str, Any]:
    project, db_path = _project_db(project_id)
    raw = upload.file.read(MAX_SHEET_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="The uploaded image is empty")
    if len(raw) > MAX_SHEET_BYTES:
        raise HTTPException(status_code=413, detail="Character sheets must be 25 MB or smaller")
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT * FROM characters WHERE id=?", (character_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Character not found")
        previous_path = row["reference_image"] or ""
        match = re.search(r"_sheet_v(\d+)\.png$", previous_path)
        version = (int(match.group(1)) if match else 0) + 1
        filename = f"{character_id}_sheet_v{version}.png"
        character_dir = Path(str(project["project_path"])) / "characters"
        character_dir.mkdir(parents=True, exist_ok=True)
        destination = character_dir / filename
        try:
            from io import BytesIO
            with Image.open(BytesIO(raw)) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.save(destination, format="PNG", optimize=True)
        except (UnidentifiedImageError, OSError, ValueError):
            raise HTTPException(status_code=400, detail="The uploaded file is not a supported image")
        relative = f"characters/{filename}"
        conn.execute("UPDATE characters SET reference_image=?, updated_at=? WHERE id=?", (relative, _now(), character_id))
        conn.commit()
        return _dict(conn.execute("SELECT * FROM characters WHERE id=?", (character_id,)).fetchone())
    finally:
        conn.close()


def character_sheet_path(project_id: str, character_id: str) -> Path:
    project, db_path = _project_db(project_id)
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT reference_image FROM characters WHERE id=?", (character_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Character not found")
        if not row["reference_image"]:
            raise HTTPException(status_code=404, detail="This character has no design sheet yet")
        project_dir = Path(str(project["project_path"])).resolve()
        path = (project_dir / row["reference_image"]).resolve()
        if project_dir not in path.parents or not path.is_file():
            raise HTTPException(status_code=404, detail="Character design sheet is missing")
        return path
    finally:
        conn.close()


def _decode_json_list(value: str | None) -> list[str]:
    try:
        result = json.loads(value or "[]")
        return result if isinstance(result, list) else []
    except json.JSONDecodeError:
        return []


def list_beats(project_id: str) -> list[dict[str, Any]]:
    _, db_path = _project_db(project_id)
    conn = connect(db_path)
    try:
        rows = conn.execute("SELECT * FROM beats ORDER BY sort_order, created_at").fetchall()
        result: list[dict[str, Any]] = []
        previous_unit: str | None = None
        for row in rows:
            item = _dict(row)
            item["character_ids"] = _decode_json_list(item.get("character_ids"))
            item["extra_scene_descriptions"] = _decode_json_list(item.get("extra_scene_descriptions"))
            item["hold_image"] = bool(item.get("image_unit_id") and item.get("image_unit_id") == previous_unit)
            result.append(item)
            previous_unit = item.get("image_unit_id")
        return result
    finally:
        conn.close()


def _valid_character_ids(conn: sqlite3.Connection, ids: list[str], primary: str | None) -> tuple[list[str], str | None]:
    known = {row[0] for row in conn.execute("SELECT id FROM characters").fetchall()}
    clean = list(dict.fromkeys(item for item in ids if item in known))
    if primary not in clean:
        primary = clean[0] if clean else None
    return clean, primary


def _apply_grouping_conn(conn: sqlite3.Connection, per_image: int) -> None:
    rows = conn.execute("SELECT id, kind FROM beats ORDER BY sort_order, created_at").fetchall()
    group_id: str | None = None
    group_count = 0
    for row in rows:
        if row["kind"] in ("intro", "outro"):
            group_id = f"unit-{uuid.uuid4().hex[:10]}"
            group_count = 0
            conn.execute("UPDATE beats SET image_unit_id=? WHERE id=?", (group_id, row["id"]))
            group_id = None
            continue
        if group_id is None or group_count >= per_image:
            group_id = f"unit-{uuid.uuid4().hex[:10]}"
            group_count = 0
        conn.execute("UPDATE beats SET image_unit_id=? WHERE id=?", (group_id, row["id"]))
        group_count += 1


def apply_grouping(project_id: str, payload: GroupingUpdate) -> dict[str, Any]:
    project, db_path = _project_db(project_id)
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        _apply_grouping_conn(conn, payload.per_image)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    _write_settings(db_path, {"images_per_group": payload.per_image, "page_orient": payload.orient})
    return {"project": get_project(project_id), "beats": list_beats(project_id)}


def create_beat(project_id: str, payload: BeatCreate) -> dict[str, Any]:
    _, db_path = _project_db(project_id)
    conn = connect(db_path)
    beat_id = f"beat-{uuid.uuid4().hex[:8]}"
    now = _now()
    try:
        ids, primary = _valid_character_ids(conn, payload.character_ids, payload.primary_character_id)
        if payload.kind == "intro":
            first_non_intro = conn.execute("SELECT MIN(sort_order) FROM beats WHERE kind<>'intro'").fetchone()[0]
            if first_non_intro is None:
                next_order = conn.execute("SELECT COALESCE(MAX(sort_order), -1)+1 FROM beats").fetchone()[0]
            else:
                next_order = int(first_non_intro)
                conn.execute("UPDATE beats SET sort_order=sort_order+1 WHERE sort_order>=?", (next_order,))
        elif payload.kind == "outro":
            next_order = conn.execute("SELECT COALESCE(MAX(sort_order), -1)+1 FROM beats").fetchone()[0]
        else:
            first_outro = conn.execute("SELECT MIN(sort_order) FROM beats WHERE kind='outro'").fetchone()[0]
            if first_outro is None:
                next_order = conn.execute("SELECT COALESCE(MAX(sort_order), -1)+1 FROM beats").fetchone()[0]
            else:
                next_order = int(first_outro)
                conn.execute("UPDATE beats SET sort_order=sort_order+1 WHERE sort_order>=?", (next_order,))
        unit_id = f"unit-{uuid.uuid4().hex[:10]}"
        conn.execute(
            "INSERT INTO beats(id,text,scene_description,kind,image_unit_id,primary_character_id,character_ids,extra_scene_descriptions,hold_sec,sort_order,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (beat_id, payload.text, payload.scene_description, payload.kind, unit_id, primary,
             json.dumps(ids), json.dumps(payload.extra_scene_descriptions), payload.hold_sec,
             next_order, now, now),
        )
        conn.commit()
        return next(item for item in list_beats(project_id) if item["id"] == beat_id)
    finally:
        conn.close()


def update_beat(project_id: str, beat_id: str, payload: BeatUpdate) -> dict[str, Any]:
    _, db_path = _project_db(project_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No beat changes were supplied")
    conn = connect(db_path)
    try:
        current = conn.execute("SELECT * FROM beats WHERE id=?", (beat_id,)).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail="Beat not found")
        if "character_ids" in updates:
            ids, primary = _valid_character_ids(conn, updates["character_ids"] or [], updates.get("primary_character_id", current["primary_character_id"]))
            updates["character_ids"] = json.dumps(ids)
            if "primary_character_id" not in updates:
                updates["primary_character_id"] = primary
        elif "primary_character_id" in updates:
            ids = _decode_json_list(current["character_ids"])
            _, primary = _valid_character_ids(conn, ids, updates["primary_character_id"])
            updates["primary_character_id"] = primary
        if "extra_scene_descriptions" in updates and updates["extra_scene_descriptions"] is not None:
            updates["extra_scene_descriptions"] = json.dumps(updates["extra_scene_descriptions"])
        share = updates.pop("share_previous_image", None)
        if "kind" in updates and updates["kind"] != current["kind"]:
            if updates["kind"] in ("intro", "outro") or current["kind"] in ("intro", "outro"):
                updates["image_unit_id"] = f"unit-{uuid.uuid4().hex[:10]}"
        if share is True:
            previous = conn.execute(
                "SELECT image_unit_id, kind FROM beats WHERE sort_order < ? ORDER BY sort_order DESC LIMIT 1",
                (current["sort_order"],),
            ).fetchone()
            if previous and previous["kind"] == "beat" and current["kind"] == "beat":
                updates["image_unit_id"] = previous["image_unit_id"]
        elif share is False:
            updates["image_unit_id"] = f"unit-{uuid.uuid4().hex[:10]}"
        if updates:
            updates["updated_at"] = _now()
            assignments = ", ".join(f"{key}=?" for key in updates)
            conn.execute(f"UPDATE beats SET {assignments} WHERE id=?", (*updates.values(), beat_id))
        conn.commit()
        return next(item for item in list_beats(project_id) if item["id"] == beat_id)
    finally:
        conn.close()


def delete_beat(project_id: str, beat_id: str) -> dict[str, str]:
    _, db_path = _project_db(project_id)
    conn = connect(db_path)
    try:
        cursor = conn.execute("DELETE FROM beats WHERE id=?", (beat_id,))
        if cursor.rowcount != 1:
            raise HTTPException(status_code=404, detail="Beat not found")
        rows = conn.execute("SELECT id FROM beats ORDER BY sort_order, created_at").fetchall()
        for index, row in enumerate(rows):
            conn.execute("UPDATE beats SET sort_order=? WHERE id=?", (index, row["id"]))
        conn.commit()
    finally:
        conn.close()
    return {"id": beat_id, "status": "deleted"}


def reorder_beats(project_id: str, beat_ids: list[str]) -> dict[str, Any]:
    _, db_path = _project_db(project_id)
    conn = connect(db_path)
    try:
        rows = conn.execute("SELECT id, kind, image_unit_id FROM beats ORDER BY sort_order, created_at").fetchall()
        existing = {row["id"] for row in rows}
        if len(beat_ids) != len(existing) or set(beat_ids) != existing:
            raise HTTPException(status_code=400, detail="Beat order must contain every current beat exactly once")
        by_id = {row["id"]: row for row in rows}
        ordered = [by_id[beat_id] for beat_id in beat_ids]
        seen_units: set[str] = set()
        last_unit: str | None = None
        for row in ordered:
            unit = row["image_unit_id"]
            if unit != last_unit and unit in seen_units:
                raise HTTPException(status_code=400, detail="Beats sharing an image must remain together when reordering")
            if unit:
                seen_units.add(unit)
            last_unit = unit
        kinds = [row["kind"] for row in ordered]
        first_non_intro = next((i for i, kind in enumerate(kinds) if kind != "intro"), len(kinds))
        last_non_outro = max((i for i, kind in enumerate(kinds) if kind != "outro"), default=-1)
        if any(kind != "intro" for kind in kinds[:first_non_intro]) or any(kind != "outro" for kind in kinds[last_non_outro + 1:]):
            raise HTTPException(status_code=400, detail="Intro cards must stay first and outro cards must stay last")
        if any(kind == "intro" for kind in kinds[first_non_intro:]) or any(kind == "outro" for kind in kinds[:last_non_outro + 1]):
            raise HTTPException(status_code=400, detail="Intro cards must stay first and outro cards must stay last")
        conn.execute("BEGIN IMMEDIATE")
        for index, beat_id in enumerate(beat_ids):
            conn.execute("UPDATE beats SET sort_order=?, updated_at=? WHERE id=?", (index, _now(), beat_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"beats": list_beats(project_id)}


def ingest_beat_json(project_id: str, raw_json: str) -> dict[str, Any]:
    _, db_path = _project_db(project_id)
    try:
        payload = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}")
    if not isinstance(payload, dict) or not isinstance(payload.get("beats"), list):
        raise HTTPException(status_code=400, detail="JSON must be an object containing a beats array")
    characters = payload.get("characters", [])
    if not isinstance(characters, list):
        raise HTTPException(status_code=400, detail="The characters field must be an array")
    conn = connect(db_path)
    now = _now()
    created_characters = 0
    appended_beats = 0
    try:
        conn.execute("BEGIN IMMEDIATE")
        name_to_id: dict[str, str] = {}
        for row in conn.execute("SELECT id,name,description,key_traits FROM characters").fetchall():
            name_to_id[row["name"].strip().casefold()] = row["id"]
        for character in characters:
            if not isinstance(character, dict):
                continue
            name = str(character.get("name", "")).strip()
            if not name:
                continue
            key = name.casefold()
            description = str(character.get("description", "")).strip()
            traits = str(character.get("key_traits", "")).strip()
            if key in name_to_id:
                existing = conn.execute("SELECT description,key_traits FROM characters WHERE id=?", (name_to_id[key],)).fetchone()
                new_description = existing["description"] or description
                new_traits = existing["key_traits"] or traits
                if new_description != existing["description"] or new_traits != existing["key_traits"]:
                    conn.execute("UPDATE characters SET description=?,key_traits=?,updated_at=? WHERE id=?", (new_description,new_traits,now,name_to_id[key]))
            else:
                cid = f"char-{uuid.uuid4().hex[:8]}"
                conn.execute(
                    "INSERT INTO characters(id,name,description,key_traits,voice_id,voice_speed,reference_image,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (cid,name,description,traits,None,1.0,None,now,now),
                )
                name_to_id[key] = cid
                created_characters += 1
        valid_beats = [item for item in payload["beats"] if isinstance(item, dict) and str(item.get("text", "")).strip()]
        first_outro = conn.execute("SELECT MIN(sort_order) FROM beats WHERE kind='outro'").fetchone()[0]
        if first_outro is None:
            next_order = conn.execute("SELECT COALESCE(MAX(sort_order), -1)+1 FROM beats").fetchone()[0]
        else:
            next_order = int(first_outro)
            conn.execute("UPDATE beats SET sort_order=sort_order+? WHERE sort_order>=?", (len(valid_beats), next_order))
        for item in valid_beats:
            text = str(item.get("text", "")).strip()
            names = item.get("character_names", [])
            if not isinstance(names, list):
                names = []
            ids = list(dict.fromkeys(name_to_id[str(name).strip().casefold()] for name in names if str(name).strip().casefold() in name_to_id))
            primary_name = item.get("primary_character_name")
            primary = name_to_id.get(str(primary_name).strip().casefold()) if primary_name else None
            if primary not in ids:
                primary = ids[0] if ids else None
            beat_id = f"beat-{uuid.uuid4().hex[:8]}"
            conn.execute(
                "INSERT INTO beats(id,text,scene_description,kind,image_unit_id,primary_character_id,character_ids,extra_scene_descriptions,hold_sec,sort_order,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (beat_id,text,str(item.get("scene_description", "")).strip(),"beat",None,primary,json.dumps(ids),
                 json.dumps(item.get("extra_scene_descriptions", []) if isinstance(item.get("extra_scene_descriptions", []), list) else []),
                 4.0,next_order,now,now),
            )
            next_order += 1
            appended_beats += 1
        settings = {row["key"]: json.loads(row["value"]) for row in conn.execute("SELECT key,value FROM project_settings").fetchall()}
        group_size = int(settings.get("images_per_group", 1))
        _apply_grouping_conn(conn, max(1, min(4, group_size)))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"created_characters": created_characters, "appended_beats": appended_beats,
            "characters": list_characters(project_id), "beats": list_beats(project_id)}


def get_prompt_text(genre: str) -> str:
    filename = {"storyteller": "storyteller.txt", "explainer": "explainer.txt", "comic": "comic.txt"}.get(genre)
    if not filename:
        raise HTTPException(status_code=400, detail="Unknown project type")
    root = (Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
            if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2])
    path = root / "prompts" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="The prompt template is missing from this installation")
    return path.read_text(encoding="utf-8")
