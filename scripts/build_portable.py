"""Build a verified portable ZIP without staging or modifying the installer tree."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile
import time
import zipfile

LAUNCHER = (
    '@echo off\r\ncd /d "%~dp0"\r\n'
    'set "PIXELSCROLL_PORTABLE=1"\r\n'
    'start "" "%~dp0Pixelscroll.exe"\r\nexit /b 0\r\n'
)
FORBIDDEN = {"userdata", "projects", "runtime", "models", "logs"}


def required_files(version: str) -> set[str]:
    return {
        "Pixelscroll.exe",
        "_internal/frontend/dist/index.html",
        "_internal/frontend/dist/build-info.json",
        "_internal/frontend/dist/favicon.ico",
        "_internal/frontend/dist/pixelscroll-mark.svg",
        f"_internal/branding/pixelscroll-{version}.ico",
        "_internal/worker/audio_worker.py",
        "_internal/prompts/storyteller.txt",
        "_internal/prompts/explainer.txt",
        "_internal/prompts/comic.txt",
    }


def bundle_files(dist: Path, version: str) -> list[tuple[Path, str]]:
    files = []
    for path in sorted(dist.rglob("*")):
        rel = path.relative_to(dist)
        if (rel.parts[0].lower() in FORBIDDEN
                or rel.name.lower() in {"catalog.sqlite", "pixelscroll-portable.bat"}):
            raise ValueError(f"Unexpected user data or launcher in build: {rel}")
        if path.is_symlink():
            raise ValueError(f"Unexpected symbolic link in build: {rel}")
        if path.is_file():
            files.append((path, rel.as_posix()))
    missing = required_files(version) - {name for _, name in files}
    if missing:
        raise ValueError(f"Build is incomplete: {', '.join(sorted(missing))}")
    info = json.loads((dist / "_internal/frontend/dist/build-info.json").read_text(encoding="utf-8-sig"))
    if info.get("ui_version") != version:
        raise ValueError(f"Bundled UI version does not match {version}")
    return files


def build_portable(dist: Path, output: Path, version: str, *, attempts: int = 5,
                   delay: float = 2.0) -> None:
    if attempts < 1:
        raise ValueError("attempts must be positive")
    for attempt in range(1, attempts + 1):
        temporary = None
        try:
            files = bundle_files(dist, version)
            # Keep temporary and final archives on the same volume for atomic replacement.
            with tempfile.NamedTemporaryFile(prefix=".portable-", suffix=".zip.tmp",
                                             dir=output.parent, delete=False) as handle:
                temporary = Path(handle.name)
            with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=6, allowZip64=True) as archive:
                for path, name in files:
                    archive.write(path, name)
                archive.writestr("Pixelscroll-Portable.bat", LAUNCHER)
            with zipfile.ZipFile(temporary) as archive:
                expected = {name for _, name in files} | {"Pixelscroll-Portable.bat"}
                if set(archive.namelist()) != expected:
                    raise ValueError("Portable ZIP entries do not match the build")
                corrupt = archive.testzip()
                if corrupt is not None:
                    raise ValueError(f"Portable ZIP CRC check failed: {corrupt}")
            os.replace(temporary, output)
            return
        except OSError as exc:
            if attempt == attempts:
                raise
            print(f"Portable ZIP attempt {attempt}/{attempts} failed: {exc}. "
                  "Retrying after a short delay.", flush=True)
            time.sleep(delay * attempt)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError as exc:
                    print(f"Warning: could not remove temporary archive {temporary}: {exc}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    build_portable(args.dist, args.output, args.version)
