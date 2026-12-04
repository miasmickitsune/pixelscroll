"""Branding and Windows metadata regression guards for personal build 0.6.4."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image

from app.config import APP_VERSION

ROOT = Path(__file__).resolve().parents[2]
BRAND = ROOT / 'assets' / 'branding'


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding='utf-8')


def test_branded_versions_are_aligned():
    assert APP_VERSION == '0.6.4'
    assert json.loads(source('frontend/package.json'))['version'] == APP_VERSION
    assert f'#define AppVersion "{APP_VERSION}"' in source('installer/pixelscroll.iss')


def test_windows_icon_has_all_required_sizes():
    with Image.open(BRAND / 'pixelscroll.ico') as icon:
        sizes = icon.info.get('sizes', set())
        for size in (16, 24, 32, 48, 64, 128, 256):
            assert (size, size) in sizes
    # Every icon image must be a DIB/BMP resource, not PNG-compressed data.
    import struct
    raw = (BRAND / 'pixelscroll.ico').read_bytes()
    count = struct.unpack_from('<H', raw, 4)[0]
    for index in range(count):
        _, _, _, _, _, _, byte_count, offset = struct.unpack_from('<BBBBHHII', raw, 6 + index * 16)
        assert raw[offset:offset + 4] == b'\x28\x00\x00\x00'
        assert byte_count > 40
    assert (BRAND / 'pixelscroll-0.6.4.ico').read_bytes() == raw
    with Image.open(BRAND / 'pixelscroll-app-icon-1024.png') as icon:
        assert icon.size == (1024, 1024)
        assert icon.mode == 'RGBA'


def test_installer_uses_branded_icon_without_reenabling_bad_launch_now():
    config = source('installer/pixelscroll.iss')
    assert r'SetupIconFile=..\assets\branding\pixelscroll.ico' in config
    assert r'IconFilename: "{app}\_internal\branding\pixelscroll-0.6.4.ico"' in config
    assert r'UninstallDisplayIcon={app}\_internal\branding\pixelscroll-0.6.4.ico' in config
    assert r'WizardImageFile=..\assets\branding\installer-wizard.bmp' in config
    assert r'WizardSmallImageFile=..\assets\branding\installer-small.bmp' in config
    assert 'IconFilename:' in config
    assert 'Flags: unchecked' not in config
    assert '[Run]' not in config
    assert '[UninstallDelete]' not in config
    with Image.open(BRAND / 'installer-wizard.bmp') as img:
        assert img.size == (164, 314)
    with Image.open(BRAND / 'installer-small.bmp') as img:
        assert img.size == (55, 58)


def test_windows_build_embeds_icon_and_version_info():
    ps = source('scripts/build_windows.ps1')
    for key in ('--icon $BrandIcon', '--version-file $VersionFile', '--add-data $IconData', 'verify_windows_icon.py', 'favicon.ico', 'pixelscroll-mark.svg'):
        assert key in ps
    from importlib.util import spec_from_file_location, module_from_spec
    spec = spec_from_file_location('version_resource_generator', ROOT / 'scripts' / 'generate_version_info.py')
    module = module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    for version in ('0.6.4', '1.3.8'):
        resource = module.generate(version)
        assert 'VSVersionInfo(' in resource
        assert f"StringStruct('FileVersion', '{version}.0')" in resource
        assert f"StringStruct('ProductVersion', '{version}.0')" in resource
        assert 'Pixelscroll.exe' in resource
    try:
        module.generate('2.1')
    except ValueError:
        pass
    else:
        raise AssertionError('Malformed version strings must fail')


def test_frontend_and_portable_artifacts_include_brand():
    html = source('frontend/index.html')
    ui = source('frontend/src/App.tsx')
    for name in ('favicon.ico', 'pixelscroll-mark.svg', 'icon-192.png'):
        assert name in html
        assert (ROOT / 'frontend' / 'public' / name).is_file()
    assert 'PixelscrollMark' in ui
    assert 'src="/pixelscroll-mark.svg"' not in ui
    desktop = source('backend/desktop.py')
    assert '_set_windows_app_user_model_id()' in desktop
    assert 'SetCurrentProcessExplicitAppUserModelID' in desktop
    assert 'window.events.shown' in desktop
    assert '0x0080' in desktop and '_apply_windows_window_icon' in desktop
    icon_verifier = source('scripts/verify_windows_icon.py')
    assert 'RT_GROUP_ICON' in icon_verifier and 'RT_ICON' in icon_verifier
    verify = source('scripts/verify_release.ps1')
    assert '_internal/frontend/dist/favicon.ico' in verify
    assert '_internal/frontend/dist/pixelscroll-mark.svg' in verify
    assert '_internal/branding/pixelscroll-$Version.ico' in verify
    # Verified 0.6.1 hotfix must be retained, including Windows ZIP slash handling.
    assert "$candidate.FullName.Replace('\\', '/')" in verify
    assert '^(UserData|Projects|Runtime|Models|Logs)/' in verify
    assert "$zip.GetEntry('_internal/frontend/dist/build-info.json')" not in verify



def test_windows_build_restores_missing_svg_mark_before_pyinstaller():
    ps = source('scripts/build_windows.ps1')
    assert "$BrandMarkSource = Join-Path $Root 'assets\\branding\\pixelscroll-mark.svg'" in ps
    assert "$BrandMarkTarget = Join-Path $FrontendDist 'pixelscroll-mark.svg'" in ps
    assert 'Copy-Item -LiteralPath $BrandMarkSource -Destination $BrandMarkTarget -Force' in ps
    assert 'Restored Pixelscroll SVG mark into the frontend bundle.' in ps
    assert "'_internal\\frontend\\dist\\pixelscroll-mark.svg'" in ps
