# Windows 11 acceptance checklist — Pixelscroll 0.5.3

This checklist is mandatory before publishing an installer. The current automated checks run on Linux and cannot validate WebView2, the Windows runtime downloads, or the Inno Setup package.

## Build the Windows packages

On a clean Windows 10/11 x64 machine:

1. Install Python 3.11, Node.js 20+, and Inno Setup 6 or 7.
2. Open PowerShell in the Pixelscroll source folder.
3. Run:

   ```powershell
   .\scripts\package_windows.ps1
   ```

4. Confirm the portable ZIP exists under `release/`.
5. Confirm the Inno Setup installer exists under `release/`.
6. Confirm `backend\dist\Pixelscroll\_internal\worker\audio_worker.py` is included in the PyInstaller output.

## First launch and runtime setup

- [ ] Launch the portable edition from a folder path containing spaces.
- [ ] Confirm the native window opens and the Projects library loads.
- [ ] Confirm the Projects library opens without decorative setup banners or profile controls.
- [ ] Open **Local tools** and start **Install local tools**.
- [ ] Confirm the setup progress changes and the log updates.
- [ ] Confirm uv 0.13.8 is installed and its SHA-256 is accepted.
- [ ] Confirm managed Python 3.11 is installed under the active data root and is not registered system-wide.
- [ ] Confirm the separate `audio-env` is created in relocatable mode.
- [ ] Confirm CPU-only PyTorch 2.14.1 and Kokoro 0.9.4 install without administrator access.
- [ ] Confirm the American English Kokoro smoke test generates a valid WAV.
- [ ] Confirm the Hugging Face model cache is stored under `Models/HuggingFace`.
- [ ] Confirm the current FFmpeg Essentials archive is downloaded and its matching SHA-256 is verified.
- [ ] Confirm `ffmpeg.exe` and `ffprobe.exe` are present under `Runtime/ffmpeg/<version>/bin`.
- [ ] Confirm Settings shows all required local components as installed.
- [ ] Confirm the runtime manifest records the exact versions and hashes.

## Production workflow

- [ ] Create a Storyteller project and complete script, character, image, narration and video stages.
- [ ] Create an Explainer project and confirm single-narrator defaults.
- [ ] Create a Comic dub project and confirm page grouping and multi-voice workflow.
- [ ] Generate narration for multiple beats; confirm audio is created by the separate managed Python process.
- [ ] Run narration in two different projects; confirm the shared inference lock serializes the worker.
- [ ] Pause a narration job; confirm it pauses after the current beat and can resume.
- [ ] Force one beat to fail; confirm the rest of the job reports useful per-beat errors.
- [ ] Click **Make video** (combined narration + render) with the managed Kokoro runtime installed; confirm no `StageContext` errors and verify the job completes.
- [ ] Choose **Custom style** in Images, enter and save a unique art description, then verify it appears in the opening message, character-sheet prompts and scene prompts after leaving and reopening the tab.
- [ ] Edit a built-in style description; verify the selector changes to **Custom style** and the custom draft can be restored after previewing another preset.
- [ ] Export a 1920×1080 MP4 with subtitles and confirm the libass filter and libx264 encoder are available.
- [ ] Confirm preview and download work inside the desktop window.
- [ ] Confirm project backup and restore work with and without final exports.
- [ ] Import a real previous-version project ZIP and compare its character sheets, image versions, narration and final export with the original.

## Portable and installed editions

- [ ] Close the portable app and move the entire extracted folder, including `UserData`, to a different drive/path.
- [ ] Launch it again and confirm the relocatable narration environment, FFmpeg and projects are still detected.
- [ ] Install the Inno Setup edition and confirm its data root is `%LOCALAPPDATA%\Pixelscroll`.
- [ ] Create a project and a backup in the installed edition.
- [ ] Uninstall the application and confirm user project data remains in `%LOCALAPPDATA%\Pixelscroll`.
- [ ] Reinstall and confirm the existing project library is detected.
- [ ] Confirm the portable edition and installed edition do not share project data or runtime folders.

## Desktop and reliability

- [ ] Confirm Microsoft Edge WebView2 Runtime is present on Windows 11.
- [ ] Test native file picker, image upload, backup restore and browser download.
- [ ] In **Characters**, click **Sheet** for any character and cancel the file chooser (including with Escape); confirm it still says **Sheet**, then select a valid image and confirm **Uploading…** appears only during the actual upload and resets afterward.
- [ ] In **Images**, cancel **Upload sheet**, **Upload image**, and **Choose images**; confirm none show an uploading/busy state and that each can reopen the file chooser immediately.
- [ ] Test window close while a production job is running; confirm the user receives the close warning.
- [ ] Confirm an interrupted setup is detected and can be retried.
- [ ] Confirm an interrupted narration job is marked correctly after relaunch.
- [ ] Confirm active jobs prevent runtime repair and project deletion.
- [ ] Confirm logs are written under the active data root's `Logs` folder.
- [ ] Check CPU and memory use during long narration and video rendering.
- [ ] Test a low-memory device and a machine without a discrete GPU.

## Release decision

Do not publish the build as release-ready until all critical items above pass on a real Windows 11 x64 machine. Record the Windows version, device CPU/RAM, exact runtime manifest, installer version, test results and any failures.
