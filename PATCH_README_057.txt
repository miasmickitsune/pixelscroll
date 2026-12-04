Pixelscroll v0.5.7 camera-motion hotfix for v0.5.6 source.

Extract this patch at C:\path\to\pixelscroll, replacing files.
Rebuild with: .\scripts\package_windows.ps1 -InnoCompilerPath "C:\Program Files\Inno Setup 7\ISCC.exe"
Install release\Pixelscroll-Setup-0.5.7.exe over the old version.
Keep user data and runtime intact.
Go to Audio & video > Video only with Redo everything from scratch OFF.
The patch changes the backend render filter and invalidates clip cache.
