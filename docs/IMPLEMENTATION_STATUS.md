# Implementation status — Pixelscroll 0.5.3

## Implemented in the current development preview

### Application foundation
- Creative-minimal shell refinement: Projects, Local tools and About navigation; removed decorative profile/workspace controls, repeated local-status labels, promotional dashboard content and non-functional information cards.
- System diagnostics and data-directory information are consolidated in About.
- Inno Setup compiler discovery checks PATH, registry and standard install paths, with an explicit compiler-path override.
- React + TypeScript + Vite creative-minimal dark interface.
- Projects library, format filters, search, project creation, backup restore and legacy import.
- Storyteller, Explainer, and Comic dub defaults.
- Project-specific SQLite databases and self-contained project folders.
- Global SQLite project catalogue and project settings.
- PyWebView desktop launcher foundation.
- Managed first-run runtime setup for Windows 10/11 x64: signed WebView2 preflight, verified uv bootstrap, managed Python 3.11, isolated Kokoro CPU environment, model warm-up, FFmpeg Essentials download and checksum verification.

### Characters and story structure
- Character CRUD with duplicate-name protection.
- Character design-sheet upload, normalization and version-preserving replacement.
- Optional Kokoro voice assignment and speed per character.
- Beat CRUD, ordering and editing.
- Storyteller, Explainer and Comic JSON prompt templates.
- JSON ingestion appends beats and merges characters by case-insensitive name.
- Image-unit grouping from one to four beats per image.
- Intro/outro cards and additional scene-description fields.

### Image workflow
- Genre-specific default art direction, built-in style presets, and editable per-project custom art direction.
- ChatGPT opening message, story overview, character-sheet prompts and scene/page prompts.
- Manual single-image and bulk image uploads.
- Image version history and version selection.
- Character sheet uploads from both Character Manager and Image Studio.
- No chat-site automation or image-generation API.

### Production
- Isolated Kokoro English narration worker with per-beat caching and multi-voice selection; the desktop API process does not import the PyTorch/Kokoro runtime after managed setup.
- Audio status, error reporting, audio previews, per-beat regeneration, stale-audio detection and intro/outro silence handling.
- FFmpeg video assembly with 1080p/30fps output, fit/fill framing, gentle zoom, tall-page scrolling, crossfades, ASS subtitles, continuous narration track and MP4 export.
- Clip cache for unchanged image units.
- Persisted job records, progress, logs, cooperative pause, and interrupted-job detection on next startup.
- Active-job protection prevents deleting a project while its worker is running.
- FFmpeg diagnostics check for the required libass subtitle filter and libx264 encoder.
- Video preview and download UI.

### Project safety
- `.pixelscroll` backup and restore.
- Importer for the previous JSON-based Pixelscroll project folders, including settings, characters, reference sheets, beats, grouping, image versions, compatible narration, final MP4 and captions.
- SHA-256 archive verification and SQLite integrity checks.
- Path-traversal and unsafe archive-entry rejection.
- Duplicate project ID handling on restore.
- Video clip cache excluded from backups.
- Safer project deletion using a temporary tombstone directory.

## Not yet implemented or not fully verified

- Real managed runtime installation and inference have not yet been exercised on a Windows 11 machine in this build environment.
- Actual PyInstaller and Inno Setup release builds on Windows 11.
- Portable and installed edition end-to-end testing.
- User-managed style preset save/update/delete workflow.
- Additional-shot image prompt/upload/render workflow; the beat editor stores additional scene descriptions, but the current image plan uses the primary image unit only.
- Voice audition/sample playback.
- Full frontend TypeScript type-check and Vite production build; npm packages are unavailable (registry DNS lookup failed in the current build environment).
- Windows WebView2 clipboard, file picker, download, window-close and long-render testing.

## Current validation

- Legacy importer: synthetic old-format project ZIP imported successfully; character sheet, image attempts, shared-image grouping, compatible narration, art style, final export and captions verified.
- Backend test suite: 42 passed in the current Linux environment, including regressions for staged video-job context forwarding and custom art style persistence.
- Python source compilation: passed.
- Runtime manager API, checksum/path safety helpers, WebView2 version detection and isolated-worker dispatch tests: passed.
- TS/TSX syntax transpilation: passed for the changed frontend files.
- FFmpeg integration render: passed with synthetic narration and an uploaded test image; output verified as 1920×1080 MP4 with video and audio streams.
- Full frontend type-check/Vite build: not verified; React and Lucide dependencies are unavailable because npm installation timed out.
- Real Kokoro model inference: not verified; the Kokoro package/model is not installed in this container.
- Windows 11 desktop and installer: not verified.

This is still a development preview, not a release-ready Windows application.
