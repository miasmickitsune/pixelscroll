# Pixelscroll 0.5.5 — Startup and video-preview stability

- **Startup error fixed:** Avoid recursive filesystem stat operations over uv managed Python executables, which can throw Windows `WinError 448` on protected/reparse paths. Errors during runtime status checks no longer bring down the local API.
- **Fresh MP4 preview:** Cache-Control no-store plus export timestamp URL, an export date in the production panel, and a Reload latest preview action.
- **Smooth camera-motion candidate:** Render camera zoom at 2560×1440 and downsample to 1920×1080 to reduce pixel-step shimmer; signature version bumped so prior motion clips are regenerated.
- Existing installed tools, user projects and audio are not deleted by the upgrade.

This fixes a confirmed startup failure and a genuine browser cache weakness. Smoothness depends on scene content and duration and must be judged against a real user export before a stable release.
