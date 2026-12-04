# Run after installation to confirm which executable the Desktop shortcut launches.
$ErrorActionPreference = 'Stop'
$Wsh = New-Object -ComObject WScript.Shell
$Shortcuts = @(
  (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Pixelscroll.lnk'),
  (Join-Path $env:PUBLIC 'Desktop\Pixelscroll.lnk'),
  (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Pixelscroll\Pixelscroll.lnk')
) | Select-Object -Unique
foreach ($Shortcut in $Shortcuts) {
  if (-not (Test-Path $Shortcut)) { continue }
  $Link = $Wsh.CreateShortcut($Shortcut)
  Write-Host "Shortcut: $Shortcut"
  Write-Host "  Target: $($Link.TargetPath)"
  Write-Host "  Exists: $(Test-Path -LiteralPath $Link.TargetPath)"
  Write-Host ""
}
$Expected = Join-Path $env:LOCALAPPDATA 'Programs\Pixelscroll\Pixelscroll.exe'
Write-Host "Standard installed executable: $Expected"
Write-Host "Found: $(Test-Path -LiteralPath $Expected)"
Write-Host ""
Write-Host 'In Pixelscroll > About, confirm UI and Engine both show 0.6.1 and inspect RUNNING EXECUTABLE.'
