# 0.7.0 Alpha 1 — Narration controls

Development build, not stable. Numeric version 0.7.0 used for Windows packaging; do not tag the final release yet. Based on 0.6.5 plus packaging follow-up, which passed 29 user-reported Windows checks. Alpha 1 passed all 11 user-reported Windows acceptance checks on 2026-12-06. The separate sequential-generation experiment was reported unsuccessful and is retired in the follow-up cleanup.

- Project narrator speed 0.5–2.0×, defaults to 1.0 for older projects.
- Single narrator and multi-voice fallback use this speed; existing explicitly voiced character overrides keep their absolute speed.
- Audition current voice and speed with custom text (up to 500 characters), from project setup and multi-voice character editor. Samples are disposable WAV responses, not project assets. Managed runtime shares inference lock with production; timeout 180 seconds.
- Existing audio signatures include speed, so changing effective settings makes tracks stale without deleting WAV files. Individual beat generation already exists.
- No database schema change, no scroll, mastering, pronunciation or pause implementation yet.

## Windows acceptance
1. Back up projects; build normally (not -ReuseBuild). Confirm 0.7.0 and existing projects.
2. Existing single narrator audio remains current at 1.0; change to 0.9, save, confirm tracks stale; generate one beat and listen. Revert and regenerate as needed.
3. Multi voice: explicitly voiced characters retain saved speed; unassigned or inherited narrator uses project speed. Verify audio status accordingly.
4. Audition Onyx at 1.0 and 0.9 using identical text; play both, confirm custom text; check no beats or audio files change. Try character audition and inherited voice. Test missing runtime and unavailable voice error.
5. Render short test and confirm playback. Test existing installer/portable packaging.
6. Follow-up cleanup: confirm the experimental sequential checkbox is absent and standard numbered batch copying still works.

## Automated validation
106 backend tests passed in the development environment, TypeScript compilation passed using the existing dependency tree. Kokoro worker tests use a synthetic stub, not real speech. Windows packaging and real audio playback passed according to the user’s Alpha 1 acceptance report. Vite production build was not run in the original development environment. The subsequent experiment-removal cleanup requires its own frontend smoke test.
