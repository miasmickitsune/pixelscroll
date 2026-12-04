from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .db import connect
from .services import get_project, _write_settings

MAX_IMAGE_BYTES = 30 * 1024 * 1024
DEFAULT_STYLE = "Stylized digital painting illustration: painterly brushwork, rich but coherent colors, clean readable shapes, cinematic lighting. Not photorealistic, not anime. No text, captions, speech bubbles or watermarks."
EXPLAINER_STYLE = "Flat vector illustration: simple geometric shapes, limited bright palette, no outlines or soft shading, clean uncluttered composition, friendly explainer-video look."
COMIC_STYLE = "Clean webcomic (manhwa-style) line art with flat cel shading, crisp edges, expressive faces, dynamic camera angles, vivid but harmonious colors."
STYLE_PRESETS = [
    {"id": "painterly", "name": "Painterly illustration", "style": DEFAULT_STYLE},
    {"id": "flat-vector", "name": "Flat vector", "style": EXPLAINER_STYLE + " No text or watermarks."},
    {"id": "webcomic", "name": "Webcomic / manhwa", "style": COMIC_STYLE},
    {"id": "anime-western", "name": "Western animation", "style": "Anime-inspired western animation look: clean confident line art, expressive faces, flat cel shading with soft gradients, vivid but harmonious colors, cinematic lighting. No text, captions or watermarks."},
    {"id": "comic-book", "name": "Western comic book", "style": "Western comic book illustration: bold ink outlines, dynamic angles, flat colors with dramatic shadows, strong silhouettes. No text, speech bubbles or watermarks."},
    {"id": "watercolor", "name": "Watercolor", "style": "Soft watercolor illustration: loose washes, visible paper texture, gentle edges, muted warm palette, light and airy. No text or watermarks."},
    {"id": "graphic-novel", "name": "Dark graphic novel", "style": "Dark moody graphic novel art: heavy shadows, limited desaturated palette with one accent color, textured ink and gouache, dramatic chiaroscuro lighting. No text or watermarks."},
    {"id": "cinematic", "name": "Cinematic digital art", "style": "Cinematic realistic digital art: natural proportions, film-still composition, shallow depth of field, realistic materials and lighting, subtle film grain. No text or watermarks."},
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _project(project_id: str) -> tuple[dict[str, Any], Path]:
    project = get_project(project_id)
    project_dir = Path(str(project["project_path"])).resolve()
    db_path = project_dir / "project.sqlite"
    if not db_path.is_file():
        raise HTTPException(status_code=409, detail="Project database is missing")
    return project, db_path


def _json_list(value: str | None) -> list[str]:
    try:
        data = json.loads(value or "[]")
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _default_style(genre: str) -> str:
    if genre == "explainer":
        return EXPLAINER_STYLE
    if genre == "comic":
        return COMIC_STYLE
    return DEFAULT_STYLE


def _character_blurb(character: dict[str, Any]) -> str:
    text = f"{character['name']}: {character.get('description') or 'Appearance not specified.'}"
    traits = (character.get("key_traits") or "").strip()
    if traits:
        text += f". MUST be clearly visible: {traits}"
    return text


def _opening_message(genre: str, style: str, characters: list[dict[str, Any]]) -> str:
    names = "\n".join(f"- {c['name']}: {_character_blurb(c)} (I'll attach this character's design sheet.)" for c in characters)
    if genre == "comic":
        return (
            "I'm making a narrated webcomic video from an original story. Each prompt asks for ONE comic page: "
            "a few panels with clean white gutters, usually portrait. The video scrolls down tall pages while a voice-over plays.\n\n"
            f"Art style: {style}\n\nCharacters:\n{names or '- No recurring characters.'}\n\n"
            "Keep each character's face, hair, build, outfit and colors consistent with the attached design sheets. "
            "Show action clearly across panels. Add short speech bubbles and stylized sound-effect lettering where appropriate. "
            "Reply 'ready' and wait for the first page."
        )
    if genre == "explainer":
        return (
            "I'm making an illustrated narrated explainer video, one clear illustration per narration line. "
            "Use simple, uncluttered visuals and vary diagrams, comparisons, charts and visual metaphors.\n\n"
            f"Art style: {style}\n\n"
            f"Recurring character or mascot:\n{names or '- No mascot; use visual explanations only.'}\n\n"
            "Include ONLY the text a scene explicitly requests, spelled exactly as provided. Otherwise no text, captions or watermarks. "
            "Format: wide landscape (3:2), centered composition with generous empty margins. "
            "Reply 'ready' and wait for the first illustration."
        )
    return (
        "I'm making an illustrated, narrated video story, one image per scene.\n\n"
        f"Art style: {style}\n\nCharacters:\n{names or '- No recurring characters.'}\n\n"
        "Keep every character's face, hair, build, outfit and colors consistent with the attached design sheets. "
        "Do not add unmentioned characters, props or text. Format: wide landscape (3:2). "
        "Keep faces and important objects near the middle of the frame, away from the top and bottom edges, "
        "because the video crops to widescreen and slowly zooms. Reply 'ready' and wait for the first scene."
    )


def _character_sheet_prompt(character: dict[str, Any], style: str) -> str:
    return (
        "Create a character design sheet for a story illustration project.\n\n"
        f"Character: {_character_blurb(character)}\n\n"
        "Show the SAME character three times on one plain light background: full body front view, "
        "full body three-quarter view, and a larger face close-up. Neutral calm pose, no props, no text or labels.\n\n"
        f"Art style: {style}\n\n"
        "This sheet will be used as the identity reference for every later image, so make the face, hair, outfit and colors clear and consistent."
    )


def _scene_prompt(genre: str, unit: dict[str, Any], characters: list[dict[str, Any]], style: str, orient: str) -> str:
    char_text = "\n".join(f"- {_character_blurb(c)}" for c in characters) or "- No people in this scene."
    if unit["kind"] in ("intro", "outro"):
        label = "Opening" if unit["kind"] == "intro" else "Closing"
        return (
            f"{label} illustration for the video (no narration over it).\n\n"
            f"Scene: {unit['scene_description'] or unit['text']}\n\n"
            "No text or lettering in the image (a title is added separately).\n\n"
            f"Art style: {style}\nFormat: wide landscape (3:2)."
        )
    if len(unit["beat_rows"]) > 1:
        panel_lines = []
        for i, beat in enumerate(unit["beat_rows"], 1):
            names = [c["name"] for c in characters if c["id"] in _json_list(beat.get("character_ids"))]
            panel_lines.append(
                f"{i}. {beat.get('scene_description') or beat.get('text')} "
                f"(characters: {', '.join(names) if names else 'none'}). Story moment: \"{beat.get('text','')}\""
            )
        if orient == "portrait":
            shape = "Portrait page (2:3), like a vertical webtoon page. Stack the panels in reading order from top to bottom (two short panels may share a row). Panels may differ in height to suit the action."
        else:
            shape = "Wide landscape page (3:2). Arrange the panels in a clean row or grid, in reading order left to right, then top to bottom."
        lettering = "Lettering: add short speech bubbles with brief, natural dialogue that fits each moment, and stylized sound-effect lettering where the action calls for it. Exact wording is not critical." if genre == "comic" else "Do not add lettering unless a scene description explicitly requests it."
        return (
            f"Create ONE original illustrated page as a single image with {len(unit['beat_rows'])} panels. {shape} "
            "Panels have straight edges and are separated by clean gutters, with no overlapping and no panel numbers.\n\n"
            "Same art style and same characters in every panel. Match the attached design sheets exactly.\n\n"
            f"Characters in this page:\n{char_text}\n\nPanels, in order:\n" + "\n".join(panel_lines) +
            f"\n\n{lettering}\n\nArt style: {style}\nKeep faces and key action well inside each panel, away from the page edges."
        )
    beat = unit["beat_rows"][0]
    visual = beat.get("scene_description") or beat.get("text") or "A visual scene illustrating the narration."
    if genre == "explainer":
        return (
            "Next explainer illustration. Same art style as before.\n\n"
            f"Visual: {visual}\n\nInclude (match the attached design sheet exactly):\n{char_text}\n\n"
            f"What the narration says over this image: \"{beat.get('text','')}\"\n\n"
            f"Art style: {style}\nInclude ONLY the text the scene asks for, spelled exactly as written. Otherwise no text, captions or watermarks. "
            "Format: wide landscape (3:2). Centered, uncluttered composition with generous empty margins."
        )
    return (
        "Next scene illustration. Same art style and same characters as before.\n\n"
        f"Scene: {visual}\n\nCharacters in this scene (match their attached design sheets exactly):\n{char_text}\n\n"
        f"Story moment this illustrates: \"{beat.get('text','')}\"\n\nArt style: {style}\n"
        "Format: wide landscape (3:2). Keep faces and important objects in the middle of the frame, away from the top and bottom edges."
    )


def get_image_plan(project_id: str) -> dict[str, Any]:
    project, db_path = _project(project_id)
    conn = connect(db_path)
    try:
        settings = {row["key"]: json.loads(row["value"]) for row in conn.execute("SELECT key,value FROM project_settings").fetchall()}
        style = str(settings.get("image_style") or _default_style(str(project["genre"])))
        character_rows = conn.execute("SELECT * FROM characters ORDER BY name COLLATE NOCASE").fetchall()
        characters = [{key: row[key] for key in row.keys()} for row in character_rows]
        beats = [{key: row[key] for key in row.keys()} for row in conn.execute("SELECT * FROM beats ORDER BY sort_order, created_at").fetchall()]
        by_unit: dict[str, list[dict[str, Any]]] = {}
        for beat in beats:
            unit_id = beat.get("image_unit_id") or f"unassigned-{beat['id']}"
            by_unit.setdefault(unit_id, []).append(beat)
        units: list[dict[str, Any]] = []
        for index, (unit_id, rows) in enumerate(by_unit.items(), 1):
            lead = rows[0]
            char_ids: list[str] = []
            for row in rows:
                for cid in _json_list(row.get("character_ids")):
                    if cid not in char_ids:
                        char_ids.append(cid)
            unit_chars = [c for c in characters if c["id"] in char_ids]
            unit = {
                "unit_id": unit_id,
                "index": index,
                "lead_beat_id": lead["id"],
                "beat_ids": [row["id"] for row in rows],
                "kind": lead["kind"],
                "beat_rows": rows,
                "text_lines": [row["text"] for row in rows if row["text"]],
                "scene_descriptions": [row["scene_description"] for row in rows if row["scene_description"]],
                "character_ids": char_ids,
                "characters": [{"id": c["id"], "name": c["name"]} for c in unit_chars],
                "hold_sec": sum(float(row.get("hold_sec") or 4) for row in rows if row["kind"] in ("intro", "outro")) if lead["kind"] != "beat" else None,
            }
            active = conn.execute(
                "SELECT version_number, relative_path FROM image_versions WHERE beat_id=? AND shot_index=0 AND is_active=1",
                (lead["id"],),
            ).fetchone()
            versions = conn.execute(
                "SELECT version_number, relative_path, is_active FROM image_versions WHERE beat_id=? AND shot_index=0 ORDER BY version_number DESC",
                (lead["id"],),
            ).fetchall()
            unit["active_image"] = active["relative_path"] if active else None
            unit["active_version"] = active["version_number"] if active else None
            unit["versions"] = [{"version": v["version_number"], "path": v["relative_path"], "active": bool(v["is_active"])} for v in versions]
            unit["prompt"] = _scene_prompt(str(project["genre"]), unit, unit_chars, style, str(settings.get("page_orient", "portrait")))
            units.append(unit)
        character_plans = [{
            "id": c["id"], "name": c["name"], "has_sheet": bool(c.get("reference_image")),
            "reference_image": c.get("reference_image"), "prompt": _character_sheet_prompt(c, style),
        } for c in characters]
        story_lines = []
        for beat in beats:
            names = [c["name"] for c in characters if c["id"] in _json_list(beat.get("character_ids"))]
            prefix = "opening image" if beat["kind"] == "intro" else "closing image" if beat["kind"] == "outro" else "scene"
            story_lines.append(f"{len(story_lines)+1}. [{prefix}] {beat['text']} | characters: {', '.join(names) if names else 'none'} | visual: {beat['scene_description']}")
        return {
            "project_id": project_id,
            "genre": project["genre"],
            "style": style,
            "style_presets": STYLE_PRESETS,
            "opening_message": _opening_message(str(project["genre"]), style, characters),
            "story_overview": "Here is the whole story for context, so you can keep settings, props and lighting consistent and vary camera angles. Do NOT generate anything yet; just reply 'got it'.\n\n" + "\n".join(story_lines),
            "characters": character_plans,
            "units": units,
        }
    finally:
        conn.close()


def save_image_style(project_id: str, style: str) -> dict[str, Any]:
    if not style.strip() or len(style) > 4000:
        raise HTTPException(status_code=400, detail="Image style must contain 1 to 4,000 characters")
    _, db_path = _project(project_id)
    _write_settings(db_path, {"image_style": style.strip()})
    return get_image_plan(project_id)


def _image_unit_lead(conn: sqlite3.Connection, unit_id: str) -> tuple[sqlite3.Row, list[sqlite3.Row]]:
    rows = conn.execute("SELECT * FROM beats WHERE image_unit_id=? ORDER BY sort_order, created_at", (unit_id,)).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail="Image unit not found")
    return rows[0], rows


