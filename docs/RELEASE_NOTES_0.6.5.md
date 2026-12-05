# Pixelscroll 0.6.5 — workflow and reliability (source candidate)

## Changes
- Script JSON file picker and drop target, with parsing/shape checks, editable preview, existing paste flow and explicit append confirmation. Existing projects are not replaced by imports.
- Resolve packaged script templates from the PyInstaller resource root. The previous source-tree lookup did not match the bundled `prompts/` directory.
- Saved style import and export using `{ "name": "...", "description": "..." }` or an array of these objects. Validate all entries before insertion, skip exact name/content duplicates, suffix conflicting names, never overwrite saved styles or project snapshots.
- Bulk upload: preview ordered filename-to-slot mapping, default to missing slots, explicit replacement mode, advance to earliest missing slot on refresh after upload. On partial failure, stop and show completed count; verify remaining file order before retrying. Server rejects missing-only uploads to a filled slot with HTTP 409. Existing version history is retained.
- Number copied scene prompts using the current absolute slot index (regrouping/reordering can change indices). Default batch size five. Optional sequential workflow requests distinct image outputs, inspection if accessible, selective continuity reference, recovery at first unfinished slot and conditional ZIP export. This is a prompt experiment, not automatic orchestration or guaranteed external behavior.
- Hide FFmpeg render/diagnostic console windows using Windows creation flags. Report joining and final encoding stages before blocking operations. Fine-grained encode progress and memory optimization remain deferred.
- Restore missing public branding PNG/SVG; align version metadata; document future development in `AGENTS.md`.

## Compatibility
No schema migration, narration-engine change, motion-engine change or project format change is intended. Existing story imports remain append-only. Bulk upload mapping uses selected ordering, not an automatic filename parser or content-based duplicate detector. Verify mapping before confirming.

## Validation
- 93 backend tests passed, including new packaged-template, style-import and protected-upload regressions.
- TypeScript compilation and existing file-picker cancellation regression passed.
- Vite production bundling was blocked in the Linux validation environment by the supplied Windows dependency tree missing `@rollup/rollup-linux-x64-gnu`. Install native dependencies on the target machine and run a fresh build.
- Windows installer/portable builds, native file picker/drop, style download and FFmpeg console behavior still require acceptance testing. See `QA_0.6.5_WORKFLOW.md`.

## Deferred
Live percentage during joining/encoding, faster long-form rendering, manifest-based upload ordering, content duplicate detection, automated image-reference selection, and 0.7.0 narration/scrolling features remain in the backlog. The optional procedural prompt needs a controlled manual comparison with ordinary batches of three and five.

## Packaging follow-up
The first Windows build compiled successfully, but PowerShell Compress-Archive failed
with a sharing violation on `pywebview-android.jar` in a staging directory.
Portable packaging now uses Python's standard-library ZIP writer directly against
the build, retries transient I/O failures up to five attempts, checks archive
entries and CRCs, and atomically replaces the final archive after success.
The portable launcher is written only to the ZIP; no build-tree changes are needed.
Use `powershell -ExecutionPolicy Bypass -File .\\scripts\\package_windows.ps1 -ReuseBuild`
to retry packaging without rebuilding. This explicit mode checks the executable
version, icon, source version metadata and required bundle files including the
bundled UI version; it cannot prove source freshness. Use a fresh build after
application changes. Windows packaging must still be verified on the target PC.

**Later follow-up (2026-12-06):** The user reported the optional sequential-generation experiment failed and requested removal. It was retired in the 0.7.0 Alpha 1 cleanup; the standard numbered batch workflow remains.
