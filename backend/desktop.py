from __future__ import annotations

import logging
import json
import ctypes
from ctypes import wintypes
import urllib.error
import urllib.request
import os
import socket
import sys
import threading
import time
import traceback
from pathlib import Path

import uvicorn
from uvicorn import Config, Server

from app.config import APP_VERSION, get_log_root
from app.jobs import any_running
from app.webview2 import ensure_webview2_runtime, get_webview2_version
from app.main import app

HOST = "127.0.0.1"
PORT = int(os.environ.get("PIXELSCROLL_PORT", "8000"))
_WINDOW_ICON_HANDLES: list[int] = []


def _brand_icon_path() -> Path:
    """Find the versioned Windows icon in a frozen bundle or source checkout."""
    if getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        return bundle_root / "branding" / f"pixelscroll-{APP_VERSION}.ico"
    return Path(__file__).resolve().parents[1] / "assets" / "branding" / f"pixelscroll-{APP_VERSION}.ico"


def _set_windows_app_user_model_id() -> None:
    """Give Windows a stable app identity for taskbar grouping and icon lookup."""
    if sys.platform != "win32":
        return
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        set_id = shell32.SetCurrentProcessExplicitAppUserModelID
        set_id.argtypes = [wintypes.LPCWSTR]
        set_id.restype = ctypes.c_long
        result = set_id("Pixelscroll.Desktop")
        if result != 0:
            raise OSError(result, "SetCurrentProcessExplicitAppUserModelID failed")
    except Exception:
        logging.exception("Could not set the Windows AppUserModelID")


def _apply_windows_window_icon(window) -> None:
    """Set the actual WinForms/WebView window icon, not just the EXE resource."""
    if sys.platform != "win32":
        return
    icon_path = _brand_icon_path()
    if not icon_path.is_file():
        logging.error("Bundled Windows icon is missing: %s", icon_path)
        return
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        hwnd = int(window.native.Handle.ToInt64())
        image_icon = 1
        lr_loadfromfile = 0x0010
        get_metric = user32.GetSystemMetrics
        get_metric.argtypes = [ctypes.c_int]
        get_metric.restype = ctypes.c_int
        big_size = (max(16, get_metric(11)), max(16, get_metric(12)))
        small_size = (max(16, get_metric(49)), max(16, get_metric(50)))

        def load_icon(size: tuple[int, int]) -> int:
            loaded = user32.LoadImageW(None, str(icon_path), image_icon, size[0], size[1], lr_loadfromfile)
            if not loaded:
                raise ctypes.WinError(ctypes.get_last_error())
            return int(loaded)

        big_handle = load_icon(big_size)
        small_handle = load_icon(small_size)
        wm_seticon = 0x0080
        icon_small, icon_big = 0, 1
        user32.SendMessageW(hwnd, wm_seticon, icon_small, small_handle)
        user32.SendMessageW(hwnd, wm_seticon, icon_big, big_handle)
        # Also set the window-class icons so Explorer/taskbar queries get the
        # same identity if they do not use WM_GETICON for this host window.
        set_class_icon = getattr(user32, "SetClassLongPtrW", None)
        if set_class_icon is not None:
            set_class_icon.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            set_class_icon.restype = ctypes.c_ssize_t
            set_class_icon(hwnd, -14, big_handle)  # GCLP_HICON
            set_class_icon(hwnd, -34, small_handle)  # GCLP_HICONSM
        # Keep both HICON handles alive for the lifetime of the window.
        _WINDOW_ICON_HANDLES.extend((small_handle, big_handle))
        logging.info("Applied Pixelscroll native window icons from %s", icon_path)
    except Exception:
        logging.exception("Could not apply the native Windows window icon")


def _show_message(title: str, message: str) -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
            return
        except Exception:
            pass
    print(f"{title}: {message}", file=sys.stderr)


def _port_is_available() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex((HOST, PORT)) != 0



def _wait_for_api_ready(timeout: float = 12.0, interval: float = 0.4) -> tuple[bool, str]:
    """Ensure the endpoints used on the first UI frame respond successfully.

    ``server.started`` alone does not guarantee the project library is ready.
    The optional runtime inventory endpoint must never be a hard startup gate:
    Windows can temporarily deny uv-managed junctions during installer launch.
    This check never mutates user data and permits brief transient failures.
    """
    # The project library and API health are required for the first window.
    # Runtime inventory is NOT: probing a uv/Python junction can briefly fail
    # when an installer launches the app on Windows. It must never prevent an
    # otherwise healthy project library from opening.
    required_paths = ("/api/health", "/api/projects")
    deadline = time.monotonic() + timeout
    last_error = ""
    while True:
        try:
            for path in required_paths:
                with urllib.request.urlopen(f"http://{HOST}:{PORT}{path}", timeout=3) as response:
                    if response.status != 200:
                        raise RuntimeError(f"{path} returned HTTP {response.status}")
                    json.loads(response.read())
            if last_error:
                logging.warning("Desktop API recovered after a transient startup error: %s", last_error)
            return True, ""
        except (OSError, ValueError, RuntimeError) as exc:
            last_error = str(exc)
            if time.monotonic() >= deadline:
                return False, last_error
            time.sleep(min(interval, max(0.0, deadline - time.monotonic())))


