# Pixelscroll 0.6.4 — Windows icon reliability

This maintenance update fixes branding delivery across the UI, native desktop window, executable, and shortcuts.

- The in-app Pixelscroll mark is rendered inline as SVG, avoiding a separate static-file request.
- The Windows icon is regenerated as a multi-resolution BMP-backed ICO for broader Windows resource-tool compatibility.
- The versioned icon is bundled as a runtime asset and used explicitly by the native WebView window and Inno Setup shortcuts.
- The Windows process receives a stable AppUserModelID; the native window receives explicit big/small HICON values.
- The build verifies the executable actually contains RT_GROUP_ICON and RT_ICON resources before packaging.
- The installer shortcut points at a versioned ICO path to avoid stale same-path shortcut icon cache entries.

No project data, narration, art styles, video rendering, or transition behavior is changed.
