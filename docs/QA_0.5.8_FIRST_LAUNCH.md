# 0.5.8 Windows acceptance — installer first launch

Use an existing test installation, NOT your only copy of irreplaceable projects.
Do not delete `%LOCALAPPDATA%\Pixelscroll`; make a project backup first.

1. Confirm Pixelscroll is fully closed and no `Pixelscroll.exe` remains.
2. Build the source using `scripts\package_windows.ps1` and Inno Setup 7.
3. Install `release\Pixelscroll-Setup-0.5.8.exe` over the previous version.
4. Keep **Launch Pixelscroll** checked on Setup's final page.
5. Verify Projects opens with no 500 popup/error banner and displays existing projects.
6. Visit **Local tools** and confirm status loads; if not, click **Retry** and record the message.
7. Open one previous QA project, generate one narration beat and play it.
8. Close the application, reopen from desktop or Start menu, and repeat step 7.
9. In **About**, confirm UI 0.5.8 and Engine 0.5.8; verify executable path.
10. Confirm previous backups, custom style description, and video exports still exist.
11. For a true clean-install test, use a separate Windows user profile or VM.

If a step fails, provide the precise failure and these read-only diagnostics:

```powershell
Get-Content "$env:LOCALAPPDATA\Pixelscroll\Logs\pixelscroll.log" -Tail 100
.\scripts\verify_install.ps1
```

Log entries include `source=inno-postinstall` or `source=shortcut-or-direct`.
The installer environment is the remaining unknown on the user's machine;
none of these automated tests reproduces it.
