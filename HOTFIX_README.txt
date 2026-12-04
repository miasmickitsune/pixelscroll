Pixelscroll 0.6.4 Packaging Hotfix

Fixes the missing scripts/generate_version_info.py file in the 0.6.4 icon-fix patch.

Apply this ZIP to the ROOT of your existing Pixelscroll source checkout (the folder that contains backend, frontend, installer, and scripts). It only adds the missing build helper; it does not modify project data, application source, or existing release artifacts.

PowerShell 5.1:

    cd C:\path\to\pixelscroll
    Expand-Archive `
      "$env:USERPROFILE\Downloads\Pixelscroll-v0.6.4-Packaging-Hotfix.zip" `
      -DestinationPath (Get-Location).Path `
      -Force

    Test-Path .\scripts\generate_version_info.py

The test should return True. Then rerun the same package_windows.ps1 command you used previously. The build will regenerate the frontend and executable. Do not manually copy the generated version-info text file; the build script creates it.