def _save_unit_image(project_id: str, unit_id: str, upload: UploadFile, *, missing_only: bool = False) -> dict[str, Any]:
    project, db_path = _project(project_id)
    raw = upload.file.read(MAX_IMAGE_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="The uploaded image is empty")
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Images must be 30 MB or smaller")
    conn = connect(db_path)
    try:
        lead, rows = _image_unit_lead(conn, unit_id)
        conn.execute("BEGIN IMMEDIATE")
        if missing_only and conn.execute("SELECT 1 FROM image_versions WHERE beat_id=? AND shot_index=0 AND is_active=1", (lead["id"],)).fetchone():
            raise HTTPException(status_code=409, detail="This image slot is already filled; refresh the plan before uploading")
        latest = conn.execute("SELECT COALESCE(MAX(version_number),0) FROM image_versions WHERE beat_id=? AND shot_index=0", (lead["id"],)).fetchone()[0]
        version = int(latest or 0) + 1
        filename = f"{lead['id']}.png" if version == 1 else f"{lead['id']}_v{version}.png"
        project_dir = Path(str(project["project_path"])).resolve()
        image_dir = project_dir / "images"
        image_dir.mkdir(parents=True, exist_ok=True)
        destination = image_dir / filename
        try:
            with Image.open(BytesIO(raw)) as source:
                converted = ImageOps.exif_transpose(source).convert("RGB")
                converted.save(destination, format="PNG", optimize=True)
        except (UnidentifiedImageError, OSError, ValueError):
            raise HTTPException(status_code=400, detail="The file is not a supported PNG, JPEG or WebP image")
        relative = f"images/{filename}"
        now = _now()
        conn.execute("UPDATE image_versions SET is_active=0 WHERE beat_id=? AND shot_index=0", (lead["id"],))
        conn.execute(
            "INSERT INTO image_versions(id,beat_id,shot_index,version_number,relative_path,is_active,created_at) VALUES(?,?,?,?,?,?,?)",
            (f"img-{uuid.uuid4().hex[:10]}", lead["id"], 0, version, relative, 1, now),
        )
        for beat in rows:
            conn.execute("UPDATE beats SET image_status='done', image_error=NULL, image_attempt=?, updated_at=? WHERE id=?", (version, now, beat["id"]))
        conn.commit()
        return {"unit_id": unit_id, "lead_beat_id": lead["id"], "version": version, "path": relative, "status": "uploaded"}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def upload_unit_image(project_id: str, unit_id: str, upload: UploadFile, *, missing_only: bool = False) -> dict[str, Any]:
    return _save_unit_image(project_id, unit_id, upload, missing_only=missing_only)


