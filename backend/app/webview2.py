from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

WEBVIEW2_CLIENT_GUID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_BOOTSTRAPPER_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
MAX_BOOTSTRAPPER_BYTES = 20 * 1024 * 1024


def _valid_version(value: object) -> str | None:
    text = str(value or "").strip()
    parts = text.split(".")
    if len(parts) != 4:
        return None
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return None
    if any(number < 0 for number in numbers) or not any(numbers):
        return None
    return text


def get_webview2_version() -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg
    except ImportError:
        return None

    locations = (
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_CLIENT_GUID}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_CLIENT_GUID}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_CLIENT_GUID}"),
    )
    for hive, key_path in locations:
        try:
            with winreg.OpenKey(hive, key_path) as key:
                value, _kind = winreg.QueryValueEx(key, "pv")
            version = _valid_version(value)
            if version:
                return version
        except OSError:
            continue
    return None


def _download_bootstrapper(destination: Path) -> None:
    request = urllib.request.Request(
        WEBVIEW2_BOOTSTRAPPER_URL,
        headers={"User-Agent": "Pixelscroll-WebView2-Setup"},
    )
    temporary = destination.with_suffix(".part")
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=45) as response, temporary.open("wb") as output:
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_BOOTSTRAPPER_BYTES:
                    raise RuntimeError("The WebView2 bootstrapper exceeded the expected download size.")
                output.write(chunk)
        if total < 100 * 1024:
            raise RuntimeError("The WebView2 bootstrapper download appears incomplete.")
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _verify_microsoft_signature(executable: Path) -> None:
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        raise RuntimeError("PowerShell is required to verify the Microsoft WebView2 installer signature.")
    env = dict(os.environ)
    env["PIXELSCROLL_WEBVIEW2_INSTALLER"] = str(executable)
    script = (
        "$sig = Get-AuthenticodeSignature -LiteralPath $env:PIXELSCROLL_WEBVIEW2_INSTALLER; "
        "if ($sig.Status -ne 'Valid') { exit 21 }; "
        "if ($sig.SignerCertificate.Subject -notmatch 'Microsoft Corporation') { exit 22 }; "
        "exit 0"
    )
    result = subprocess.run(
        [powershell, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        raise RuntimeError("The WebView2 bootstrapper did not pass Microsoft's Authenticode signature check.")


def ensure_webview2_runtime() -> str:
    """Install the Microsoft Evergreen WebView2 Runtime per-user if it is missing."""
    existing = get_webview2_version()
    if existing:
        return existing
    if sys.platform != "win32":
        raise RuntimeError("Microsoft WebView2 runtime installation is available only on Windows.")
    bootstrapper = Path(tempfile.gettempdir()) / "Pixelscroll-WebView2-Setup.exe"
    try:
        _download_bootstrapper(bootstrapper)
        _verify_microsoft_signature(bootstrapper)
        result = subprocess.run(
            [str(bootstrapper), "/silent", "/install"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=900,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode not in (0, 3010):
            detail = (result.stderr or result.stdout or "No installer diagnostic output")[-1200:]
            raise RuntimeError(f"Microsoft WebView2 installation failed.\n{detail}")
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Microsoft WebView2 installation timed out. Restart Pixelscroll and try again.") from exc
    finally:
        bootstrapper.unlink(missing_ok=True)

    deadline = time.monotonic() + 45
    installed = get_webview2_version()
    while not installed and time.monotonic() < deadline:
        time.sleep(1.5)
        installed = get_webview2_version()
    if not installed:
        raise RuntimeError("The WebView2 installer finished, but the runtime was not detected.")
    return installed
