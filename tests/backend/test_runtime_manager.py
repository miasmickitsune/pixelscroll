from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import jobs, runtime_manager
from app.config import get_ffmpeg_executable, get_ffprobe_executable
from app.main import app
from app.webview2 import _valid_version, get_webview2_version


def test_webview2_version_parser_rejects_empty_or_zero_versions():
    assert _valid_version("145.0.3800.1") == "145.0.3800.1"
    assert _valid_version("0.0.0.0") is None
    assert _valid_version("not-a-version") is None


def test_webview2_detection_is_not_required_outside_windows(monkeypatch):
    monkeypatch.setattr("app.webview2.sys.platform", "linux")
    assert get_webview2_version() is None


def test_runtime_status_reports_missing_components(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    status = runtime_manager.runtime_status()
    assert status["state"] == "not_installed"
    assert status["installed"] is False
    assert status["components"]["uv"]["installed"] is False
    assert status["components"]["python"]["installed"] is False
    assert status["components"]["narration"]["installed"] is False
    assert status["components"]["ffmpeg"]["installed"] is False


def test_runtime_status_recovers_partial_or_malformed_state(tmp_path: Path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(data))
    runtime = data / "Runtime"
    runtime.mkdir(parents=True)
    (runtime / "runtime-state.json").write_text(
        '{"state":"failed","progress":"not-a-number","logs":"corrupt"}',
        encoding="utf-8",
    )
    status = runtime_manager.runtime_status()
    assert status["state"] == "failed"
    assert status["progress"] == 0
    assert status["logs"] == []
    assert status["components"]["uv"]["installed"] is False


def test_runtime_status_requires_narration_ready_marker(tmp_path: Path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(data))
    runtime = data / "Runtime"
    (runtime / "uv").mkdir(parents=True)
    (runtime / "uv" / "uv.exe").write_bytes(b"uv")
    managed_python = runtime / "python" / "cpython-3.11.14-windows-x86_64-none" / "python.exe"
    managed_python.parent.mkdir(parents=True)
    managed_python.write_bytes(b"python")
    python = runtime / "audio-env" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    python.write_bytes(b"audio-python")
    ffmpeg_bin = runtime / "ffmpeg" / "9.0.2" / "bin"
    ffmpeg_bin.mkdir(parents=True)
    (ffmpeg_bin / "ffmpeg.exe").write_bytes(b"ffmpeg")
    (ffmpeg_bin / "ffprobe.exe").write_bytes(b"ffprobe")

    status = runtime_manager.runtime_status()
    assert status["components"]["python"]["installed"] is True
    assert status["components"]["narration"]["installed"] is False
    assert status["installed"] is False

    (python.parent.parent / ".pixelscroll-ready").write_text("ready", encoding="utf-8")
    monkeypatch.setattr(runtime_manager, "check_audio_python", lambda path, **kwargs: (True, None))
    status = runtime_manager.runtime_status()
    assert status["components"]["narration"]["installed"] is True
    assert status["installed"] is True


def test_managed_ffmpeg_paths_are_preferred(tmp_path: Path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(data))
    bin_dir = data / "Runtime" / "ffmpeg" / "9.0.2" / "bin"
    bin_dir.mkdir(parents=True)
    ffmpeg = bin_dir / "ffmpeg.exe"
    ffprobe = bin_dir / "ffprobe.exe"
    ffmpeg.write_bytes(b"ffmpeg")
    ffprobe.write_bytes(b"ffprobe")
    assert get_ffmpeg_executable() == str(ffmpeg)
    assert get_ffprobe_executable() == str(ffprobe)


def test_managed_ffmpeg_ignores_incomplete_staging_folders(tmp_path: Path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(data))
    good = data / "Runtime" / "ffmpeg" / "9.0.2" / "bin"
    good.mkdir(parents=True)
    (good / "ffmpeg.exe").write_bytes(b"good-ffmpeg")
    (good / "ffprobe.exe").write_bytes(b"good-ffprobe")
    partial = data / "Runtime" / "ffmpeg" / ".10.0.0.installing" / "bin"
    partial.mkdir(parents=True)
    (partial / "ffmpeg.exe").write_bytes(b"partial-ffmpeg")
    (partial / "ffprobe.exe").write_bytes(b"partial-ffprobe")
    assert get_ffmpeg_executable() == str(good / "ffmpeg.exe")


def test_runtime_installer_is_explicitly_windows_x64_only(monkeypatch):
    monkeypatch.setattr(runtime_manager.sys, "platform", "linux")
    with pytest.raises(HTTPException) as error:
        runtime_manager.start_runtime_install()
    assert error.value.status_code == 501


def test_runtime_repair_is_blocked_while_a_production_job_is_active(monkeypatch):
    monkeypatch.setattr(runtime_manager, "_is_windows_x64", lambda: True)
    monkeypatch.setattr(jobs, "any_running", lambda: True)
    with pytest.raises(HTTPException) as error:
        runtime_manager.start_runtime_install()
    assert error.value.status_code == 409


def test_managed_directory_commit_preserves_previous_runtime_on_swap_failure(tmp_path: Path, monkeypatch):
    target = tmp_path / "audio-env"
    staging = tmp_path / ".audio-env.installing"
    target.mkdir()
    (target / "version.txt").write_text("working", encoding="utf-8")
    staging.mkdir()
    (staging / "version.txt").write_text("new", encoding="utf-8")

    original_replace = Path.replace

    def fail_staging_replace(self, destination):
        if self == staging:
            raise OSError("simulated rename failure")
        return original_replace(self, destination)

    monkeypatch.setattr(Path, "replace", fail_staging_replace)
    with pytest.raises(OSError):
        runtime_manager._commit_directory(staging, target)

    assert (target / "version.txt").read_text(encoding="utf-8") == "working"
    assert (staging / "version.txt").read_text(encoding="utf-8") == "new"


def test_managed_directory_commit_replaces_previous_runtime(tmp_path: Path):
    target = tmp_path / "ffmpeg"
    staging = tmp_path / ".ffmpeg.installing"
    target.mkdir()
    (target / "version.txt").write_text("old", encoding="utf-8")
    staging.mkdir()
    (staging / "version.txt").write_text("new", encoding="utf-8")

    runtime_manager._commit_directory(staging, target)

    assert (target / "version.txt").read_text(encoding="utf-8") == "new"
    assert not staging.exists()
    assert not (tmp_path / ".ffmpeg.previous").exists()


def test_runtime_archive_path_validation_rejects_traversal():
    with pytest.raises(RuntimeError):
        runtime_manager._safe_zip_member("../outside.txt")
    with pytest.raises(RuntimeError):
        runtime_manager._safe_zip_member("C:/outside.txt")


def test_runtime_zip_extraction_rejects_path_traversal(tmp_path: Path):
    archive_path = tmp_path / "malicious.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../outside.txt", "unsafe")
    with pytest.raises(RuntimeError):
        runtime_manager._extract_zip_safely(archive_path, tmp_path / "extracted")
    assert not (tmp_path / "outside.txt").exists()


def test_runtime_status_api_returns_component_inventory(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PIXELSCROLL_DATA_DIR", str(tmp_path / "data"))
    with TestClient(app) as client:
        response = client.get("/api/system/runtime")
    assert response.status_code == 200
    payload = response.json()
    assert payload["installed"] is False
    assert {"uv", "python", "narration", "ffmpeg"} <= set(payload["components"])
