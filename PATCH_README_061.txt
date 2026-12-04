Pixelscroll 0.6.1 — Release candidate source patch

Apply over the full 0.6.0 source folder. Do NOT uninstall the existing
Pixelscroll app or remove %LOCALAPPDATA%\Pixelscroll project/runtime data.

From the project root in Windows PowerShell:
  Expand-Archive "$env:USERPROFILE\Downloads\Pixelscroll-v0.6.1-RC-Patch.zip" -DestinationPath (Get-Location).Path -Force
  .\scripts\package_windows.ps1 -InnoCompilerPath "C:\Program Files\Inno Setup 7\ISCC.exe"

Expected generated files (from YOUR Windows machine):
  release\Pixelscroll-Portable-0.6.1.zip
  release\Pixelscroll-Setup-0.6.1.exe
  release\Pixelscroll-0.6.1-SHA256.txt

Run .\scripts\verify_release.ps1 to verify the archive and hashes.
Install 0.6.1 over 0.6.0; launch via Start Menu / desktop shortcut.
Review docs\QA_0.6.1_RELEASE_CANDIDATE.md before public distribution.

This update does not modify the video renderer, production workflows,
project storage schema, or saved-art-style behavior.
