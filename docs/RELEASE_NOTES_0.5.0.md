# Pixelscroll 0.5.0 — Managed runtime preview

## Added

- First-run local setup UI in Settings, with a dashboard setup prompt.
- uv 0.13.8 bootstrap download with a pinned SHA-256 check.
- Managed Python 3.11 installation, isolated from system Python and the Windows registry.
- Relocatable narration virtual environment for portable edition use.
- CPU-only PyTorch 2.14.1 and Kokoro 0.9.4 installation.
- First-run American English Kokoro smoke test and local model cache.
- FFmpeg Essentials download using release-matched SHA-256 verification.
- Managed FFmpeg/FFprobe path resolution.
- Runtime setup status, progress, error and recent-log API.
- Runtime setup restart detection and retry handling.
- Guard against runtime repair while production jobs are active.
- Separate audio worker process using the managed Python environment.
- JSONL progress events, per-beat database updates, safe pause checkpoints and a shared inference lock.
- Worker process cleanup when the desktop application exits.
- Windows 11 acceptance checklist and third-party notices.

## Preserved

- Storyteller, Explainer and Comic dub projects.
- Manual ChatGPT image-generation workflow.
- Character, script/beat, image-version and audio/video workflows.
- Project backup/restore.
- Legacy project import from v0.4.0.

## Validation

- 40 backend tests passed in the current Linux environment.
- Python source compilation passed.
- TS/TSX syntax transpilation passed for all frontend source files.
- Isolated audio worker integration tested with a synthetic Kokoro stub.
- Real Windows runtime installation, actual Kokoro inference, full frontend build, PyWebView and Inno Setup still require Windows 11 acceptance testing.

This is a development preview, not a release-ready Windows installer.
