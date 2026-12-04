Pixelscroll 0.6.4 — Windows Icon Reliability Fix

Apply this patch over your existing Pixelscroll 0.6.3 source folder. It keeps the 0.6.3 project-thumbnail feature and all existing workflows.

What changed:
- In-app branding is now inline SVG, so the sidebar/loading/About mark does not rely on a separate image URL.
- The Windows ICO is regenerated with classic BMP/DIB-backed entries at 16, 24, 32, 48, 64, 128 and 256 pixels.
- The executable receives the icon through PyInstaller and the build now inspects the resulting PE resource table to confirm the icon is actually embedded.
- The versioned icon is also bundled as a runtime asset. The Windows WebView window receives explicit small and large HICON values and a stable AppUserModelID.
- Inno Setup uses the versioned ICO directly for the Start Menu, desktop shortcut and uninstall display icon. The desktop shortcut task is enabled by default so an existing shortcut is refreshed on upgrade.
- The browser favicon uses the same BMP-backed icon and is cache-busted.

Build on Windows:
  .\scripts\package_windows.ps1 -InnoCompilerPath "C:\Program Files\Inno Setup 7\ISCC.exe"

Expected artifacts:
  release\Pixelscroll-Setup-0.6.4.exe
  release\Pixelscroll-Portable-0.6.4.zip
  release\Pixelscroll-0.6.4-SHA256.txt

The build verifies the embedded EXE icon before it packages. Then follow docs\QA_0.6.4_WINDOWS_ICON.md.

No user data cleanup or uninstall is required. Install over 0.6.3.
