from __future__ import annotations

import atexit
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from fastapi import HTTPException

from .config import APP_VERSION, get_data_root
from .webview2 import get_webview2_version

# Keep the small bootstrap utility pinned and verify it before execution.
UV_VERSION = "0.13.8"
UV_ARCHIVE_URL = (
    f"https://releases.astral.sh/github/uv/releases/download/{UV_VERSION}/"
    "uv-x86_64-pc-windows-msvc.zip"
)
UV_SHA256 = "529e78a9cec6cd7e3e014f7ecd8bda0c113969d4ed0f2efeedb85c30943325b8"

FFMPEG_VERSION_URL = "https://www.gyan.dev/ffmpeg/builds/release-version"
PYTHON_VERSION = "3.11"
KOKORO_VERSION = "0.9.4"
MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024
MAX_EXTRACTED_BYTES = 2 * 1024 * 1024 * 1024
MAX_ARCHIVE_FILES = 50_000
CHUNK_SIZE = 1024 * 1024

_lock = threading.RLock()
_thread: threading.Thread | None = None
_command_lock = threading.RLock()
_active_commands: set[subprocess.Popen] = set()
# Probe the *executable*, not just Path.is_file(): uv's Windows trampoline can
# remain on disk after its base interpreter becomes unreachable.
_probe_lock = threading.RLock()
_probe_cache: dict[str, tuple[float, bool, str | None]] = {}


def _terminate_setup_commands() -> None:
    with _command_lock:
        children = list(_active_commands)
    for child in children:
        try:
            if child.poll() is None:
                child.kill()
        except OSError:
            pass


atexit.register(_terminate_setup_commands)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _runtime_root() -> Path:
    path = get_data_root() / "Runtime"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _state_path() -> Path:
    return _runtime_root() / "runtime-state.json"


def _default_state() -> dict[str, Any]:
    return {
        "state": "not_installed",
        "stage": "idle",
        "progress": 0,
        "message": "Local production tools have not been installed yet.",
        "error": None,
        "updated_at": _utc_now(),
        "components": {},
        "logs": [],
    }


def _read_state() -> dict[str, Any]:
    path = _state_path()
    try:
        if not path.is_file():
            return _default_state()
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            return _default_state()
        merged = _default_state()
        merged.update(value)
        if not isinstance(merged.get("logs"), list):
            merged["logs"] = []
        return merged
    except (OSError, json.JSONDecodeError):
        return _default_state()


def _write_state(**updates: Any) -> dict[str, Any]:
    with _lock:
        state = _read_state()
        state.update(updates)
        state["updated_at"] = _utc_now()
        path = _state_path()
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
        temporary.replace(path)
        return state


def _append_log(message: str, level: str = "info") -> None:
    with _lock:
        state = _read_state()
        logs = list(state.get("logs") or [])
        logs.append({"time": _utc_now(), "level": level, "message": str(message)[:1000]})
        state["logs"] = logs[-80:]
        state["updated_at"] = _utc_now()
        path = _state_path()
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
        temporary.replace(path)


def _is_windows_x64() -> bool:
    return sys.platform == "win32" and platform.machine().lower() in {"amd64", "x86_64"}


def get_uv_path() -> Path | None:
    candidate = _runtime_root() / "uv" / "uv.exe"
    try:
        return candidate if candidate.is_file() else None
    except OSError as exc:
        logging.warning("Cannot inspect uv launcher: %s", exc)
        return None


