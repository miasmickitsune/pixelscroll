"""Release 0.5.8 regression checks for Inno's first launch and runtime probing."""
from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

from fastapi.testclient import TestClient

import desktop
from app.main import app
from app import runtime_manager


class JsonResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return b'{}'


def test_first_launch_preflight_does_not_gate_on_runtime_inventory(monkeypatch):
    visited = []

    def fake_urlopen(url, timeout):
        visited.append(url)
        if url.endswith('/api/system/runtime'):
            raise HTTPError(url, 500, 'untrusted mount point', None, io.BytesIO(b''))
        return JsonResponse()

    monkeypatch.setattr(desktop.urllib.request, 'urlopen', fake_urlopen)
    ready, error = desktop._wait_for_api_ready(timeout=1)
    assert (ready, error) == (True, '')
    assert any('/api/projects' in url for url in visited)
    assert not any('/api/system/runtime' in url for url in visited)


def test_preflight_still_requires_working_project_library(monkeypatch):
    def fake_urlopen(url, timeout):
        if url.endswith('/api/projects'):
            raise HTTPError(url, 500, 'library unavailable', None, io.BytesIO(b''))
        return JsonResponse()

    monkeypatch.setattr(desktop.urllib.request, 'urlopen', fake_urlopen)
    ready, error = desktop._wait_for_api_ready(timeout=0)
    assert not ready
    assert '500' in error


def test_runtime_inventory_survives_inaccessible_uv_and_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'data'))
    rt = tmp_path / 'data' / 'Runtime'
    (rt / 'uv').mkdir(parents=True)
    (rt / 'uv' / 'uv.exe').write_bytes(b'fake')
    (rt / 'ffmpeg').mkdir(parents=True)
    original_is_file = Path.is_file
    original_scandir = runtime_manager.os.scandir

    def guarded_is_file(path):
        if path.name == 'uv.exe':
            raise OSError(448, 'untrusted mount point')
        return original_is_file(path)

    def guarded_scandir(path):
        if str(path) == str(rt / 'ffmpeg'):
            raise OSError(448, 'untrusted mount point')
        return original_scandir(path)

    monkeypatch.setattr(Path, 'is_file', guarded_is_file)
    monkeypatch.setattr(runtime_manager.os, 'scandir', guarded_scandir)
    with TestClient(app) as client:
        response = client.get('/api/system/runtime')
    assert response.status_code == 200
    assert response.json()['components']['uv']['installed'] is False
    assert response.json()['components']['ffmpeg']['installed'] is False


def test_runtime_status_state_file_stat_error_is_soft(tmp_path, monkeypatch):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'data'))
    original_is_file = Path.is_file

    def inaccessible_state(path):
        if path.name == 'runtime-state.json':
            raise OSError(448, 'untrusted mount point')
        return original_is_file(path)

    monkeypatch.setattr(Path, 'is_file', inaccessible_state)
    status = runtime_manager.runtime_status()
    assert status['components']['narration']['installed'] is False
    assert status['state'] == 'not_installed'


def test_transient_uv_trampoline_probe_retries_once_and_recovers(tmp_path, monkeypatch):
    python = tmp_path / 'audio-env' / 'Scripts' / 'python.exe'
    failures = []

    def fake_run(*_args, **_kwargs):
        failures.append(1)
        if len(failures) == 1:
            return SimpleNamespace(returncode=1, stdout='', stderr='uv trampoline failed to spawn Python child process')
        return SimpleNamespace(returncode=0, stdout='PIXELSCROLL_PYTHON_OK\n' + str(python.parent.parent) + '\n', stderr='')

    monkeypatch.setattr(runtime_manager.subprocess, 'run', fake_run)
    monkeypatch.setattr(runtime_manager.time, 'sleep', lambda *_: None)
    assert runtime_manager.check_audio_python(python, force=True) == (True, None)
    assert len(failures) == 2


def test_unrelated_launcher_failure_is_not_retried(tmp_path, monkeypatch):
    python = tmp_path / 'audio-env' / 'Scripts' / 'python.exe'
    attempts = []

    def fake_run(*_args, **_kwargs):
        attempts.append(1)
        return SimpleNamespace(returncode=1, stdout='', stderr='bad module import')

    monkeypatch.setattr(runtime_manager.subprocess, 'run', fake_run)
    ok, error = runtime_manager.check_audio_python(python, force=True)
    assert ok is False
    assert 'bad module import' in error
    assert len(attempts) == 1


def test_installer_does_not_auto_launch_app():
    # The user explicitly chose to remove the unreliable Inno "Launch now" option.
    iss = (Path(__file__).resolve().parents[2] / 'installer' / 'pixelscroll.iss').read_text(encoding='utf-8')
    assert 'Description: "Launch Pixelscroll"' not in iss
    assert '--from-installer' not in iss
    assert 'Name: "{group}\\Pixelscroll"' in iss
