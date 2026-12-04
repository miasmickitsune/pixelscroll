"""Account-wide reusable image-style presets.

Styles live in catalog.sqlite, separately from project databases. Applying a style
copies its text into the project. Editing/deleting a library record therefore never
mutates an existing project's prompts or backup.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from .db import catalog_connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_name(name: str) -> str:
    value = name.strip()
    if not value or len(value) > 80:
        raise HTTPException(status_code=400, detail="Style name must be 1 to 80 characters")
    return value


def _clean_style(style: str) -> str:
    value = style.strip()
    if not value or len(value) > 4000:
        raise HTTPException(status_code=400, detail="Style description must be 1 to 4,000 characters")
    return value


def _dict(row: sqlite3.Row) -> dict[str, Any]:
    return {column: row[column] for column in row.keys() if column != "name_key"}


def _unique_name(conn: sqlite3.Connection, requested: str, excluding: str | None = None) -> None:
    found = conn.execute("SELECT id FROM art_styles WHERE name_key = ?", (requested.casefold(),)).fetchone()
    if found and found["id"] != excluding:
        raise HTTPException(status_code=409, detail="A saved style already uses this name")


def _migrate_legacy_custom_styles(conn: sqlite3.Connection) -> None:
    """One-time copy of existing per-project custom descriptions into the library.

    Nothing is changed in projects, and a failed/missing project is skipped without
    preventing the other projects from being imported. Each distinct description is
    imported once. The completion marker and entries commit in a single transaction.
    """
    marker = "art_styles_legacy_import_v1"
    if conn.execute("SELECT 1 FROM style_library_meta WHERE key=?", (marker,)).fetchone():
        return
    from .image_services import STYLE_PRESETS, _default_style

    builtin = {preset["style"] for preset in STYLE_PRESETS}
    builtin.update(_default_style(genre) for genre in ("storyteller", "explainer", "comic"))
    seen = {row["style"] for row in conn.execute("SELECT style FROM art_styles")}
    rows = conn.execute("SELECT title, genre, project_path FROM projects ORDER BY created_at, id").fetchall()
    for row in rows:
        db = Path(str(row["project_path"])) / "project.sqlite"
        try:
            if not db.is_file():
                continue
            with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as project_conn:
                result = project_conn.execute("SELECT value FROM project_settings WHERE key='image_style'").fetchone()
            if not result:
                continue
            value = json.loads(result[0])
            if not isinstance(value, str):
                continue
            description = value.strip()
        except (sqlite3.Error, OSError, ValueError, TypeError):
            continue
        if not description or description in builtin or description in seen or len(description) > 4000:
            continue
        seen.add(description)
        base = (f"Imported · {row['title']}" or "Imported style")[:80]
        name = base
        n = 2
        while conn.execute("SELECT 1 FROM art_styles WHERE name_key=?", (name.casefold(),)).fetchone():
            suffix = f" ({n})"
            name = base[:80 - len(suffix)] + suffix
            n += 1
        now = _now()
        conn.execute(
            "INSERT INTO art_styles(id, name, name_key, style, created_at, updated_at) VALUES(?,?,?,?,?,?)",
            (f"style-{uuid.uuid4().hex}", name, name.casefold(), description, now, now),
        )
    conn.execute("INSERT INTO style_library_meta(key,value) VALUES(?,?)", (marker, _now()))


def list_art_styles() -> list[dict[str, Any]]:
    with catalog_connection() as conn:
        _migrate_legacy_custom_styles(conn)
        return [_dict(row) for row in conn.execute("SELECT * FROM art_styles ORDER BY name COLLATE NOCASE, id")]


def create_art_style(name: str, style: str) -> dict[str, Any]:
    name = _clean_name(name)
    style = _clean_style(style)
    with catalog_connection() as conn:
        _migrate_legacy_custom_styles(conn)
        _unique_name(conn, name)
        now = _now()
        ident = f"style-{uuid.uuid4().hex}"
        conn.execute("INSERT INTO art_styles(id,name,name_key,style,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                     (ident, name, name.casefold(), style, now, now))
        return _dict(conn.execute("SELECT * FROM art_styles WHERE id=?", (ident,)).fetchone())


def update_art_style(ident: str, name: str, style: str) -> dict[str, Any]:
    name = _clean_name(name)
    style = _clean_style(style)
    with catalog_connection() as conn:
        if not conn.execute("SELECT 1 FROM art_styles WHERE id=?", (ident,)).fetchone():
            raise HTTPException(status_code=404, detail="Saved style not found")
        _unique_name(conn, name, excluding=ident)
        conn.execute("UPDATE art_styles SET name=?, name_key=?, style=?, updated_at=? WHERE id=?",
                     (name, name.casefold(), style, _now(), ident))
        return _dict(conn.execute("SELECT * FROM art_styles WHERE id=?", (ident,)).fetchone())


def duplicate_art_style(ident: str) -> dict[str, Any]:
    with catalog_connection() as conn:
        row = conn.execute("SELECT * FROM art_styles WHERE id=?", (ident,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Saved style not found")
        base = f"{row['name']} (copy)"[:80]
        name = base
        n = 2
        while conn.execute("SELECT 1 FROM art_styles WHERE name_key=?", (name.casefold(),)).fetchone():
            suffix = f" {n}"
            name = base[:80 - len(suffix)] + suffix
            n += 1
        new_id = f"style-{uuid.uuid4().hex}"
        now = _now()
        conn.execute("INSERT INTO art_styles(id,name,name_key,style,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                     (new_id, name, name.casefold(), row["style"], now, now))
        return _dict(conn.execute("SELECT * FROM art_styles WHERE id=?", (new_id,)).fetchone())


def delete_art_style(ident: str) -> dict[str, str]:
    with catalog_connection() as conn:
        result = conn.execute("DELETE FROM art_styles WHERE id=?", (ident,))
        if result.rowcount != 1:
            raise HTTPException(status_code=404, detail="Saved style not found")
    return {"id": ident, "status": "deleted"}


def import_art_styles(payload: Any) -> dict[str, Any]:
    """Validate the entire JSON collection before importing; never overwrite styles."""
    entries = payload if isinstance(payload, list) else [payload]
    if not entries or len(entries) > 500:
        raise HTTPException(status_code=400, detail="Import 1 to 500 styles at a time")
    cleaned = []
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not isinstance(entry.get("description"), str):
            raise HTTPException(status_code=400, detail=f"Style {index} must contain name and description strings")
        cleaned.append((_clean_name(entry["name"]), _clean_style(entry["description"])))
    imported, skipped, renamed = 0, 0, 0
    with catalog_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _migrate_legacy_custom_styles(conn)
        for base, style in cleaned:
            name, n = base, 2
            while True:
                existing = conn.execute("SELECT style FROM art_styles WHERE name_key=?", (name.casefold(),)).fetchone()
                if not existing:
                    now = _now()
                    conn.execute("INSERT INTO art_styles(id,name,name_key,style,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                                 (f"style-{uuid.uuid4().hex}", name, name.casefold(), style, now, now))
                    imported += 1
                    renamed += int(name != base)
                    break
                if existing["style"] == style:
                    skipped += 1
                    break
                suffix = f" ({n})"
                name = base[:80-len(suffix)] + suffix
                n += 1
    return {"imported": imported, "skipped": skipped, "renamed": renamed}
