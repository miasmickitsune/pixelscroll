# Pixelscroll 0.5.8 — Installer startup hardening

## Scope

This is a startup-stability update built from the complete 0.5.7 source.
The existing camera motion renderer, all transitions, project formats,
image upload workflow, backup format, and narration model remain unchanged.

## Changes

- Inno Setup postinstall launches through ShellExecute with original-user
  credentials and no `WaitForInputIdle` dependency. A `--from-installer`
  launch marker is logged to distinguish this path from a desktop shortcut.
- Native startup requires `/api/health` and `/api/projects` but does not block
  the window on the optional `/api/system/runtime` inventory check.
- Runtime inventory tolerates Windows filesystem/reparse-point errors when
  inspecting uv, FFmpeg, or persisted installer state. It reports missing
  components instead of crashing the API.
- A single targeted retry handles the known quick uv trampoline or Windows
  untrusted-mount-point launch error; unrelated failures remain actionable.
- The frontend isolates transient runtime-inventory failures to the Local
  tools page, where a Retry button is available, rather than showing an
  unrelated global error over the project workspace.

## Acceptance boundary

Windows first-launch behavior is **not certified** by Linux backend tests.
A tester must install over 0.5.7, select the installer `Launch Pixelscroll`
checkbox, verify Projects and Local tools, generate one narration, and
then verify shortcut relaunch. Repeat on a clean Windows user profile.

## Later enhancements (deferred, not implemented here)

- Reusable, named custom art-style library (planned 0.6.0; migrate existing
  per-project custom descriptions without data loss).
- Optional alternative scene transitions such as slide/wipe or differing
  camera moves for a more dynamic YouTube style. No change requested to the
  current crossfade and smooth-camera defaults; the tested renderer stays put.
