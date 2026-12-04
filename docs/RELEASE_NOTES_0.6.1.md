# Pixelscroll 0.6.1 — Release candidate source (stability-only)

## Changes
- No changes to Storyteller, Explainer, Comic dub, saved art styles, narration, camera movement, transitions or video generation.
- Package a portable launcher **only** in the portable ZIP, not in the installed PyInstaller folder. This prevents accidental creation of portable user data within the installed application directory.
- Require packaged UI, build-info, audio worker and prompt templates to exist before accepting a PyInstaller build.
- Add release archive inspection, version validation and SHA-256 manifest generation; detect stale installers before compilation.
- Keep the Inno Setup post-install **Launch Pixelscroll** option removed. Installed application opens via Start Menu or desktop shortcut.
- Add a concise Windows release-candidate QA plan.

## Compatibility
Upgrading 0.6.0 to 0.6.1 preserves projects, catalog.sqlite, custom styles, assets, managed runtimes and backups under the user's separate application data root. No database migration is required.

## Validation boundary
Source and automated backend tests are tested in a Linux environment. Real Windows 10/11 x64 clean installation, installer upgrades, WebView2 setup, narration downloads, and portable relocation must pass before distribution. This release candidate is **not a signed public release**.