def get_managed_python_path() -> Path | None:
    """Find uv's Python without following reparse points during status checks.

    A Windows-managed Python executable can be a link/reparse point that makes
    pathlib.rglob()/Path.exists() raise WinError 448 (untrusted mount point).
    Merely asking for the runtime inventory must never crash the whole app.
    Enumerate directory-entry *names* rather than resolving/stat-ing executables.
    The installer separately verifies the Python version by executing it.
    """
    root = _runtime_root() / "python"
    try:
        with os.scandir(root) as entries:
            versions = [entry.name for entry in entries if entry.name.lower().startswith("cpython-3.11")]
    except FileNotFoundError:
        return None
    except OSError as exc:
        logging.warning("Cannot list managed Python installations: %s", exc)
        return None

    def version_key(folder: str) -> tuple[int, ...]:
        # uv uses cpython-3.11[.patch]-windows-x86_64-none.
        match = re.match(r"cpython-(\d+)\.(\d+)(?:\.(\d+))?", folder)
        return tuple(map(int, (match.group(1), match.group(2), match.group(3) or "0"))) if match else (0, 0, 0)

    for name in sorted(versions, key=version_key, reverse=True):
        folder = root / name
        try:
            with os.scandir(folder) as entries:
                if any(entry.name.casefold() == "python.exe" for entry in entries):
                    return folder / "python.exe"
        except OSError as exc:
            # Don't take the library down because one managed install is stale,
            # protected by Windows, or temporarily inaccessible.
            logging.warning("Cannot inspect managed Python folder %s: %s", name, exc)
    return None


def get_audio_python_path() -> Path | None:
    environment = _runtime_root() / "audio-env"
    candidate = environment / "Scripts" / "python.exe"
    ready_marker = environment / ".pixelscroll-ready"
    try:
        return candidate if candidate.is_file() and ready_marker.is_file() else None
    except OSError as exc:
        # An inaccessible Windows reparse point is not a reason to crash the API.
        logging.warning("Cannot access narration environment launcher: %s", exc)
        return None


