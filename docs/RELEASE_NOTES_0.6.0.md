# Pixelscroll 0.6.0 — Reusable named art styles

## Changes
- Add local, cross-project saved art-style library with create, rename/edit, duplicate, delete and selection in Images → Style & setup.
- Migrate unique, non-default custom art directions already stored in projects into the library once. Existing project settings and assets remain untouched.
- Applying a named style saves a **copy** of the description in the project. Changing/deleting a library style cannot modify existing project prompts or backups.
- Keep the 0.5.7 camera renderer, video transitions and production pipeline unchanged.
- Keep Inno Setup's unreliable post-install **Launch Pixelscroll** control removed. Start Menu and optional desktop shortcuts remain.
- Align frontend, backend, installer and portable package versions to 0.6.0.

## Storage and compatibility
The shared library is stored in the application's `catalog.sqlite` alongside the project catalog (per-user or portable storage). Per-project `.pixelscroll` backups preserve the applied description, not the entire shared library. Existing 0.5.x projects need no destructive migration and remain readable by 0.6.0.

## Validation limits
Backend automated regression tests pass. TypeScript files parse successfully, but a complete npm frontend production build and a Windows installer compile must be performed on Windows. This is a development preview, not a public release candidate.
