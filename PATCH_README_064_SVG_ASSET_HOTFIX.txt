Pixelscroll 0.6.4 — SVG asset packaging hotfix

Apply this patch to the existing Pixelscroll 0.6.4 source root.

Fix:
- The frontend build can finish without the SVG mark at frontend/dist/pixelscroll-mark.svg.
- build_windows.ps1 now restores that file from assets/branding/pixelscroll-mark.svg before PyInstaller collects frontend/dist.
- The required bundled-asset check remains enabled, so packaging still fails if the canonical SVG is missing or the final bundle omits it.

No application runtime, project data, narration, video renderer, or user-data behavior is changed.