def check_audio_python(path: Path, *, force: bool = False) -> tuple[bool, str | None]:
    """Launch the actual narration interpreter, not just inspect its file.

    The first launch from Inno Setup may transiently fail to traverse a uv
    managed junction. Retry only that known, fast failure, never a timeout or
    unrelated error; a broken environment still reports Repair required.
    """
    key = str(path)
    now = time.monotonic()
    with _probe_lock:
        previous = _probe_cache.get(key)
        if not force and previous and now - previous[0] < (30 if previous[1] else 8):
            return previous[1], previous[2]

    result: tuple[bool, str | None] = (False, "Python could not start")
    for attempt in range(2):
        try:
            completed = subprocess.run(
                [key, "-I", "-c", "import sys; print('PIXELSCROLL_PYTHON_OK'); print(sys.prefix)"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            lines = completed.stdout.strip().splitlines()
            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout or f"Exit code {completed.returncode}").strip()[-350:]
                result = (False, detail or "Python exited without starting")
            elif len(lines) < 2 or lines[-2] != "PIXELSCROLL_PYTHON_OK":
                result = (False, "The narrator's Python environment returned an unexpected response")
            elif os.path.normcase(os.path.normpath(lines[-1])) != os.path.normcase(os.path.normpath(str(path.parent.parent))):
                result = (False, "Python started outside the expected narration environment")
            else:
                result = (True, None)
        except (OSError, subprocess.TimeoutExpired) as exc:
            result = (False, str(exc)[-350:])
        if result[0] or attempt or not _is_transient_python_launch_error(result[1]):
            break
        logging.warning("Retrying transient narration launcher failure: %s", result[1])
        time.sleep(0.4)

    with _probe_lock:
        _probe_cache[key] = (time.monotonic(), result[0], result[1])
    return result


def _is_transient_python_launch_error(message: str | None) -> bool:
    if not message:
        return False
    lowered = message.lower()
    return any(token in lowered for token in (
        "uv trampoline failed", "winerror 448", "untrusted mount point",
    ))


def _clear_audio_python_probe() -> None:
    with _probe_lock:
        _probe_cache.clear()


def get_audio_worker_path() -> Path | None:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        candidates = [base / "worker" / "audio_worker.py"]
    else:
        backend_root = Path(__file__).resolve().parents[1]
        candidates = [backend_root / "worker" / "audio_worker.py"]
    return next((item for item in candidates if item.is_file()), None)


def runtime_status() -> dict[str, Any]:
    state = _read_state()
    ffmpeg_path = None
    ffprobe_path = None
    ffmpeg_root = _runtime_root() / "ffmpeg"
    # A mounted/reparse-point directory may temporarily raise WinError 448.
    # Show the remaining components instead of returning an HTTP 500.
    try:
        with os.scandir(ffmpeg_root) as entries:
            names = [entry.name for entry in entries if re.fullmatch(r"\d+(?:\.\d+){1,3}", entry.name)]
    except FileNotFoundError:
        names = []
    except OSError as exc:
        logging.warning("Cannot enumerate managed FFmpeg: %s", exc)
        names = []
    for name in sorted(names, key=lambda n: tuple(int(part) for part in n.split(".")), reverse=True):
        folder = ffmpeg_root / name / "bin"
        ffmpeg_candidate = folder / "ffmpeg.exe"
        ffprobe_candidate = folder / "ffprobe.exe"
        try:
            if ffmpeg_candidate.is_file() and ffprobe_candidate.is_file():
                ffmpeg_path = str(ffmpeg_candidate)
                ffprobe_path = str(ffprobe_candidate)
                break
        except OSError as exc:
            logging.warning("Cannot inspect managed FFmpeg at %s: %s", folder, exc)

    uv_path = get_uv_path()
    managed_python = get_managed_python_path()
    audio_python = get_audio_python_path()
    # Never run an incomplete venv while the installer is replacing it.
    narration_ready, narration_error = (check_audio_python(audio_python) if audio_python and state.get("state") not in {"running", "queued"} else (bool(audio_python), None))
    webview2_version = get_webview2_version()
    components = {
        "uv": {"installed": bool(uv_path), "path": str(uv_path) if uv_path else None, "version": UV_VERSION},
        "python": {"installed": bool(managed_python), "path": str(managed_python) if managed_python else None, "version": PYTHON_VERSION},
        "narration": {"installed": narration_ready, "path": str(audio_python) if audio_python else None, "version": f"Kokoro {KOKORO_VERSION}", "error": narration_error},
        "ffmpeg": {"installed": bool(ffmpeg_path), "path": ffmpeg_path, "ffprobe_path": ffprobe_path},
        "webview2": {"installed": bool(webview2_version), "path": None, "version": webview2_version},
    }
    installed = bool(components["uv"]["installed"] and components["python"]["installed"] and components["narration"]["installed"] and components["ffmpeg"]["installed"])
    if installed and state.get("state") not in {"running", "queued"}:
        state["state"] = "installed"
        state["progress"] = 100
        state["message"] = "Local production runtime is ready."
        state["error"] = None
    elif audio_python and not narration_ready and state.get("state") not in {"running", "queued"}:
        state["state"] = "needs_repair"
        state["message"] = "The narration Python launcher exists but cannot run. Repair local tools to restore narration."
        state["error"] = f"Python launch failed: {narration_error}"
    elif state.get("state") == "not_installed" and any(item["installed"] for item in components.values()):
        state["message"] = "Some local components are already present. Run setup to complete or repair the runtime."
    state["components"] = components
    state["logs"] = state.get("logs") if isinstance(state.get("logs"), list) else []
    try:
        state["progress"] = max(0, min(100, int(state.get("progress") or 0)))
    except (TypeError, ValueError, OverflowError):
        state["progress"] = 0
    state["installed"] = installed
    state["supported_platform"] = _is_windows_x64()
    state["desktop_ready"] = bool(webview2_version) if _is_windows_x64() else False
    state["can_install"] = _is_windows_x64() and state.get("state") not in {"running", "queued"}
    state["estimated_download"] = "Approximately 600 MB–1.2 GB, depending on package updates."
    return state


def mark_runtime_install_interrupted() -> None:
    state = _read_state()
    if state.get("state") in {"running", "queued"}:
        _write_state(
            state="interrupted",
            stage="interrupted",
            message="Setup was interrupted when Pixelscroll closed. Run setup again to continue.",
            error="The previous setup process did not finish.",
        )
        _append_log("Previous runtime setup was interrupted by application shutdown.", "warning")


def _download(
    url: str,
    destination: Path,
    progress_start: int,
    progress_end: int,
    label: str,
) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": f"Pixelscroll/{APP_VERSION} local-runtime-setup"},
    )
    temporary = destination.with_suffix(destination.suffix + ".part")
    downloaded = 0
    try:
        with urllib.request.urlopen(request, timeout=45) as response, temporary.open("wb") as output:
            total = int(response.headers.get("Content-Length") or 0)
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                downloaded += len(chunk)
                if downloaded > MAX_DOWNLOAD_BYTES:
                    raise RuntimeError(f"{label} download exceeded the 2 GiB safety limit.")
                output.write(chunk)
                if total > 0:
                    fraction = min(1.0, downloaded / total)
                    progress = progress_start + round((progress_end - progress_start) * fraction)
                    _write_state(progress=progress, message=f"Downloading {label} · {downloaded // (1024 * 1024)} MB")
        temporary.replace(destination)
        _append_log(f"Downloaded {label} ({downloaded // (1024 * 1024)} MB).")
        return downloaded
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": f"Pixelscroll/{APP_VERSION}"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read(4096).decode("utf-8", errors="replace").strip()