def bulk_upload_images(project_id: str, start_unit_id: str | None, uploads: list[UploadFile]) -> dict[str, Any]:
    plan = get_image_plan(project_id)
    units = plan["units"]
    if not units:
        raise HTTPException(status_code=400, detail="There are no image units in this project")
    start = 0
    if start_unit_id:
        matches = [i for i, unit in enumerate(units) if unit["unit_id"] == start_unit_id]
        if not matches:
            raise HTTPException(status_code=400, detail="The selected starting image unit does not exist")
        start = matches[0]
    available = units[start:start + len(uploads)]
    if len(available) < len(uploads):
        raise HTTPException(status_code=400, detail=f"Only {len(available)} image slots remain from the selected starting point")
    results = []
    for upload, unit in zip(uploads, available):
        try:
            results.append(_save_unit_image(project_id, unit["unit_id"], upload))
        finally:
            upload.file.close()
    return {"uploaded": len(results), "assignments": results}


def get_unit_image_path(project_id: str, unit_id: str) -> Path:
    project, db_path = _project(project_id)
    conn = connect(db_path)
    try:
        lead, _ = _image_unit_lead(conn, unit_id)
        row = conn.execute("SELECT relative_path FROM image_versions WHERE beat_id=? AND shot_index=0 AND is_active=1", (lead["id"],)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="This image unit has no uploaded image")
        project_dir = Path(str(project["project_path"])).resolve()
        path = (project_dir / row["relative_path"]).resolve()
        if project_dir not in path.parents or not path.is_file():
            raise HTTPException(status_code=404, detail="The image file is missing")
        return path
    finally:
        conn.close()


