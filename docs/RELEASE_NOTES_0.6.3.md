# Pixelscroll 0.6.3 — Project thumbnails

- Add or replace project thumbnails from the library or project workspace.
- Remove thumbnails from an opened project.
- Accept PNG, JPEG, and WebP, with a 10 MB upload limit. Images are normalized to a project-local WebP (max 1600×900) for efficient cards.
- Project backups and restored copies include the thumbnail. Old projects need no migration.
- The existing built-in artwork remains the fallback when no thumbnail is set.
- Canceling the image picker does not mark a project as uploading.
- No changes to rendering, narration, settings, or the project database schema.

Validation: 89 backend tests passed, including thumbnail lifecycle and backup/restore. TypeScript syntax parsing succeeded; full npm production and Windows installer builds require validation on the Windows machine.
