# Pixelscroll

Pixelscroll is a local-first Windows desktop studio for turning original writing into illustrated, narrated videos.

**Current source build:** `0.6.4` — personal-use Windows creative studio. The Storyteller, Explainer, Comic dub, reusable named art styles, isolated Kokoro narration, FFmpeg video export, and project backup/restore workflows were tested in installed and portable form on Windows for 0.6.1. The 0.6.3 thumbnail feature is retained in this build; the 0.6.4 icon fix needs its Windows acceptance test.

The code is primarily maintained for **personal content creation**, not sold or offered as a managed service. Publishing the source to a hobby GitHub repository is optional. The desktop build now has a consistent application icon, Windows version properties, branded installer, and frontend assets. This is not a claim of having passed clean-PC distribution testing.


## Product decisions

- Windows desktop application; installer and portable distributions are targeted.
- English interface and English Kokoro narration.
- Storyteller, Explainer, and Comic dub project types.
- ChatGPT is the only image-generation source. Image generation remains a manual copy/download/upload workflow; Pixelscroll does not automate ChatGPT or any chat website.
- No ComfyUI, Anthropic API requirement, or cloud project backend.
- Local project data, narration, and video rendering.
- Project backups use the `.pixelscroll` archive format.

## Technology

- Python 3.11 target runtime
- FastAPI + Pydantic
- React + TypeScript + Vite
- SQLite project catalog and per-project databases
- Pillow image normalization
- Kokoro + NumPy + SoundFile for local narration
- FFmpeg with `libass` and `libx264` for video production
- PyWebView + WebView2 for the Windows desktop shell

## Development requirements

- Python 3.11
- Node.js 20+ and npm
- FFmpeg with `libass` and `libx264` on `PATH`
- For local narration, install the optional audio dependencies from `backend/requirements-audio.txt`

The audio dependency set is intentionally separate from the lightweight desktop build. Development environments install the optional requirements manually; the packaged Windows application uses the managed first-run setup described below.

## Run in development

### 1. Backend

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

For narration in a development environment, in the same virtual environment:

```powershell
python -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-audio.txt
```

### 2. Frontend

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

The Vite dev server proxies `/api` requests to the local FastAPI backend.

## Desktop development

Install the backend requirements, build the frontend, then run:

```powershell
cd frontend
npm install
npm run build
cd ..\backend
python desktop.py
```

The desktop launcher starts the local server and opens the built UI in a native WebView window. On Windows, WebView2 is required. This path must be tested on a real Windows 11 machine before release.

## Build Windows distributions

On Windows 10/11 x64, install Python 3.11, Node.js 20+ and Inno Setup 6 or 7, then run from the repository root:

```powershell
.\scripts\package_windows.ps1
```

The script builds the PyInstaller desktop application, creates `release/Pixelscroll-Portable-0.6.4.zip`, and compiles `release/Pixelscroll-Setup-0.6.4.exe` when Inno Setup is available. The script detects Inno Setup through PATH, its Windows uninstall registry entry, common installation folders, or the `-InnoCompilerPath` parameter. If it is not detected, the portable ZIP is still created. If automatic detection misses a custom install, pass the compiler executable directly, for example `-InnoCompilerPath "C:\Program Files\Inno Setup 7\ISCC.exe"`.

Packaging also generates `release/Pixelscroll-0.6.4-SHA256.txt` and validates the portable archive. The installed edition does not include the portable launcher. Run `scripts/verify_release.ps1` to revalidate archive contents and SHA-256 hashes. Before sharing either package, complete `docs/QA_0.6.1_RELEASE_CANDIDATE.md` and `docs/ACCEPTANCE_CHECKLIST_WINDOWS.md`. A successful source build alone does not establish Windows runtime or installer readiness.

## Project storage

- Installed edition target: `%LOCALAPPDATA%\Pixelscroll`
- Portable edition target: `UserData` beside the extracted application; keep `UserData` with the app folder when moving the portable copy
- Override for development/tests: set `PIXELSCROLL_DATA_DIR` to an explicit writable directory

Each project is stored in its own folder with a `manifest.json`, `project.sqlite`, and asset directories. Image, audio, and video asset paths are stored relative to the project folder so projects can be moved and restored more safely.

## First-run local runtime setup

Before opening its native window, the Windows desktop launcher checks for Microsoft Edge WebView2. If it is missing, Pixelscroll downloads the official Microsoft bootstrapper, verifies its Authenticode signature, and installs the Evergreen Runtime for the current Windows user. Windows 11 normally includes WebView2 already.

On Windows 10/11 x64, open **Local tools → Install local tools**. Pixelscroll downloads and verifies its bootstrap utility, installs a managed Python 3.11 runtime, creates a separate narration environment, installs Kokoro with CPU-only PyTorch wheels, verifies an English narration sample, and downloads the FFmpeg Essentials build with its SHA-256 checksum.

The managed tools are stored under the Pixelscroll data directory:

- `Runtime/uv/` — pinned uv bootstrap utility.
- `Runtime/python/` — uv-managed Python 3.11.
- `Runtime/audio-env/` — isolated Kokoro narration environment.
- `Runtime/ffmpeg/` — verified FFmpeg and FFprobe binaries.
- `Models/HuggingFace/` — local model cache.

No system-wide Python installation, administrator access, API key or cloud project storage is required. The first setup may download several hundred megabytes or more. The CPU narration environment is intentional for broad Windows compatibility; GPU acceleration is a later optimization.

Audio generation uses a separate managed Python child process after setup. The main Pixelscroll desktop process does not import the large Kokoro/PyTorch stack. One shared local inference lock prevents multiple projects from loading and running the model concurrently. A pause request is honoured after the current narration beat.

