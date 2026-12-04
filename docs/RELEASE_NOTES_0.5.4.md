# Pixelscroll 0.5.4 — Startup and motion stabilization

- Added desktop API preflight checks before opening WebView2 to handle temporary first-run endpoint failures. Persistent faults now show the log path instead of an unusable GUI.
- Changed Inno Setup's optional Launch command from `nowait` to `waituntilidle` so Setup does not close while the GUI is initializing.
- Heavy FFmpeg diagnostics now run on demand when opening About, not during initial project-library loading.
- Unexpected backend errors are logged with a short incident identifier and an actionable API message.
- Reworked still-image motion: centered continuous slow zoom, 1.5x intermediate scaling, duration-aware motion strength, and no diagonal camera drift or stop/start cosine easing. The scene dissolve is now a frame-aligned 0.5 seconds to reduce ghosting. Portrait comic scrolling uses constant rate.
- New project camera default 5%, with UI recommending 4–6%; existing project settings remain unchanged.
- Renamed cached clip implementation to avoid reusing the previous, unstable output.

**Important:** Root cause of the Inno-only 500 error is not confirmed until a Windows log is inspected. These changes make startup more resilient and failures more diagnosable.
