# Technical validation log — Pixelscroll 0.5.1

## Current environment

This validation log also covers the 0.5.1 interface and packaging refinement.

The current build container is Linux x86_64 with Python 3.13, Node.js 22 and FFmpeg 7.1.5. It is not a Windows 11 test machine. npm dependency installation timed out in this session, and the Kokoro package/model is not installed in the container.

## Backend and media checks

**Backend suite:** 40 tests passed in the current Linux environment.

| Check | Status | Notes |
|---|---|---|
| Managed runtime state and API | Pass | Missing/partial component reporting, Windows-only install guard and setup status route tested |
| Isolated audio worker | Pass | Synthetic Kokoro stub generated a WAV, updated SQLite state and honoured a pause request |
| Managed FFmpeg resolution | Pass | Local verified FFmpeg pair is preferred over PATH |
| Runtime archive safety | Pass | Path traversal rejected by ZIP validation |
| Managed directory replacement | Pass | Staged runtime swap and rollback preserve the previous working directory |
| WebView2 detection | Pass | Evergreen Runtime version parsing and non-Windows guard tested; signed installer requires Windows validation |
| Legacy project import | Pass | Synthetic old-format ZIP imported; ID remapping, grouped beats, reference sheet, active image version, compatible narration, style, export and captions checked |
| FastAPI app import | Pass | Exercised through TestClient |
| Project create/list/read/delete | Pass | Isolated temporary data directory |
| Project settings persistence | Pass | SQLite per-project database |
| Character CRUD and sheet upload | Pass | Pillow image normalization verified |
| Script JSON ingestion | Pass | Append and grouping behaviour tested |
| Image upload and version selection | Pass | API and database checks |
| Project backup/restore | Pass | Checksums, SQLite integrity, duplicate IDs tested |
| Archive path traversal rejection | Pass | Malicious `../` entry rejected |
| Persistent job progress/logs | Pass | Job lifecycle tests |
| Frontend CORS PUT preflight | Pass | Image-style save and beat-order update are permitted |
| Per-beat audio regeneration and stale detection | Pass | Stubbed Kokoro engine verifies selective generation and cache invalidation |
| Active-job delete protection | Pass | Project deletion is blocked while a worker is running |
| Parallel job guard | Pass | Second active job rejected |
| Interrupted job recovery marker | Pass | Running jobs marked interrupted on startup |
| ASS caption helpers | Pass | Time conversion and wrapping tested |
| FFmpeg capability detection | Pass | libass subtitle filter and libx264 encoder detected |
| FFmpeg clip rendering | Pass | Wide and tall images rendered in container |
| FFmpeg crossfade join | Pass | Two-clip join exercised |
| End-to-end video assembly | Pass | Synthetic WAV + image -> 1920×1080 MP4 with audio/video streams |
| Python source compilation | Pass | `compileall` |
| TS/TSX syntax transpilation | Pass | All frontend source files parsed |
| React TypeScript type-check | Not verified | React and Lucide packages unavailable |
| Temporary-stub TypeScript structural check | Not run for 0.5.1 | The full frontend build remains unverified because dependencies are unavailable in this container |
| Vite production output | Not verified | npm install timed out; no `node_modules` |
| Kokoro real inference | Not verified | Package/model not installed in container |
| Python 3.11 runtime | Not testable here | Container has Python 3.13 |
| PyWebView / WebView2 | Not testable here | Requires Windows GUI environment |
| Inno Setup installer | Not testable here | Compiler discovery and invocation updated; actual installer compilation requires Windows build environment |

## Runtime installation design

- uv 0.13.8 is pinned and its Windows x64 ZIP is checked against its published SHA-256.
- Python 3.11 is installed into the app-managed runtime directory through uv.
- Kokoro 0.9.4 and PyTorch 2.14.1 are pinned; PyTorch is resolved from the official CPU wheel index, with PyPI as the secondary package index.
- The first-run smoke test loads the bundled eSpeak English fallback and American English pipeline, generates a short sample and verifies WAV output before marking narration ready.
- FFmpeg release version, archive URL and checksum are paired; the archive is rejected if its SHA-256 does not match.
- Managed FFmpeg and narration model files are kept outside the application install folder, so installed and portable editions keep their data separate.

## Release blockers

Do not label a Windows build release-ready until the managed first-run runtime setup, WebView2 desktop shell, Kokoro inference, FFmpeg filters, native file picker, clipboard, downloads, installer/uninstaller and portable data handling have passed on Windows 11.
