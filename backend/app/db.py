from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import get_catalog_path

CATALOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    genre TEXT NOT NULL CHECK (genre IN ('storyteller', 'explainer', 'comic')),
    mode TEXT NOT NULL CHECK (mode IN ('single_narrator', 'multi_voice')),
    project_path TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_projects_updated ON projects(updated_at DESC);
CREATE TABLE IF NOT EXISTS art_styles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    style TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS style_library_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

PROJECT_SCHEMA = """
CREATE TABLE IF NOT EXISTS project_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS characters (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    key_traits TEXT NOT NULL DEFAULT '',
    voice_id TEXT,
    voice_speed REAL NOT NULL DEFAULT 1.0,
    reference_image TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beats (
    id TEXT PRIMARY KEY,
    text TEXT NOT NULL DEFAULT '',
    scene_description TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'beat' CHECK (kind IN ('beat', 'intro', 'outro')),
    image_unit_id TEXT,
    primary_character_id TEXT,
    character_ids TEXT NOT NULL DEFAULT '[]',
    extra_scene_descriptions TEXT NOT NULL DEFAULT '[]',
    hold_sec REAL NOT NULL DEFAULT 4.0,
    duration_sec REAL,
    audio_path TEXT,
    audio_sig TEXT,
    audio_error TEXT,
    audio_status TEXT NOT NULL DEFAULT 'pending',
    image_status TEXT NOT NULL DEFAULT 'pending',
    image_error TEXT,
    image_attempt INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_beats_order ON beats(sort_order);
CREATE TABLE IF NOT EXISTS image_versions (
    id TEXT PRIMARY KEY,
    beat_id TEXT NOT NULL,
    shot_index INTEGER NOT NULL DEFAULT 0,
    version_number INTEGER NOT NULL,
    relative_path TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (beat_id) REFERENCES beats(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS job_runs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    state TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS job_events (
    job_id TEXT NOT NULL,
    event_index INTEGER NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(job_id, event_index),
    FOREIGN KEY(job_id) REFERENCES job_runs(id) ON DELETE CASCADE
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


@contextmanager
def managed_connect(path: Path) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection and always commit/rollback and close it."""
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def catalog_connection() -> Iterator[sqlite3.Connection]:
    conn = connect(get_catalog_path())
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_catalog() -> None:
    with catalog_connection() as conn:
        conn.executescript(CATALOG_SCHEMA)


def initialize_project_database(path: Path) -> None:
    conn = connect(path)
    try:
        conn.executescript(PROJECT_SCHEMA)
        # Forward-only, idempotent migrations for projects created by earlier builds.
        existing = {row[1] for row in conn.execute("PRAGMA table_info(beats)").fetchall()}
        additions = {
            "character_ids": "TEXT NOT NULL DEFAULT '[]'",
            "extra_scene_descriptions": "TEXT NOT NULL DEFAULT '[]'",
            "hold_sec": "REAL NOT NULL DEFAULT 4.0",
            "audio_sig": "TEXT",
            "audio_error": "TEXT",
            "image_error": "TEXT",
            "image_attempt": "INTEGER NOT NULL DEFAULT 0",
        }
        for column, declaration in additions.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE beats ADD COLUMN {column} {declaration}")
        conn.commit()
    finally:
        conn.close()
