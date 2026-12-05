# Windows acceptance — 0.6.5

Use a disposable project or restored backup. Keep existing 0.6.4 installation and user data backed up before upgrading.

- [ ] Build from a clean source checkout; verify version 0.6.5 in About and executable metadata.
- [ ] Test both portable and installed editions; copy all three script prompts without missing-template errors.
- [ ] Choose valid JSON and apply; repeat by drag/drop; reject malformed files; confirm appending to existing beats; paste still works; cancel file picker and reopen.
- [ ] Import one style and a collection, skip exact duplicate, rename same-name different-content style, reject invalid collection without partial insertion. Export one and all, check JSON and reimport into disposable data. Confirm existing project prompts remain unchanged.
- [ ] Create five image slots, fill slots 2 and 4, choose two new files. Confirm default mapping is slots 1 and 3; cancel and ensure nothing uploaded; retry and confirm. Verify next missing slot is 5 and old versions unchanged. Fill final slot; verify missing-only upload is disabled. Enable replacement and verify version history preserved.
- [ ] Try a valid image followed by invalid image bytes; confirm partial success and failure message. Refresh and retry remaining files with verified mapping. Check download-time and filename order. Cancel/reopen picker.
- [ ] Copy scene batches with nonconsecutive missing slots; confirm absolute numbering. Compare standard and experimental prompt modes manually in external image chat. Record actual completion/duplicates/merged pages and manual effort rather than assuming sequential instructions work.
- [ ] Render a short test with narration and subtitles; confirm no stray FFmpeg console and correct stage messages. Render a larger project; verify join and encoding complete. Actual live percentage is deferred.
- [ ] Restore a 0.6.4 backup, inspect images/versions/settings, render and export. Check no changes to private production data.
- [ ] Run existing release verification script and general Windows acceptance checklist. Record build, tests, failures and fixes before tagging release.

**Later follow-up (2026-12-06):** The user reported the optional sequential-generation experiment failed and requested removal. It was retired in the 0.7.0 Alpha 1 cleanup; the standard numbered batch workflow remains.
