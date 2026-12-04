# Pixelscroll 0.6.1 — Release-candidate Windows acceptance

**Status: candidate only.** Perform these tests on Windows 11 x64. Do not delete existing `%LOCALAPPDATA%\Pixelscroll` data or uninstall 0.6.0 when testing the upgrade.

## Build and integrity

1. Apply the 0.6.1 source update, then run `scripts\package_windows.ps1 -InnoCompilerPath "C:\Program Files\Inno Setup 7\ISCC.exe"`.
2. Confirm all three artifacts: `Pixelscroll-Portable-0.6.1.zip`, `Pixelscroll-Setup-0.6.1.exe`, and `Pixelscroll-0.6.1-SHA256.txt`.
3. Run `scripts\verify_release.ps1` — it must pass.
4. Confirm the portable ZIP contains `Pixelscroll-Portable.bat`; the installer source folder `backend\dist\Pixelscroll` must **not** contain it.

## Upgrade existing installation

1. Install 0.6.1 **over** 0.6.0; never uninstall the old edition for this test.
2. Confirm no **Launch Pixelscroll** option appears on the Finish page.
3. Launch using Start Menu (and desktop shortcut if available). Confirm About says UI 0.6.1 / Engine 0.6.1.
4. Confirm existing three-mode projects, saved named styles, narration assets and exports are intact.
5. Generate and play one new narration beat; render a short MP4 and play it externally.
6. Create a backup; restore it as a second project; restart and confirm persistence.

## Fresh install in a separate Windows profile / VM

1. Install as an ordinary Windows user with no pre-existing Pixelscroll data.
2. Open from Start Menu, test project creation, and run the managed local-tools installer; verify narrator and FFmpeg detection.
3. Test a minimal narration and MP4 export, image selection/cancel, backup and restore.
4. Uninstall and confirm the user's `%LOCALAPPDATA%\Pixelscroll` project files are **retained**.
5. Reinstall and confirm the existing library is restored.

## Portable isolation

1. Extract the ZIP to a **writable** folder with spaces in its path.
2. Launch **only** through `Pixelscroll-Portable.bat`. Create a project and named style; confirm `UserData` is created beside the launcher.
3. Confirm installed edition projects and runtime are not visible in this portable edition.
4. Move the entire portable folder (including UserData) and launch again; confirm project/style persistence. For managed narration portability, test the Python environment independently; do not assume relocatability.

**Release decision:** Public distribution remains blocked until critical tests above pass, there are no P0/P1 bugs, and installer trust/signing and distribution licensing have been reviewed. Record failures and exact Windows build; do not report an unrun check as passed.
