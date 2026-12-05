# Pixelscroll development guide

Pixelscroll is a local-first Windows desktop studio for original illustrated fiction, explainers and narrated comics. Keep the user in control: image generation and script-assistant conversations are manual, with no required API keys or website automation. Never include private projects, production assets or user databases in the public repository.

## Architecture and workflow
- `backend/app/main.py`: FastAPI endpoints; `schemas.py`: request models; `config.py`: version and storage paths; `db.py`: SQLite schema and connection management.
- `story_services.py`: characters, beats, ingestion/grouping and script prompts; `image_services.py`: image plans, prompts, uploads and versions; `style_library.py`: reusable styles stored in the catalog.
- `backend/app/pipelines/`: isolated narration, FFmpeg assembly and video output. `jobs.py` handles persisted job state; `runtime_manager.py` manages local dependencies.
- `backend/desktop.py`: desktop launcher; `backend/worker/audio_worker.py`: isolated Kokoro worker.
- `frontend/src`: React/TypeScript UI and typed API client. Keep existing design system and file-picker behavior.
- `prompts/`: script-to-JSON templates. In packaged PyInstaller builds, bundled assets resolve relative to `sys._MEIPASS`.
- `scripts/` and `installer/`: build and release Windows packages; verify both portable and installed editions on Windows.

## Development rules
- Preserve `main` as tested source, make focused changes on feature/release branches, and preserve previous version tags. Start from the latest verified repository snapshot, not assumptions about an old conversation.
- Protect existing projects, relative asset paths, database migrations, backups and image version history. Test upgrades with a disposable data directory (`PIXELSCROLL_DATA_DIR`) and restored backups.
- Never commit dependencies, runtime/model downloads, build outputs, project content, credentials, user databases or rendered videos.
- Keep version metadata in backend config, frontend package and lockfile, installer, Windows executable metadata and versioned icon aligned. Use the existing packaging scripts.
- Maintain `docs/BACKLOG.md` and versioned release notes; label experimental features and record verification limitations. No release is Windows-validated solely because backend tests pass.

## Checks
- Backend: install `backend/requirements-dev.txt`; run `python -m pytest -q` from `backend/`.
- Frontend: `npm ci` then `npm run build` from `frontend/`; run `node tests/frontend/test_file_picker_cancel.cjs` from repository root.
- Windows packaging: from root, `powershell -ExecutionPolicy Bypass -File .\scripts\package_windows.ps1`. See README for prerequisites. Verify portable and installed releases before tagging a validated release.
- Run the version-specific Windows checklist, preserve test results, and document any blocked validation.

See `docs/BACKLOG.md`, `docs/REPOSITORY_BASELINE.md`, `README.md`, and the newest release notes for current scope and outstanding issues.

## Closed production experiment
The user reported that experimental sequential image generation failed and requested removal (2026-12-06). The optional wrapper has been removed; retain ordinary numbered batches and manual copy/download/upload. Exact test counts were not supplied. Do not continue reminding the user to test this retired option or reintroduce it without new evidence and explicit approval.
