Pixelscroll 0.6.3 — Installer Assets Hotfix

Purpose:
The 0.6.3 project-thumbnail patch updated installer/pixelscroll.iss but did not include
its referenced assets/branding files. This hotfix restores those files at the project root.

Apply:
1. Close Pixelscroll.
2. Extract this ZIP into the Pixelscroll source root (the folder containing backend, frontend,
   installer, scripts, and release). Preserve the ZIP's folder structure and overwrite if asked.
3. Confirm these files exist:
   assets\branding\installer-wizard.bmp
   assets\branding\installer-small.bmp
   assets\branding\pixelscroll.ico
4. Your frontend, PyInstaller app, and portable ZIP have already built successfully. To avoid
   rebuilding them, compile only the installer:

   & "C:\Program Files\Inno Setup 7\ISCC.exe" ".\installer\pixelscroll.iss"

5. Then regenerate checksums and verify:

   $names = @("Pixelscroll-Portable-0.6.3.zip", "Pixelscroll-Setup-0.6.3.exe")
   $manifest = foreach ($name in $names) {
       $file = Join-Path ".\release" $name
       if (-not (Test-Path -LiteralPath $file)) { throw "Missing release file: $file" }
       $hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
       "$hash  $name"
   }
   $manifest | Set-Content ".\release\Pixelscroll-0.6.3-SHA256.txt" -Encoding Ascii
   .\scripts\verify_release.ps1

No application code, project data, or runtime files are changed by this hotfix.
