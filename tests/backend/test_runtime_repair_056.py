"""Audio runtime failures that previously reached Kokoro only as uv trampoline errors."""
from pathlib import Path
from types import SimpleNamespace
import subprocess

import pytest

from app import runtime_manager
from app.pipelines import audio


def test_broken_uv_trampoline_is_detected(tmp_path, monkeypatch):
    python = tmp_path / 'audio-env' / 'Scripts' / 'python.exe'
    python.parent.mkdir(parents=True)
    python.write_bytes(b'uv-launcher')
    def mock_run(*args, **kwargs):
        assert args[0][0] == str(python)
        return SimpleNamespace(returncode=1, stdout='', stderr='error: uv trampoline failed to spawn Python child process\nCaused by: entity not found (os error 2)')
    monkeypatch.setattr(runtime_manager.subprocess, 'run', mock_run)
    ok, error = runtime_manager.check_audio_python(python, force=True)
    assert ok is False
    assert 'uv trampoline' in error


def test_missing_python_target_provides_diagnostic(tmp_path, monkeypatch):
    python = tmp_path / 'audio-env' / 'Scripts' / 'python.exe'
    def mock_run(*args, **kwargs):
        raise OSError(2, 'missing base Python target')
    monkeypatch.setattr(runtime_manager.subprocess, 'run', mock_run)
    ok, error = runtime_manager.check_audio_python(python, force=True)
    assert not ok
    assert 'missing base Python' in error


def test_valid_python_probe_requires_audio_env_prefix(tmp_path, monkeypatch):
    python = tmp_path / 'audio-env' / 'Scripts' / 'python.exe'
    def mock_run(*args, **kwargs):
        return SimpleNamespace(returncode=0, stdout='PIXELSCROLL_PYTHON_OK\n'+str(python.parent.parent)+'\n', stderr='')
    monkeypatch.setattr(runtime_manager.subprocess, 'run', mock_run)
    assert runtime_manager.check_audio_python(python, force=True) == (True, None)


def test_probe_rejects_wrong_python_environment(tmp_path, monkeypatch):
    python = tmp_path / 'audio-env' / 'Scripts' / 'python.exe'
    def mock_run(*args, **kwargs):
        return SimpleNamespace(returncode=0, stdout='PIXELSCROLL_PYTHON_OK\nC:\\OtherPython\n', stderr='')
    monkeypatch.setattr(runtime_manager.subprocess, 'run', mock_run)
    ok, error = runtime_manager.check_audio_python(python, force=True)
    assert not ok
    assert 'outside' in error


def test_runtime_status_marks_broken_narration_as_repair(tmp_path, monkeypatch):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path/'data'))
    exe = tmp_path/'data'/'Runtime'/'audio-env'/'Scripts'/'python.exe'
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b'launcher')
    (exe.parent.parent/'.pixelscroll-ready').write_text('ready')
    monkeypatch.setattr(runtime_manager, 'check_audio_python', lambda *args, **kwargs: (False, 'uv trampoline failed'))
    state = runtime_manager.runtime_status()
    assert state['state'] == 'needs_repair'
    assert not state['installed']
    assert not state['components']['narration']['installed']
    assert 'Repair' in state['message']
    assert 'uv trampoline' in state['error']


def test_narration_refuses_broken_interpreter_with_repair_instructions(tmp_path, monkeypatch):
    monkeypatch.setattr(audio, 'get_audio_python_path', lambda: tmp_path/'audio-env'/'Scripts'/'python.exe')
    monkeypatch.setattr(audio, 'check_audio_python', lambda *a, **kw: (False, 'uv trampoline failed'))
    with pytest.raises(RuntimeError, match='Repair local tools'):
        audio.generate_project_audio('unused-project', None)


def test_commit_restores_original_directory_after_postmove_validation_fails(tmp_path):
    target = tmp_path/'audio-env'
    staging = tmp_path/'.audio-env.installing'
    target.mkdir()
    (target/'marker').write_text('old')
    staging.mkdir()
    (staging/'marker').write_text('new')
    with pytest.raises(RuntimeError, match='invalid interpreter'):
        runtime_manager._commit_directory(staging,target,verify=lambda path: (_ for _ in ()).throw(RuntimeError('invalid interpreter')))
    assert (target/'marker').read_text() == 'old'
    assert not staging.exists()
    assert not (tmp_path/'.audio-env.previous').exists()


def test_in_place_audio_repair_restores_old_runtime_if_build_fails(tmp_path, monkeypatch):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'data'))
    target = tmp_path / 'data' / 'Runtime' / 'audio-env'
    target.mkdir(parents=True)
    (target / 'keep.txt').write_text('working-old-env')

    def failed_build(path):
        assert path == target
        assert not (path / 'keep.txt').exists()
        path.mkdir()
        (path / 'partial.txt').write_text('incomplete-env')
        raise RuntimeError('simulated setup failure')

    with pytest.raises(RuntimeError, match='simulated setup failure'):
        runtime_manager._rebuild_audio_environment(failed_build)
    assert (target / 'keep.txt').read_text() == 'working-old-env'
    assert not (target / 'partial.txt').exists()
    assert not (target.parent / '.audio-env.previous').exists()


def test_in_place_audio_repair_builds_at_final_path(tmp_path, monkeypatch):
    monkeypatch.setenv('PIXELSCROLL_DATA_DIR', str(tmp_path / 'data'))
    target = tmp_path / 'data' / 'Runtime' / 'audio-env'
    target.mkdir(parents=True)
    (target / 'keep.txt').write_text('old-runtime')

    def valid_build(path):
        assert path == target
        path.mkdir()
        (path / '.pixelscroll-ready').write_text('valid-new-runtime')

    runtime_manager._rebuild_audio_environment(valid_build)
    assert (target / '.pixelscroll-ready').read_text() == 'valid-new-runtime'
    assert not (target / 'keep.txt').exists()
    assert not (target.parent / '.audio-env.previous').exists()
