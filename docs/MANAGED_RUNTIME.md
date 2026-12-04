# Managed runtime and isolated narration

## Platform target

The first-run installer currently supports Windows 10/11 x64. The runtime is installed without administrator access inside the active Pixelscroll data root. The installed edition uses `%LOCALAPPDATA%\\Pixelscroll`; the portable edition uses `UserData` beside the application. The narration virtual environment is created in relocatable mode so the portable folder can move as a unit; this still requires Windows move-and-relaunch acceptance testing.

## Component layout

- `Runtime/uv/uv.exe`: pinned uv bootstrap utility.
- `Runtime/python/`: uv-managed CPython 3.11 distribution. uv is configured to use only its managed Python, not register it system-wide, and create a relocatable narration environment.
- `Runtime/audio-env/`: dedicated virtual environment containing Kokoro 0.9.4, PyTorch 2.14.1 (CPU), Misaki English G2P dependencies (including the packaged eSpeak NG loader), NumPy and SoundFile.
- `Runtime/ffmpeg/<version>/`: FFmpeg Essentials and FFprobe.
- `Runtime/uv-cache/`: package and interpreter download cache.
- `Models/HuggingFace/`: model and voice cache.
- `Runtime/runtime-state.json`: setup state, progress, last error and recent log messages.
- `Runtime/runtime-manifest.json`: exact detected Python patch version, CPU PyTorch/Kokoro versions, FFmpeg/WebView2 versions and archive verification values.

## Setup flow

Before opening the native window, the desktop launcher checks the Microsoft WebView2 Evergreen Runtime registry entries. If missing, it downloads the official Microsoft bootstrapper, verifies its Authenticode signature, and runs the signed installer silently for the current Windows user. Windows 11 normally already includes this runtime.

1. Download the pinned uv 0.13.8 Windows x64 archive from Astral's release host.
2. Verify its SHA-256 before extracting `uv.exe`.
3. Use uv to install managed CPython 3.11.
4. Create a separate `audio-env` virtual environment.
5. Install `kokoro==0.9.4`, `torch==2.14.1` and SoundFile, resolving PyTorch from the official CPU wheel index and other packages from PyPI. Kokoro's `misaki[en]` dependency brings the eSpeak NG loader and its local library/data into the narration environment.
6. Verify the bundled eSpeak English fallback, then run a short American English narration smoke test. This also warms the local Kokoro model/voice cache. Only then write the narration-ready marker.
7. Read the current FFmpeg release version and its matching archive SHA-256 from Gyan's build metadata.
8. Download the version-specific FFmpeg Essentials ZIP, verify SHA-256, extract safely, and verify both `ffmpeg.exe` and `ffprobe.exe`.
9. Write the runtime manifest and mark setup complete.

Setup state is persisted atomically. An interrupted setup is detected on the next app launch and can be retried. Narration and FFmpeg directories are prepared in staging folders and swapped into place only after verification; a previous working directory is restored if the final swap fails. Partial bootstrap/download components remain local and are safely replaced/repaired on retry.

## Audio worker isolation

When the managed audio environment is ready, the main Pixelscroll process launches `backend/worker/audio_worker.py` using the managed Python interpreter. The worker is bundled as a data file in the PyInstaller build.

The worker:
- Reads the project's own SQLite database and local project manifest/settings.
- Loads the relevant Kokoro English pipeline in the child process.
- Generates narration into a temporary WAV and atomically replaces the target file.
- Updates per-beat narration status and signature in the project database.
- Emits JSONL progress/log events for the parent job tracker.
- Checks a pause-request file between beats and stops at a safe checkpoint.
- Uses an OS file lock so only one local Kokoro inference worker runs at a time, including across separate project jobs.

If the managed runtime is absent, development builds retain the existing in-process implementation for tests and local development.

## Security and reliability

- uv and FFmpeg archives are SHA-256 verified before installation.
- ZIP extraction rejects absolute paths, parent traversal, drive-letter paths, symbolic links and oversized archives.
- Downloads are written to `.part` files and only renamed after completion.
- Runtime state and manifest files use write-then-replace updates.
- The main application does not need to add managed Python or FFmpeg to the user's global PATH.
- The first-run audio environment uses CPU-only PyTorch for predictable Windows compatibility. GPU acceleration is intentionally not part of this milestone.

## Validation boundary

The setup manager and status API are covered by automated tests, and the worker source is syntax-checked. This Linux build environment cannot validate the actual Windows downloads, managed Python installation, CPU PyTorch wheel resolution, model download, audio inference, WebView2 process launch or native Windows installer. Those remain mandatory acceptance tests on Windows 11.
