from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

APP_NAME = "Pixelscroll"
APP_VERSION = "0.6.5"


def get_data_root() -> Path:
    """Return the writable data root for installed, portable, or development use."""
    override = os.environ.get("PIXELSCROLL_DATA_DIR")
    if override:
        root = Path(override).expanduser().resolve()
    elif os.environ.get("PIXELSCROLL_PORTABLE") == "1":
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).resolve().parent
        else:
            base = Path(__file__).resolve().parents[2]
        root = base / "UserData"
    elif sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APP_NAME
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP_NAME

    root.mkdir(parents=True, exist_ok=True)
    return root


def get_projects_root() -> Path:
    path = get_data_root() / "Projects"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_catalog_path() -> Path:
    return get_data_root() / "catalog.sqlite"


def get_log_root() -> Path:
    path = get_data_root() / "Logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_runtime_root() -> Path:
    path = get_data_root() / "Runtime"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _managed_ffmpeg_executable(name: str) -> str | None:
    root = get_runtime_root() / "ffmpeg"
    if root.is_dir():
        # Only accept a complete managed FFmpeg pair; never select a partial update.
        folders = [
            item for item in root.iterdir()
            if item.is_dir() and re.fullmatch(r"\d+(?:\.\d+){1,3}", item.name)
        ]
        for folder in sorted(folders, key=lambda item: tuple(int(part) for part in item.name.split(".")), reverse=True):
            candidate = folder / "bin" / f"{name}.exe"
            pair = folder / "bin" / ("ffprobe.exe" if name == "ffmpeg" else "ffmpeg.exe")
            if folder.is_dir() and candidate.is_file() and pair.is_file():
                return str(candidate)
    return None


def get_ffmpeg_executable() -> str | None:
    return _managed_ffmpeg_executable("ffmpeg") or shutil.which("ffmpeg")


def get_ffprobe_executable() -> str | None:
    return _managed_ffmpeg_executable("ffprobe") or shutil.which("ffprobe")
