"""Non-Windows regression guards for 0.6.1 release packaging.

Windows Inno/PyInstaller execution still requires a Windows acceptance run.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.config import APP_VERSION

ROOT = Path(__file__).resolve().parents[2]


def _script(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_release_versions_are_consistent():
    assert APP_VERSION == "0.6.5"
    assert json.loads(_script("frontend/package.json"))["version"] == APP_VERSION
    assert f'#define AppVersion "{APP_VERSION}"' in _script("installer/pixelscroll.iss")


def test_installer_only_installs_desktop_and_preserves_user_data():
    iss = _script("installer/pixelscroll.iss")
    assert "[Run]" not in iss
    assert "Launch Pixelscroll" not in iss
    assert "[UninstallDelete]" not in iss
    assert "[InstallDelete]" not in iss
    assert r'Name: "{group}\Pixelscroll"' in iss
    assert r'{localappdata}\Programs\Pixelscroll' in iss


def test_portable_launcher_is_written_only_to_archive():
    package = _script("scripts/package_windows.ps1")
    helper = _script("scripts/build_portable.py")
    assert "build_portable.py" in package
    assert 'archive.writestr("Pixelscroll-Portable.bat", LAUNCHER)' in helper
    assert "PIXELSCROLL_PORTABLE=1" in helper
    assert "Compress-Archive" not in package
    assert "$PortableStage" not in package
    assert "os.replace(temporary, output)" in helper


def test_reuse_build_is_opt_in_and_checks_executable_version():
    package = _script("scripts/package_windows.ps1")
    assert "[switch]$ReuseBuild" in package
    assert "if (-not $ReuseBuild)" in package
    assert "VersionInfo.ProductVersion" in package
    assert "verify_windows_icon.py" in package


def test_release_build_checks_bundle_not_just_executable():
    build = _script("scripts/build_windows.ps1")
    for required in ("index.html", "build-info.json", "audio_worker.py", "storyteller.txt", "explainer.txt", "comic.txt"):
        assert required in build
    assert "ui_version -ne $UiVersion" in build
    assert "Remove-Item $FrontendDist -Recurse -Force" in build
    assert "UTF8Encoding" in build


def test_release_verification_has_integrity_guards():
    package = _script("scripts/package_windows.ps1")
    verify = _script("scripts/verify_release.ps1")
    assert "Get-FileHash" in package
    assert "Get-FileHash" in verify
    assert "-Algorithm SHA256" in package
    assert "ZipFile]::OpenRead" in verify
    assert "UserData|Projects|Runtime|Models|Logs" in verify
    assert "_internal/frontend/dist/build-info.json" in verify
    assert "Remove-Item -LiteralPath $Installer -Force" in package
    assert "verify_release.ps1" in package


def test_release_verify_does_not_reject_bundled_pythonnet_runtime():
    import re

    verify = _script("scripts/verify_release.ps1")
    patterns = re.findall(r"\$name -match '([^']+)'", verify)
    assert len(patterns) == 2

    protected_dirs, catalog_db = patterns
    required_assets = [
        "_internal/pythonnet/runtime/Python.Runtime.deps.json",
        "_internal/webview/lib/runtimes/win-x64/native/WebView2Loader.dll",
        "_internal/worker/audio_worker.py",
    ]
    forbidden_portable_data = [
        "UserData/project.sqlite",
        "Runtime/audio-env/Scripts/python.exe",
        "Projects/test-project/image.png",
        "Models/model.onnx",
        "Logs/log.txt",
        "UserData/catalog.sqlite",
    ]
    for name in required_assets:
        assert not re.search(protected_dirs, name, re.IGNORECASE), name
        assert not re.search(catalog_db, name, re.IGNORECASE), name
    for name in forbidden_portable_data:
        assert re.search(protected_dirs, name, re.IGNORECASE), name


def test_release_verification_normalizes_entry_when_opening_build_info():
    verify = _script("scripts/verify_release.ps1")
    # Windows Compress-Archive may store backslashes in ZIP entry names.
    # GetEntry with a fixed forward-slash path returns null in that case.
    assert "$zip.GetEntry('_internal/frontend/dist/build-info.json')" not in verify
    assert "$candidate.FullName.Replace('\\', '/') -eq '_internal/frontend/dist/build-info.json'" in verify
    assert 'if ($null -eq $buildInfoEntry)' in verify
    assert 'build-info.json has no ui_version' in verify