def main() -> None:
    log_path = get_log_root() / "pixelscroll.log"
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    _set_windows_app_user_model_id()
    launch_source = "inno-postinstall" if "--from-installer" in sys.argv else "shortcut-or-direct"
    logging.info("Desktop startup: version=%s source=%s pid=%s exe=%s", APP_VERSION, launch_source, os.getpid(), sys.executable)

    if not _port_is_available():
        _show_message("Pixelscroll is already running", f"Port {PORT} is already in use. Close the other instance and try again.")
        return

    if sys.platform == "win32" and not get_webview2_version():
        _show_message(
            "Pixelscroll first-run setup",
            "Microsoft Edge WebView2 is required for the desktop window. Pixelscroll will now download and install the official Microsoft runtime for this Windows user.",
        )
        try:
            version = ensure_webview2_runtime()
            logging.info("Microsoft WebView2 Runtime ready: %s", version)
        except Exception as exc:
            logging.exception("Microsoft WebView2 Runtime setup failed")
            _show_message(
                "WebView2 setup failed",
                "Pixelscroll could not install Microsoft Edge WebView2. Install the Evergreen WebView2 Runtime from Microsoft, then reopen Pixelscroll:\n"
                "https://developer.microsoft.com/microsoft-edge/webview2/\n\n"
                + str(exc)[:1200],
            )
            return

    try:
        import webview
    except ImportError:
        _show_message("Desktop runtime missing", "PyWebView is not installed. Run the packaged installer or install backend requirements.")
        return

    config = Config(app, host=HOST, port=PORT, log_level="warning", access_log=False)
    server = Server(config)
    server_thread = threading.Thread(target=server.run, name="PixelscrollAPI", daemon=True)
    server_thread.start()

    deadline = time.time() + 30
    while time.time() < deadline and not server.started:
        if not server_thread.is_alive():
            _show_message("Pixelscroll failed to start", f"See the application log: {log_path}")
            return
        time.sleep(0.1)

    if not server.started:
        server.should_exit = True
        _show_message("Pixelscroll startup timed out", f"See the application log: {log_path}")
        return

    ready, reason = _wait_for_api_ready()
    if not ready:
        logging.error("Desktop preflight failed after startup: %s", reason)
        server.should_exit = True
        server_thread.join(timeout=10)
        _show_message(
            "Pixelscroll could not open its library",
            "The local service started, but a required endpoint failed: " + reason[:300]
            + "\n\nPlease reopen Pixelscroll. If this repeats, share the application log at:\n" + str(log_path),
        )
        return
    logging.info("Desktop API preflight succeeded; opening window")

    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
        window = webview.create_window(
            "Pixelscroll",
            f"http://{HOST}:{PORT}/?version={APP_VERSION}",
            width=1440,
            height=940,
            min_size=(1040, 700),
            background_color="#11141C",
        )

        def on_closing():
            if not any_running():
                return True
            if sys.platform == "win32":
                try:
                    import ctypes
                    result = ctypes.windll.user32.MessageBoxW(
                        0,
                        "A production job is still running. Close Pixelscroll anyway? The job will stop and can be rerun later using cached work.",
                        "Production in progress",
                        0x00000004 | 0x00000030 | 0x00000100,
                    )
                    return result == 6  # IDYES
                except Exception:
                    logging.exception("Could not show the close confirmation dialog")
            return True

        # pywebview uses a native WinForms window on Windows. Set its titlebar
        # and taskbar HICON explicitly; the bundled executable icon alone is
        # not enough on every Windows/WebView configuration.
        if sys.platform == "win32":
            window.events.shown += lambda *_: _apply_windows_window_icon(window)
        window.events.closing += on_closing
        webview.start(debug=False)
    except Exception:
        logging.exception("Desktop window failed")
        _show_message("Pixelscroll desktop error", f"The desktop window could not be opened. See: {log_path}\n\n{traceback.format_exc()[-1200:]}")
    finally:
        server.should_exit = True
        server_thread.join(timeout=10)


if __name__ == "__main__":
    main()