def list_unit_versions(project_id: str, unit_id: str) -> dict[str, Any]:
    _, db_path = _project(project_id)
    conn = connect(db_path)
    try:
        lead, _ = _image_unit_lead(conn, unit_id)
        rows = conn.execute("SELECT version_number,relative_path,is_active,created_at FROM image_versions WHERE beat_id=? AND shot_index=0 ORDER BY version_number DESC", (lead["id"],)).fetchall()
        return {"unit_id": unit_id, "versions": [{"version": r["version_number"], "path": r["relative_path"], "active": bool(r["is_active"]), "created_at": r["created_at"]} for r in rows]}
    finally:
        conn.close()


def select_unit_version(project_id: str, unit_id: str, version: int) -> dict[str, Any]:
    _, db_path = _project(project_id)
    conn = connect(db_path)
    try:
        lead, rows = _image_unit_lead(conn, unit_id)
        exists = conn.execute("SELECT id FROM image_versions WHERE beat_id=? AND shot_index=0 AND version_number=?", (lead["id"], version)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Image version not found")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE image_versions SET is_active=0 WHERE beat_id=? AND shot_index=0", (lead["id"],))
        conn.execute("UPDATE image_versions SET is_active=1 WHERE beat_id=? AND shot_index=0 AND version_number=?", (lead["id"], version))
        for beat in rows:
            conn.execute("UPDATE beats SET image_status='done',image_attempt=?,updated_at=? WHERE id=?", (version,_now(),beat["id"]))
        conn.commit()
        return {"unit_id": unit_id, "active_version": version, "status": "selected"}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
