# Pixelscroll 0.6.4 — Windows icon acceptance test

This is a focused branding fix. It does not change project data, narration, image generation, video rendering, camera movement, or transitions.

## Build-time checks

Run `scripts/package_windows.ps1` on Windows. The build must print a line similar to:

`Windows icon resource verified: 1 icon group(s), 7 image reference(s).`

The build fails before packaging if the executable has no RT_GROUP_ICON/RT_ICON resources or if the versioned icon asset is missing from the bundle.

## Runtime checks

1. Install `Pixelscroll-Setup-0.6.4.exe` over the existing installation.
2. Leave the desktop shortcut option checked so Inno Setup recreates the shortcut with the versioned `.ico` path.
3. Open Pixelscroll from the desktop shortcut.
4. Confirm the Pixelscroll mark appears in the sidebar, loading screen, and About page.
5. Confirm the native titlebar and taskbar icon show Pixelscroll rather than the generic Python/WebView icon.
6. In File Explorer, inspect `Pixelscroll.exe` and the desktop shortcut. Both should show the new mark.
7. Confirm projects and saved art styles remain available.

## If Explorer still shows the old icon

Windows may retain an old icon-cache entry for the unchanged `Pixelscroll.exe` path. First close Pixelscroll, delete the old desktop shortcut, and run the installer again with the desktop shortcut option checked. If the EXE icon alone remains stale, restart Windows Explorer or sign out and back in; do not delete Pixelscroll user data.

## Build limitations

The repository tests validate the ICO structure and the build script's resource-verification path. The actual PE icon-resource check runs during the Windows PyInstaller build, and the visual checks above must be completed on the user's Windows machine.
