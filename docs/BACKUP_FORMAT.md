# Pixelscroll project backup format

A `.pixelscroll` file is a ZIP64 archive with a versioned manifest. It is intended to make a project portable between folders and Windows PCs.

## Contents

- `manifest.json` — project identity, title, genre, narration mode and timestamps.
- `project.sqlite` — a consistent SQLite snapshot created with SQLite's backup API.
- `characters/` — character reference sheets and related assets.
- `audio/` — generated narration files.
- `images/` — active and historical illustration versions.
- `video/` — final exports and project-owned video assets.
- `chatgpt_style.txt` — project art-style instructions, when present.
- `archive_manifest.json` — archive format version and SHA-256 checksums for every other file.

Temporary render clips and cache folders are excluded. Video exports are included by default and can be excluded through the API's `include_exports=false` option.

## Restore validation

Before a restored project is registered, Pixelscroll:

1. Checks the ZIP structure and archive size limits.
2. Rejects absolute paths, parent traversal, symbolic links, Windows-incompatible paths and duplicate case-insensitive paths.
3. Extracts into a temporary directory inside the project library.
4. Verifies the complete file list and SHA-256 checksums.
5. Validates the project manifest and SQLite integrity/schema.
6. Assigns a fresh project ID if the original ID already exists in the library.
7. Moves the validated project into the library and registers it in the catalogue.

The checksum manifest detects accidental corruption; it is not a cryptographic signature and does not prove who created an archive. Restore only backups from sources you trust.