def _safe_zip_member(name: str) -> PurePosixPath:
    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)
    if (
        not normalized
        or "\x00" in normalized
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in path.parts)
        or any(":" in part for part in path.parts)
    ):
        raise RuntimeError("A downloaded archive contains an unsafe file path.")
    return path


def _extract_zip_safely(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_ARCHIVE_FILES:
            raise RuntimeError("Downloaded archive contains too many files.")
        total = sum(max(0, info.file_size) for info in infos)
        if total > MAX_EXTRACTED_BYTES:
            raise RuntimeError("Downloaded archive expands beyond the 2 GiB safety limit.")
        for info in infos:
            safe = _safe_zip_member(info.filename.rstrip("/"))
            mode = (info.external_attr >> 16) & 0xFFFF
            if (mode & 0o170000) == 0o120000:
                raise RuntimeError("Downloaded archive contains a symbolic link.")
            if info.is_dir():
                continue
            target = destination.joinpath(*safe.parts)
            if destination.resolve() not in target.resolve().parents:
                raise RuntimeError("Downloaded archive contains an unsafe destination.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output, length=CHUNK_SIZE)


def _run_command(
    command: list[str],
    env: dict[str, str],
    label: str,
    timeout: int = 3600,
) -> str:
    _write_state(message=label)
    _append_log(label)
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        raise RuntimeError(f"{label} could not start: {exc}") from exc
    with _command_lock:
        _active_commands.add(process)
    try:
        try:
            output, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            output, _ = process.communicate()
            raise RuntimeError(f"{label} timed out. Check your connection and retry.") from exc
        if process.returncode != 0:
            detail = (output or "No diagnostic output")[-1800:]
            raise RuntimeError(f"{label} failed.\n{detail}")
        output = (output or "").strip()
        if output:
            _append_log(output[-1200:])
        return output
    finally:
        with _command_lock:
            _active_commands.discard(process)


def _install_uv(runtime_root: Path, download_root: Path) -> Path:
    archive = download_root / f"uv-{UV_VERSION}-windows-x64.zip"
    _download(UV_ARCHIVE_URL, archive, 2, 8, "uv bootstrap")
    actual = _sha256(archive)
    if actual.lower() != UV_SHA256:
        raise RuntimeError("uv download checksum verification failed. The archive was not installed.")
    unpacked = download_root / "uv-unpacked"
    shutil.rmtree(unpacked, ignore_errors=True)
    _extract_zip_safely(archive, unpacked)
    matches = list(unpacked.rglob("uv.exe"))
    if len(matches) != 1:
        raise RuntimeError("The verified uv archive did not contain exactly one uv.exe.")
    target_dir = runtime_root / "uv"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "uv.exe"
    temporary_target = target_dir / "uv.exe.part"
    shutil.copy2(matches[0], temporary_target)
    temporary_target.replace(target)
    _append_log(f"Installed verified uv {UV_VERSION}.")
    return target


def _commit_directory(staging: Path, target: Path, verify: Callable[[Path], None] | None = None) -> None:
    """Atomically activate a managed directory; roll back failed post-move checks."""
    backup = target.with_name(f".{target.name}.previous")
    if backup.exists() and not target.exists():
        backup.replace(target)
    elif backup.exists():
        shutil.rmtree(backup, ignore_errors=True)

    had_target = target.exists()
    if had_target:
        target.replace(backup)
    try:
        staging.replace(target)
        if verify is not None:
            verify(target)
    except Exception:
        if target.exists() and (not staging.exists()):
            shutil.rmtree(target)
        if had_target and backup.exists() and not target.exists():
            backup.replace(target)
        raise
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)


def _rebuild_audio_environment(build: Callable[[Path], None]) -> None:
    """Build a venv *at its final path* while preserving the previous copy.

    Windows uv trampolines can embed paths. Building under a staging name and
    renaming after verification can leave a working staging interpreter broken
    after activation. Rename the old environment out of the way, create the new
    one at its permanent location, verify it there, and restore the old on error.
    """
    target = _runtime_root() / "audio-env"
    backup = target.with_name(".audio-env.previous")
    if backup.exists():
        # Recovery from a shutdown during a previous repair attempt.
        if target.exists():
            shutil.rmtree(target)
        backup.replace(target)
    had_target = target.exists()
    if had_target:
        target.replace(backup)
    try:
        build(target)
    except Exception:
        _clear_audio_python_probe()
        if target.exists():
            shutil.rmtree(target)
        if had_target and backup.exists():
            backup.replace(target)
        raise
    else:
        _clear_audio_python_probe()
        if backup.exists():
            shutil.rmtree(backup)


def _install_python_and_audio(uv: Path, runtime_root: Path, data_root: Path, env: dict[str, str]) -> str:
    python_dir = runtime_root / "python"
    cache_dir = runtime_root / "uv-cache"
    model_dir = data_root / "Models" / "HuggingFace"
    for folder in (python_dir, cache_dir, model_dir):
        folder.mkdir(parents=True, exist_ok=True)

    managed_env = dict(env)
    managed_env.update({
        "UV_PYTHON_INSTALL_DIR": str(python_dir),
        "UV_CACHE_DIR": str(cache_dir),
        "UV_NO_MODIFY_PATH": "1",
        "UV_LINK_MODE": "copy",
        "UV_PYTHON_PREFERENCE": "only-managed",
        "UV_PYTHON_NO_REGISTRY": "1",
        "UV_INDEX_STRATEGY": "first-index",
        "UV_NO_CONFIG": "1",
        "UV_SYSTEM_CERTS": "1",
        "UV_HTTP_RETRIES": "5",
        "UV_HTTP_TIMEOUT": "120",
        "HF_HOME": str(model_dir),
        "HF_HUB_CACHE": str(model_dir / "hub"),
        "TOKENIZERS_PARALLELISM": "false",
    })

    _write_state(stage="python", progress=10, message="Installing managed Python 3.11")
    _run_command([str(uv), "python", "install", PYTHON_VERSION], managed_env, "Installing managed Python 3.11", 1800)
    managed_python = get_managed_python_path()
    if not managed_python:
        raise RuntimeError("uv completed without a discoverable managed Python 3.11 interpreter.")
    python_runtime_version = _run_command(
        [str(managed_python), "-c", "import platform; print(platform.python_version())"],
        managed_env,
        "Verifying the managed Python version",
        60,
    )
    if not python_runtime_version.startswith("3.11."):
        raise RuntimeError(f"Managed Python version mismatch: expected 3.11.x, received {python_runtime_version}.")

    def build_at_final_path(venv_dir: Path) -> None:
        # Do not create the environment under a temporary path and then move it:
        # the Windows uv trampoline must be generated for the location it runs.
        _write_state(stage="audio_environment", progress=22, message="Preparing the isolated narration environment")
        _run_command(
            [str(uv), "venv", "--python", str(managed_python), "--seed", str(venv_dir)],
            managed_env, "Preparing the isolated narration environment", 900,
        )
        python_exe = venv_dir / "Scripts" / "python.exe"
        if not python_exe.is_file():
            raise RuntimeError("The managed Python environment was created without its expected interpreter.")

        _write_state(stage="narration_dependencies", progress=30, message="Downloading Kokoro and CPU inference dependencies")
        _run_command(
            [
                str(uv), "pip", "install", "--python", str(python_exe),
                "--index-url", "https://download.pytorch.org/whl/cpu",
                "--extra-index-url", "https://pypi.org/simple",
                "torch==2.14.1",
                f"kokoro=={KOKORO_VERSION}",
                "soundfile>=0.12,<1",
            ],
            managed_env, "Installing Kokoro, PyTorch CPU and English phonemization dependencies", 5400,
        )
        _run_command([str(uv), "pip", "check", "--python", str(python_exe)], managed_env, "Checking narration dependencies", 600)

        _write_state(stage="narration_test", progress=68, message="Checking the local narration engine and preparing its model")
        test_script = (
            "import numpy as np, soundfile as sf, tempfile; "
            "from pathlib import Path; "
            "from kokoro import KPipeline; "
            "from misaki import espeak; "
            "from types import SimpleNamespace; "
            "fallback=espeak.EspeakFallback(british=False); "
            "assert fallback(SimpleNamespace(text='Pixelscroll'))[0]; "
            "p=KPipeline(lang_code='a'); "
            "chunks=[np.asarray(a.detach().cpu().numpy() if hasattr(a, 'detach') else a, dtype=np.float32).reshape(-1) for _,_,a in p('Pixelscroll narration is ready.', voice='af_heart')]; "
            "assert chunks and sum(len(x) for x in chunks)>0; "
            "target=Path(tempfile.gettempdir(), 'pixelscroll-kokoro-check.wav'); "
            "sf.write(str(target), np.concatenate(chunks), 24000, subtype='PCM_16'); "
            "assert target.is_file() and target.stat().st_size>44; "
            "print('Kokoro model, American English voice and WAV output verified.')"
        )
        _run_command([str(python_exe), "-c", test_script], managed_env, "Verifying Kokoro model and English voice", 3600)

        # Unlike .is_file(), this catches a uv trampoline whose referenced base
        # interpreter is missing, inaccessible, or still points to an old path.
        _clear_audio_python_probe()
        healthy, detail = check_audio_python(python_exe, force=True)
        if not healthy:
            raise RuntimeError(
                "The narration environment could not launch from its installed location. "
                f"The previous environment was restored. Python says: {detail}"
            )
        ready_marker = venv_dir / ".pixelscroll-ready"
        ready_marker.write_text(json.dumps({"kokoro": KOKORO_VERSION, "python": PYTHON_VERSION, "verified_at": _utc_now()}), encoding="utf-8")

    _rebuild_audio_environment(build_at_final_path)
    try:
        Path(tempfile.gettempdir(), "pixelscroll-kokoro-check.wav").unlink(missing_ok=True)
    except OSError:
        pass
    return python_runtime_version


def _install_ffmpeg(runtime_root: Path, download_root: Path) -> tuple[str, str]:
    _write_state(stage="ffmpeg_metadata", progress=72, message="Checking the current FFmpeg release and checksum")
    version = _read_text(FFMPEG_VERSION_URL).strip()
    if not re.fullmatch(r"\d+(?:\.\d+){1,3}", version):
        raise RuntimeError("FFmpeg release metadata returned an unexpected version.")
    versioned_archive_url = f"https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-{version}-essentials_build.zip"
    versioned_checksum_url = versioned_archive_url + ".sha256"
    checksum_text = _read_text(versioned_checksum_url)
    match = re.search(r"\b([a-fA-F0-9]{64})\b", checksum_text)
    if not match:
        raise RuntimeError("FFmpeg checksum metadata could not be read.")
    expected = match.group(1).lower()

    archive = download_root / f"ffmpeg-{version}-essentials.zip"
    _write_state(stage="ffmpeg_download", progress=74, message=f"Downloading FFmpeg {version} Essentials")
    _download(versioned_archive_url, archive, 74, 88, f"FFmpeg {version}")
    if _sha256(archive).lower() != expected:
        raise RuntimeError("FFmpeg download checksum verification failed. The archive was not installed.")

    unpacked = download_root / "ffmpeg-unpacked"
    shutil.rmtree(unpacked, ignore_errors=True)
    _write_state(stage="ffmpeg_extract", progress=90, message="Verifying and unpacking FFmpeg")
    _extract_zip_safely(archive, unpacked)
    ffmpeg_matches = list(unpacked.rglob("ffmpeg.exe"))
    ffprobe_matches = list(unpacked.rglob("ffprobe.exe"))
    if len(ffmpeg_matches) != 1 or len(ffprobe_matches) != 1:
        raise RuntimeError("The FFmpeg archive is missing ffmpeg.exe or ffprobe.exe.")

    source_root = ffmpeg_matches[0].parent.parent
    target = runtime_root / "ffmpeg" / version
    target.parent.mkdir(parents=True, exist_ok=True)
    staging_target = target.parent / f".{version}.installing"
    shutil.rmtree(staging_target, ignore_errors=True)
    shutil.copytree(source_root, staging_target)
    if not (staging_target / "bin" / "ffmpeg.exe").is_file() or not (staging_target / "bin" / "ffprobe.exe").is_file():
        shutil.rmtree(staging_target, ignore_errors=True)
        raise RuntimeError("FFmpeg installation did not pass its executable checks.")
    _commit_directory(staging_target, target)
    _append_log(f"Installed FFmpeg {version} Essentials; archive SHA-256 verified.")
    return version, expected


def _install_worker() -> None:
    try:
        runtime_root = _runtime_root()
        data_root = get_data_root()
        download_root = runtime_root / "downloads"
        download_root.mkdir(parents=True, exist_ok=True)
        if not _is_windows_x64():
            raise RuntimeError("Automatic runtime setup currently supports Windows 10/11 x64 only.")
        _write_state(
            state="running", stage="starting", progress=1,
            message="Preparing local production tools…", error=None, logs=[],
        )
        env = dict(os.environ)
        env["UV_NO_MODIFY_PATH"] = "1"
        uv = _install_uv(runtime_root, download_root)
        _write_state(stage="uv", progress=9, message=f"Verified uv {UV_VERSION}")
        python_runtime_version = _install_python_and_audio(uv, runtime_root, data_root, env)
        ffmpeg_version, ffmpeg_archive_sha256 = _install_ffmpeg(runtime_root, download_root)

        # Persist the exact installed versions and verification values.
        manifest = {
            "app_version": APP_VERSION,
            "installed_at": _utc_now(),
            "uv_version": UV_VERSION,
            "python_version": python_runtime_version,
            "torch_version": "2.14.1+cpu",
            "kokoro_version": KOKORO_VERSION,
            "ffmpeg_version": ffmpeg_version,
            "webview2_version": get_webview2_version(),
            "uv_sha256": UV_SHA256,
            "ffmpeg_archive_sha256": ffmpeg_archive_sha256,
        }
        manifest_path = runtime_root / "runtime-manifest.json"
        temporary = manifest_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        temporary.replace(manifest_path)
        _write_state(state="installed", stage="complete", progress=100, message="Local production runtime is ready.", error=None)
        _append_log("All local production tools are installed and verified.", "success")
    except Exception as exc:
        _write_state(
            state="failed",
            stage="failed",
            message="Setup could not be completed. Review the error and retry.",
            error=str(exc)[:3000],
        )
        _append_log(str(exc), "error")


def start_runtime_install() -> dict[str, Any]:
    global _thread
    if not _is_windows_x64():
        raise HTTPException(status_code=501, detail="Automatic runtime setup currently supports Windows 10/11 x64 only.")
    from .jobs import any_running
    if any_running():
        raise HTTPException(status_code=409, detail="Finish or pause active production jobs before installing or repairing local tools.")
    with _lock:
        current = _read_state()
        if current.get("state") in {"running", "queued"} or (_thread and _thread.is_alive()):
            raise HTTPException(status_code=409, detail="Runtime setup is already running.")
        _write_state(
            state="running", stage="queued", progress=0,
            message="Setup queued…", error=None, logs=[],
        )
        _thread = threading.Thread(target=_install_worker, name="PixelscrollRuntimeSetup", daemon=True)
        _thread.start()
    return runtime_status()
