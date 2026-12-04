PIXELSCROLL 0.6.0 — REUSABLE ART STYLE LIBRARY PATCH

This patch goes OVER the user's existing 0.5.8 source tree. It includes the no-Launch-now installer configuration. Do not unzip the full source and patch into each other.

To apply (PowerShell, from project root):
  Expand-Archive "$env:USERPROFILE\Downloads\Pixelscroll-v0.6.0-Style-Library-Patch.zip" -DestinationPath (Get-Location).Path -Force
  .\scripts\package_windows.ps1 -InnoCompilerPath "C:\Program Files\Inno Setup 7\ISCC.exe"

Install release\Pixelscroll-Setup-0.6.0.exe over the prior version. Do NOT delete your UserData or managed runtime. Launch from the desktop shortcut/Start menu; no installer launch checkbox.

QA: see docs/QA_0.6.0_STYLES.md.
Backend: 75 tests pass. TypeScript syntax: 7 files parse. Full npm/Vite Windows production build NOT completed in this environment.
