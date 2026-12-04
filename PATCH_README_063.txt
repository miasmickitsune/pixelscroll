Pixelscroll 0.6.3 — Project Thumbnail Patch

Apply this ZIP over the existing 0.6.2 source tree. Do not extract it into a separate nested pixelscroll folder.

Changes:
* Add, change, or remove per-project cover images (PNG/JPEG/WebP, 10 MB limit).
* Project card cover updates and persists after restart.
* The thumbnail is stored as <project>/thumbnail.webp and is included in project backups/restores.
* Files are scaled to fit within 1600 × 900, preserving aspect ratio. The card crops the display with object-fit: cover.
* Legacy projects and old backups need no database migration.

Windows build:
  .\scripts\package_windows.ps1 -InnoCompilerPath "C:\Program Files\Inno Setup 7\ISCC.exe"

This is a source patch, not a precompiled Windows installer.
