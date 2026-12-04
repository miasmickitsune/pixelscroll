PIXELSCROLL 0.5.8 — STARTUP-RELIABILITY PATCH
========================================
Applies over 0.5.7 source. Do NOT extract over the installed application
under AppData\Local\Programs; apply to your SOURCE folder instead.

Close Pixelscroll. In PowerShell:
  cd C:\path\to\pixelscroll
  Expand-Archive "$env:USERPROFILE\Downloads\Pixelscroll-v0.5.8-Startup-Fix-Patch.zip" -DestinationPath (Get-Location).Path -Force
  .\scripts\package_windows.ps1 -InnoCompilerPath "C:\Program Files\Inno Setup 7\ISCC.exe"

Then install release\Pixelscroll-Setup-0.5.8.exe over the old version.
Do not delete %LOCALAPPDATA%\Pixelscroll (your projects, assets, managed tools).

What changed:
- Inno postinstall uses non-blocking ShellExecute with original-user credentials.
- Desktop startup tests essential API and project-library endpoints; a transient
  optional runtime check cannot prevent the window from opening.
- Filesystem inventory handles inaccessible Windows mount/junction entries.
- Transient uv-trampoline start errors get one bounded, targeted retry.
- Local tools failure is isolated to that page, with a user-controlled Retry.
- Start logs distinguish post-install launches from desktop/Start-menu launches.
- No changes to image/video rendering, backup schema, or project databases.

ACCEPTANCE: Test the installer checkbox first launch and generate a 1-beat
narration before declaring the problem resolved. Test normal shortcut launch.
If the error persists, send the last 80 lines of:
  %LOCALAPPDATA%\Pixelscroll\Logs\pixelscroll.log

Validation here: 72 backend tests passed and TSX parsing passed. Windows
installer compilation and full npm frontend build were not run here.
