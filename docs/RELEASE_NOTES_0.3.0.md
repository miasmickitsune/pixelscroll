# Pixelscroll 0.3.0 — Production preview

## Added

- Audio & Video production workspace wired into the main project navigation.
- Kokoro English narration pipeline with single-narrator and character voice selection.
- Per-beat narration regeneration and stale-audio detection after script or voice changes.
- Narration preview players and audio status/error reporting.
- FFmpeg video assembly with image fit/fill, slow zoom, tall-page scrolling, crossfades, ASS subtitles and a continuous narration track.
- Video preview and MP4 download.
- Persistent job status, progress, logs, cooperative pause and interrupted-job recovery markers.
- Safe project deletion guard while a production job is active.
- FFmpeg capability diagnostics for libass subtitles and libx264.
- Project overview counts for characters and beats, plus a working Ctrl/Cmd+K project search shortcut.

## Reliability improvements

- Audio cache signatures are checked against the current narration text and selected voice.
- Video assembly refuses to use stale narration.
- Kokoro inference is serialized across projects to avoid concurrent use of shared model state.
- Project restore migrates the restored SQLite database to the current schema.
- Startup job recovery skips and logs individual project database errors rather than preventing the application from opening.
- Desktop close asks before stopping an active production job.
- CORS now permits the frontend's PUT requests for style saving and beat ordering.

## Validation in the current Linux container

- 21 backend tests passed.
- Python source compilation passed.
- Seven frontend TS/TSX files passed syntax transpilation.
- Temporary-stub TypeScript structural and unused-symbol checks passed.
- FFmpeg integration tests produced 1920×1080 MP4 output with video and audio streams; a two-scene crossfade preserved the combined narration duration.

## Known limitations

- Real Kokoro inference and Windows Python 3.11 compatibility are not verified in this environment.
- The first-run managed dependency downloader is not implemented yet. Development currently requires manual installation of `backend/requirements-audio.txt` and FFmpeg.
- Full Vite production build and real React/Lucide type-check remain unverified because npm installation timed out.
- Windows WebView2, PyInstaller, Inno Setup, native file picker, clipboard and portable/installed packaging require Windows 11 validation.
- Legacy project import, user-managed style presets, additional-shot image production and voice audition remain future work.
