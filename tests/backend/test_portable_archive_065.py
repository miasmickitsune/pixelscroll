"""Exercise actual portable archive creation and transient-lock recovery."""
import importlib.util
import json
from pathlib import Path
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("build_portable", ROOT / "scripts/build_portable.py")
portable = importlib.util.module_from_spec(spec)
spec.loader.exec_module(portable)


@pytest.fixture
def dist(tmp_path):
    folder = tmp_path / "dist"
    for name in portable.required_files("0.6.5") | {
        "_internal/webview/lib/pywebview-android.jar",
        "_internal/pythonnet/runtime/Python.Runtime.dll",
    }:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test data")
    (folder / "_internal/frontend/dist/build-info.json").write_text(
        json.dumps({"ui_version": "0.6.5"}), encoding="utf-8"
    )
    return folder


def test_archive_preserves_all_build_files_and_isolates_launcher(dist, tmp_path):
    output = tmp_path / "portable.zip"
    portable.build_portable(dist, output, "0.6.5")
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        for path in dist.rglob("*"):
            if path.is_file():
                assert archive.read(path.relative_to(dist).as_posix()) == path.read_bytes()
        assert b"PIXELSCROLL_PORTABLE=1" in archive.read("Pixelscroll-Portable.bat")
    assert not (dist / "Pixelscroll-Portable.bat").exists()
    assert not list(tmp_path.glob(".portable-*.zip.tmp"))


def test_transient_locked_jar_is_retried(dist, tmp_path, monkeypatch):
    output = tmp_path / "portable.zip"
    original = zipfile.ZipFile.write
    failures = []
    def write(self, filename, *args, **kwargs):
        if Path(filename).name == "pywebview-android.jar" and not failures:
            failures.append(filename)
            raise PermissionError("simulated Windows sharing violation")
        return original(self, filename, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, "write", write)
    portable.build_portable(dist, output, "0.6.5", delay=0)
    assert len(failures) == 1
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        assert "_internal/webview/lib/pywebview-android.jar" in archive.namelist()
    assert not list(tmp_path.glob(".portable-*.zip.tmp"))


def test_persistent_lock_preserves_previous_archive(dist, tmp_path, monkeypatch):
    output = tmp_path / "portable.zip"
    output.write_bytes(b"previous archive")
    def fail(*args, **kwargs):
        raise PermissionError("simulated persistent sharing violation")
    monkeypatch.setattr(zipfile.ZipFile, "write", fail)
    with pytest.raises(PermissionError):
        portable.build_portable(dist, output, "0.6.5", attempts=2, delay=0)
    assert output.read_bytes() == b"previous archive"
    assert not list(tmp_path.glob(".portable-*.zip.tmp"))


@pytest.mark.parametrize("problem", ["userdata", "wrong_version", "missing_file", "launcher"])
def test_reject_invalid_build(dist, tmp_path, problem):
    if problem == "userdata":
        (dist / "UserData").mkdir()
    elif problem == "wrong_version":
        (dist / "_internal/frontend/dist/build-info.json").write_text('{"ui_version":"0.6.4"}')
    elif problem == "missing_file":
        (dist / "Pixelscroll.exe").unlink()
    else:
        (dist / "Pixelscroll-Portable.bat").write_text("bad")
    output = tmp_path / "portable.zip"
    with pytest.raises(ValueError):
        portable.build_portable(dist, output, "0.6.5")
    assert not output.exists()
