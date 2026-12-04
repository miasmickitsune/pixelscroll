# Pixelscroll 0.5.1 — Interface refinement and Windows packaging fix

## Interface changes

- Simplified the main navigation to Projects, Local tools and About.
- Removed the non-functional workspace selector and profile avatar.
- Removed repeated local-environment status labels.
- Replaced the promotional dashboard hero, statistic tiles and workflow ribbon with a compact project library.
- Removed the non-interactive project overview note and repeated local-storage copy in the create dialog.
- Renamed Settings to Local tools because this page currently contains runtime management rather than general preferences.
- Removed the informational-only Privacy & Storage card.
- Moved system diagnostics and the data directory path into About.
- Kept the real project workflows, backup/restore, legacy import and all three project formats.

## Windows packaging

- Inno Setup detection now checks PATH, `INNO_SETUP_HOME`, the Windows uninstall registry entries, and common Program Files locations.
- Added `-InnoCompilerPath` for custom installations.
- The portable ZIP is created before installer compilation, so an Inno Setup problem does not block the portable build.
- Installer compilation now checks the compiler exit code and verifies the expected output file.
- Clarified the Windows acceptance-checklist message: it is a release-distribution reminder, not a build blocker.

## Version

Pixelscroll 0.5.1 development preview. Windows 11 acceptance testing remains required before public distribution.
