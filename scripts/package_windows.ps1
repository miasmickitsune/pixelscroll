[CmdletBinding()]
param(
  [string]$InnoCompilerPath = ''
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Version = (Get-Content -LiteralPath (Join-Path $Root 'frontend\package.json') -Raw | ConvertFrom-Json).version
$Dist = Join-Path $Root 'backend\dist\Pixelscroll'
$Release = Join-Path $Root 'release'

# Every distribution comes from one clean build. Fail instead of silently using
# an old frontend bundle or old executable.
& (Join-Path $PSScriptRoot 'build_windows.ps1')
if (-not (Test-Path -LiteralPath (Join-Path $Dist 'Pixelscroll.exe') -PathType Leaf)) {
  throw 'PyInstaller did not create Pixelscroll.exe. Refusing to package.'
}
New-Item -ItemType Directory -Force -Path $Release | Out-Null

function Find-InnoCompiler {
  param([string]$ExplicitPath)
  $candidates = [System.Collections.Generic.List[string]]::new()
  if ($ExplicitPath) { $candidates.Add($ExplicitPath) }
  if ($env:INNO_SETUP_HOME) { $candidates.Add((Join-Path $env:INNO_SETUP_HOME 'ISCC.exe')) }
  $command = Get-Command ISCC.exe -CommandType Application -ErrorAction SilentlyContinue
  if ($command) { $candidates.Add($command.Source) }
  $registryPaths = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1',
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1'
  )
  foreach ($registryPath in $registryPaths) {
    $entry = Get-ItemProperty -LiteralPath $registryPath -ErrorAction SilentlyContinue
    if ($entry -and $entry.InstallLocation) {
      $candidates.Add((Join-Path $entry.InstallLocation 'ISCC.exe'))
    }
  }
  $programFolders = @(${env:ProgramFiles(x86)}, $env:ProgramFiles, (Join-Path $env:LOCALAPPDATA 'Programs')) | Where-Object { $_ }
  foreach ($folder in $programFolders) {
    $candidates.Add((Join-Path $folder 'Inno Setup 7\ISCC.exe'))
    $candidates.Add((Join-Path $folder 'Inno Setup 6\ISCC.exe'))
  }
  foreach ($candidate in ($candidates | Select-Object -Unique)) {
    if (Test-Path -LiteralPath $candidate -PathType Leaf) {
      return (Resolve-Path -LiteralPath $candidate).Path
    }
  }
  return $null
}

$Portable = Join-Path $Release "Pixelscroll-Portable-$Version.zip"
$Installer = Join-Path $Release "Pixelscroll-Setup-$Version.exe"
$ChecksumFile = Join-Path $Release "Pixelscroll-$Version-SHA256.txt"

# Stage a separate portable tree. Do NOT write Pixelscroll-Portable.bat into the
# installer build folder: an installed app must not accidentally launch in
# portable-data mode and create UserData inside Program Files.
$PortableStage = Join-Path $Release ('.portable-stage-' + [guid]::NewGuid().ToString('N'))
try {
  New-Item -ItemType Directory -Path $PortableStage -Force | Out-Null
  Copy-Item -Path (Join-Path $Dist '*') -Destination $PortableStage -Recurse -Force
  $PortableLauncher = @'
@echo off
cd /d "%~dp0"
set "PIXELSCROLL_PORTABLE=1"
start "" "%~dp0Pixelscroll.exe"
exit /b 0
'@
  Set-Content -LiteralPath (Join-Path $PortableStage 'Pixelscroll-Portable.bat') -Value $PortableLauncher -Encoding Ascii
  if (Test-Path -LiteralPath $Portable) { Remove-Item -LiteralPath $Portable -Force }
  Compress-Archive -Path (Join-Path $PortableStage '*') -DestinationPath $Portable -CompressionLevel Optimal
} finally {
  if (Test-Path -LiteralPath $PortableStage) { Remove-Item -LiteralPath $PortableStage -Recurse -Force }
}
Write-Host "Portable package: $Portable" -ForegroundColor Green

# Remove a stale installer for THIS version so failed compilation cannot be
# mistaken for a successful current build.
if (Test-Path -LiteralPath $Installer) { Remove-Item -LiteralPath $Installer -Force }
$IsccPath = Find-InnoCompiler -ExplicitPath $InnoCompilerPath
if ($IsccPath) {
  Write-Host "Compiling Windows installer with: $IsccPath" -ForegroundColor Cyan
  & $IsccPath (Join-Path $Root 'installer\pixelscroll.iss')
  if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed (exit code $LASTEXITCODE)." }
  if (-not (Test-Path -LiteralPath $Installer -PathType Leaf)) {
    throw "Inno Setup reported success but the installer is missing: $Installer"
  }
  Write-Host "Windows installer: $Installer" -ForegroundColor Green
} else {
  Write-Warning 'Inno Setup was not found. Portable ZIP was built, but the Windows installer is missing.'
}

# Confirm archive contents before writing release checksums.
& (Join-Path $PSScriptRoot 'verify_release.ps1') -Version $Version -SkipChecksums

$entries = @()
foreach ($artifact in @($Portable, $Installer)) {
  if (Test-Path -LiteralPath $artifact -PathType Leaf) {
    $hash = (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLowerInvariant()
    $entries += "$hash  $(Split-Path -Leaf $artifact)"
  }
}
Set-Content -LiteralPath $ChecksumFile -Value $entries -Encoding Ascii
Write-Host "SHA-256 manifest: $ChecksumFile" -ForegroundColor Green
& (Join-Path $PSScriptRoot 'verify_release.ps1') -Version $Version
Write-Host 'Packaging checks passed. Clean-install and portable smoke tests are still required before publication.' -ForegroundColor Yellow
