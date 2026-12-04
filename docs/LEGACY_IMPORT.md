# Legacy project import

Pixelscroll 0.4.0 can import the previous JSON-based project format from a ZIP archive.

## Prepare the archive

Close the old Pixelscroll app first. ZIP the complete project folder from the previous app's `data/projects/<project-id>/` directory. The archive may contain a single enclosing folder, but it must contain exactly one `project.json`.

Expected legacy files:

- `project.json`
- `characters/` — character design sheets
- `audio/` — per-beat WAV files
- `images/` — original images and `_vN` versions, including `_extraN` shots
- `video/output.mp4` — optional previous final export
- `video/captions.ass` — optional subtitles
- `chatgpt_style.txt` — optional saved art direction

## What is migrated

- Project title, type, narration mode and output settings.
- Character descriptions, visual traits, voice assignments and design sheets.
- Beats, intro/outro cards, character links and beat order.
- Explicit shared-image grouping from `hold_image`.
- Primary image versions and additional-shot image versions.
- Existing narration only when the WAV is mono, 24 kHz, 16-bit PCM and its saved signature matches the current text and voice settings.
- Art direction, previous final MP4 export and ASS captions.

Project, character and beat IDs are regenerated to avoid collisions. Asset paths are rewritten as project-relative paths. The original project folder is never modified.

## What is not migrated

- Temporary FFmpeg clip cache (`video/_clips/`).
- In-memory or unfinished background jobs.
- Unsupported or stale narration audio; those beats are marked pending for regeneration.
- Unknown files outside the documented project assets.

## Safety

The importer rejects invalid ZIP files, path traversal, duplicate archive paths, symbolic links, Windows-reserved path names, excessive file counts and archives exceeding configured size limits. Extracted files are staged in a temporary directory; the new project is added to the library only after its database and assets have been imported.

The importer is tested with synthetic project data. It still needs validation against a real project folder from the user's previous installation before migration can be considered fully verified.
