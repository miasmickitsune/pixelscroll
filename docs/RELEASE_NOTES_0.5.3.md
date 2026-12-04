# Pixelscroll 0.5.3 — Installation integrity and cinematic image motion

## Fixes

- **Installer integrity:** the Windows builder now checks that frontend, backend and installer versions agree; it deletes old frontend output and stops immediately on npm/TypeScript/Vite/PyInstaller errors rather than silently packaging old assets.
- **Version diagnostics:** About now displays the *frontend UI* version and the running *backend engine* version separately, plus the actual executable path. The HTML shell is served without cache and each version opens its own cache-busted URL, avoiding stale WebView2 UI on upgrades.
- **File picker cancel:** Character Sheet, scene image, character sheet in Images, and bulk image picker explicitly clear the file input when canceled. Uploading state starts only after a real file was selected.
- **Video:** scene camera motion uses smooth easing plus subtle horizontal/vertical tracking. The final overlap frames are no longer frozen, fixing a major cause of awkward, static-looking crossfades. Transition overlap is 0.75 seconds. The image clip cache version is bumped, so older frozen clips are not reused.
- **Default camera motion** is 12% for newly created projects. Existing projects keep their saved zoom setting. For a previously created project, set Setup > Camera motion to 12–15%, Save changes, then rerender the video.
- A failed first-launch HTTP 500/502/503 on a safe GET receives one short retry. The root cause of the user's previous startup 500 has not yet been established from logs.

## Verify installation

1. Close all Pixelscroll processes, then install `Pixelscroll-Setup-0.5.3.exe` over your previous installation. Do not delete local project data or runtime.
2. Run `scripts/verify_install.ps1` to inspect Desktop/Start shortcuts.
3. Launch and visit **About**. Confirm **UI 0.5.3 · Engine 0.5.3**, and verify RUNNING EXECUTABLE is the installation path.
4. Cancel Character Sheet and Images uploads, then try selecting and uploading actual images.
5. For an existing project: Project Setup > Camera motion > 12–15% > Save changes; Audio & video > Video only to rerender.
6. If the startup 500 returns, copy the error and the tail of `%LOCALAPPDATA%\Pixelscroll\Logs\pixelscroll.log` for diagnosis.

## Status

Source patch only, not a precompiled Windows installer. Backend regression tests (45 passing), TypeScript syntax parsing and FFmpeg clip tests ran successfully here. The full frontend production build could not be verified here because npm dependency installation timed out. The actual Windows installer and GUI must be built and tested on Windows before public distribution. Still-image motion is a Ken Burns effect, **not subject or object animation**.