See `docs/MANAGED_RUNTIME.md` and `THIRD_PARTY_NOTICES.md` for implementation and licensing notes.

## Importing a previous Pixelscroll project

The Projects page includes **Import legacy** for the previous JSON-based Pixelscroll build.

1. In the old application, close the project so its files are no longer changing.
2. ZIP the complete old project folder — the ZIP should contain `project.json` plus its `characters`, `audio`, `images`, and `video` folders.
3. In Pixelscroll, choose **Import legacy project** and select that ZIP.
4. Pixelscroll creates a new project and leaves the original folder untouched.

The importer remaps project/character/beat IDs, carries over project settings and art direction, imports character sheets and image versions, and reuses narration only when the WAV format and voice/text signature match. Existing final MP4 exports and ASS captions are copied when present. Missing, unsupported, or stale audio is marked for regeneration. See `docs/LEGACY_IMPORT.md` for details.

## Main API routes

- `GET /api/health`
- `GET /api/system/diagnostics`
- `GET /api/system/runtime`
- `POST /api/system/runtime/install`
- `GET /api/projects`
- `POST /api/projects`
- `GET /api/projects/{project_id}`
- `PATCH /api/projects/{project_id}/settings`
- `GET/POST/PATCH/DELETE /api/projects/{project_id}/characters`
- `GET/POST/PATCH/DELETE /api/projects/{project_id}/beats`
- `POST /api/projects/{project_id}/beats/ingest-json`
- `POST /api/projects/{project_id}/grouping`
- `GET /api/projects/{project_id}/images/plan`
- `POST /api/projects/{project_id}/image-units/{unit_id}/image`
- `GET /api/projects/{project_id}/audio`
- `GET /api/projects/{project_id}/beats/{beat_id}/audio`
- `POST /api/projects/{project_id}/generate/audio`
- `POST /api/projects/{project_id}/generate/video`
- `POST /api/projects/{project_id}/generate/full`
- `GET /api/projects/{project_id}/jobs/latest`
- `GET /api/projects/{project_id}/jobs/{job_id}`
- `POST /api/projects/{project_id}/jobs/{job_id}/pause`
- `GET /api/projects/{project_id}/video`
- `GET /api/projects/{project_id}/video/download`
- `GET /api/projects/{project_id}/backup?include_exports=true`
- `POST /api/projects/restore` (multipart field: `file`, `.pixelscroll` archive)
- `POST /api/projects/import-legacy` (multipart field: `file`, ZIP of an old project folder)
- `DELETE /api/projects/{project_id}`

OpenAPI documentation is available at `/docs` while the backend is running.

## Tests

```powershell
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest ..\tests\backend -q
```

The video integration test requires FFmpeg. Kokoro inference is not part of the automated Linux test suite because the model runtime is not installed in the build container.

## Validation boundary

This repository is being developed in a Linux build environment. Backend tests and FFmpeg rendering can be checked here, and TS/TSX syntax can be parsed. A full frontend type-check/build could not be completed because npm dependency installation timed out in this environment. Windows-specific WebView2, native file picker, clipboard, downloads, Kokoro, and installer behaviour must be validated on Windows 11 before calling the application release-ready.

## Reusable art-style library (0.6.0)

Open a project → **Images → Style & setup**. Below Art direction, use **My saved styles** to create named styles and manage them (Use, Edit, Duplicate, Delete). Named styles are shared across the local application's projects. Press **Save & update prompts** after selecting one to apply it to your project.

Style library data is stored in the local `catalog.sqlite` within the Pixelscroll data directory, *not* in individual `.pixelscroll` project backups. Applying a style copies its description into the project's settings and backup, so editing/deleting a saved library style never changes existing projects. On first opening the library, unique older per-project custom descriptions are copied into the library as `Imported · Project title`, without modifying the projects.

## Icons and visual identity

The original vector mark and generated icons live in `assets/branding/` and `frontend/public/`.
The build script embeds the multi-resolution `pixelscroll.ico` in the Windows executable, while Inno Setup uses the same icon for its setup/uninstaller and shortcuts. The website/WebView uses the same brand in the navigation, loading screen and favicon.

For a code-only GitHub repository, do not commit `release/`, `backend/dist/`, downloaded models, runtime tools, `UserData`, project archives, secrets, or temporary build files. Decide on a source-code license before inviting outside contributions; the third-party runtime packages have their own licenses.


### Project thumbnails (0.6.3)

On the Projects screen, select **Add cover** or **Change cover** on a project card.
You can also open the project and use **Add/Change thumbnail** in its heading,
with **Remove thumbnail** alongside it. Select a PNG, JPEG or WebP image up to
10 MB. Pixelscroll converts and scales it to a compact project-specific WebP
image. Canceling the picker does nothing; it does not enter an uploading state.
The thumbnail is part of each project's local files and survives project
backup/restore and portable-data isolation. Thumbnails are only library covers,
not YouTube export images or scene illustrations.

For long-form novel adaptation guidelines, see `docs/LONG_FORM_NOVEL_WORKFLOW.md`.


### Windows icon delivery (0.6.4)

The in-app brand mark is inline SVG. The Windows executable embeds a BMP-backed multi-resolution ICO, and the same versioned ICO is bundled separately for the native WebView window and Start Menu/desktop shortcuts. The build inspects PE resources to confirm that the executable contains an icon group before packaging.

For the focused Windows icon acceptance test, see `docs/QA_0.6.4_WINDOWS_ICON.md`.
