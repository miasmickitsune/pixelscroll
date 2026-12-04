# Pixelscroll 0.5.2 — Video export and custom art style bugfixes

- Fixed **Make video** failing with `StageContext has no attribute job_id`. The staged context now forwards job metadata and pause state to the audio worker while preserving scaled progress updates.
- Fixed **Characters → Sheet** staying on `Uploading…` after the native file picker is canceled. Upload state now starts only when a file is selected; a canceled picker leaves the button ready immediately. Scene image and character-sheet uploads in the Images tab continue to start only after file selection.
- Fixed the **Custom style** dropdown in Images. Switching to custom opens an editable draft; typing into a preset creates a custom variation. Saving updates scene, character and opening prompts on the server. Unsaved changes are marked clearly.
- Inno Setup 7 is now detected in the common installation directories and uninstall registry entries, in addition to version 6 and an explicit compiler path.
- Installer architecture identifiers use `x64os` (the managed runtime supports x64 Windows only), avoiding the Inno 7 deprecated `x64` warning.
- Windows build script restores the user's starting PowerShell directory after compilation.

## Regression checks

- Backend: `PYTHONPATH=backend pytest -q tests/backend` (42 passed).
- File chooser cancel behavior: `node tests/frontend/test_file_picker_cancel.cjs` (passed; requires frontend TypeScript dependency installed).
- Frontend TypeScript source syntax checked; full Windows installer/GUI must still be tested locally.

## Packaging

From the source root:

```powershell
.\scripts\package_windows.ps1 -InnoCompilerPath 'C:\Program Files\Inno Setup 7\ISCC.exe'
```

This rebuilds `release\Pixelscroll-Setup-0.5.2.exe` and `release\Pixelscroll-Portable-0.5.2.zip` on Windows, provided the required toolchain is installed. Existing project data and managed runtime are stored outside the application directory and should not require reinstallation.

**Release status:** Windows binaries are not built in this source-only patch. Validate the complete rendering pipeline on Windows 11 before distributing publicly.
