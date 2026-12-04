# Read-only check. Does not modify managed runtime or project data.
$ErrorActionPreference = 'Continue'
$Runtime = Join-Path $env:LOCALAPPDATA 'Pixelscroll\Runtime'
$Python = Join-Path $Runtime 'audio-env\Scripts\python.exe'
$Cfg = Join-Path $Runtime 'audio-env\pyvenv.cfg'
Write-Host "Narration launcher: $Python" -ForegroundColor Cyan
Write-Host "Launcher exists: $(Test-Path -LiteralPath $Python)"
if (Test-Path -LiteralPath $Cfg) {
  Write-Host 'Narration environment configuration:' -ForegroundColor Cyan
  Get-Content -LiteralPath $Cfg | Select-Object -First 14
}
Write-Host 'Installed managed Python directories:' -ForegroundColor Cyan
$Managed = Join-Path $Runtime 'python'
if (Test-Path -LiteralPath $Managed) {
  Get-ChildItem -LiteralPath $Managed -Directory -ErrorAction Continue |
    Select-Object Name, LinkType, Target | Format-Table -AutoSize
}
if (Test-Path -LiteralPath $Python) {
  Write-Host 'Actual launcher test:' -ForegroundColor Cyan
  & $Python -I -c "import sys; print('Python:', sys.version); print('Prefix:',sys.prefix); print('Base:',sys.base_prefix)" 2>&1
  Write-Host "Launcher exit code: $LASTEXITCODE"
}
