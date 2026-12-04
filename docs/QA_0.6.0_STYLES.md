# 0.6.0 Windows QA — Reusable art-style library

Do not uninstall your older Pixelscroll or delete UserData. Apply the source patch to your existing source tree, build and install over 0.5.8.

1. Start from the Start Menu or desktop shortcut; verify About shows UI 0.6.0 / Engine 0.6.0.
2. In an existing project with a custom style, open Images → Style & setup. Verify its exact art-direction description is unchanged; the library should include an `Imported · ...` entry once.
3. Create **QA Watercolor** using Save as new style with a unique description.
4. In a second project, choose the style from My saved styles, then click Save & update prompts. Confirm the copied description is in the image prompt.
5. Edit the saved library description (and optionally rename it); confirm the first and second projects retain their previously saved descriptions.
6. Duplicate QA Watercolor, then delete the duplicate. Confirm both operations work and projects are unchanged.
7. Close and restart the application. Verify the library persists, including any imported style.
8. Backup and restore a project with a selected named style. Confirm the **project's applied style description** survives, regardless of future library edits.
9. Spot-test uploads and an existing video without changing camera/render settings.
10. Run a fresh installer and confirm **no post-install Launch Pixelscroll checkbox** is offered.

**Report PASS/FAIL per item and any actual error.** The complete shared library is *not* included in a single-project .pixelscroll backup; its data lives in the catalog.
