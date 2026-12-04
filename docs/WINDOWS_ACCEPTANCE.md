# Windows 11 acceptance checklist

Run this checklist on a clean Windows 11 machine before distributing a release.

## Installation and launch

- [ ] Install the current Microsoft WebView2 runtime or verify the installer handles its absence.
- [ ] Run the installer as a standard user.
- [ ] Launch Pixelscroll from Start Menu and desktop shortcuts.
- [ ] Confirm the app opens without a console window.
- [ ] Confirm the app exits cleanly and does not leave a local server process behind.
- [ ] Install a second version over an existing version and confirm user projects remain intact.
- [ ] Uninstall and verify the user is not silently stripped of project data.

## Project foundation

- [ ] Create Storyteller, Explainer and Comic dub projects.
- [ ] Verify Explainer defaults to single narrator and Comic defaults to three beats per image.
- [ ] Edit project settings, close the app and confirm settings persist.
- [ ] Confirm project folders are stored in the correct installed or portable data location.

## Backup and restore

- [ ] Create a backup containing character sheets, images, audio and a video export.
- [ ] Create a second backup without video exports.
- [ ] Restore a backup into the same library and confirm a new project ID is assigned.
- [ ] Restore a backup to a different Windows user profile or PC.
- [ ] Attempt to restore a corrupted archive and confirm it is rejected without changing the library.
- [ ] Confirm a large backup streams to disk rather than being held entirely in browser memory.

## Desktop integrations

- [ ] Test native file picker and bulk image selection.
- [ ] Test clipboard prompt copying.
- [ ] Test backup download and video export download.
- [ ] Test window resizing and minimum window dimensions.

## Runtime and media

- [ ] Test first-run dependency downloads, retry and resume.
- [ ] Test Kokoro inference with the pinned Python 3.11 runtime and English voices.
- [ ] Test out-of-dictionary words and confirm whether `espeak-ng` is needed.
- [ ] Verify FFmpeg includes `libass` and `libx264`.
- [ ] Render a short project with intro, three grouped beats and outro.
- [ ] Verify subtitle placement, audio synchronization, crossfades and total duration.
- [ ] Regenerate one beat narration and confirm unchanged beats are not regenerated.
- [ ] Edit a beat after generating narration and confirm the old audio is marked out of date.
- [ ] Close the app during a render and verify the job is marked interrupted on next launch and can be rerun using cached work.
