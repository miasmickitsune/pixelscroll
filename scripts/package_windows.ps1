[CmdletBinding()]
param(
  [string]$InnoCompilerPath = '',
  [switch]$ReuseBuild
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Version = (Get-Content -LiteralPath (Join-Path $Root 'frontend\package.json') -Raw | ConvertFrom-Json).version
$Dist = Join-Path $Root 'backend\dist\Pixelscroll'
$Release = Join-Path $Root 'release'

# Default to a fresh build. Reuse is explicit and checks bundle metadata.
if (-not $ReuseBuild) {
  & (Join-Path $PSScriptRoot 'build_windows.ps1')
}
$Exe = Join-Path $Dist 'Pixelscroll.exe'
$Python = Join-Path $Root 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Exe -PathType Leaf)) {
  throw 'Pixelscroll.exe is missing. Run packaging without -ReuseBuild.'
}
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
  throw 'Build Python environment is missing. Run packaging without -ReuseBuild.'
}
if ($ReuseBuild) {
  $exeVersion = (Get-Item -LiteralPath $Exe).VersionInfo.ProductVersion
  if ($exeVersion -ne "$Version.0") {
    throw "Existing executable version $exeVersion does not match $Version.0. Rebuild first."
  }
  $BackendConfig = Get-Content -LiteralPath (Join-Path $Root 'backend\app\config.py') -Raw
  $InstallerDefinition = Get-Content -LiteralPath (Join-Path $Root 'installer\pixelscroll.iss') -Raw
  if ($BackendConfig -notmatch ('APP_VERSION\s*=\s*"' + [regex]::Escape($Version) + '"') -or
      $InstallerDefinition -notmatch ('#define AppVersion "' + [regex]::Escape($Version) + '"')) {
    throw 'Source version metadata differs. Rebuild first.'
  }
  & $Python (Join-Path $PSScriptRoot 'verify_windows_icon.py') $Exe
  if ($LASTEXITCODE -ne 0) { throw 'Existing build icon verification failed.' }
  Write-Host "Reusing existing $Version desktop build (source freshness not checked)." -ForegroundColor Cyan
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

# Do not copy the build to a second tree or mutate it with a portable launcher.
# The Python builder retries transient I/O errors, checks ZIP CRCs and only
# replaces the final ZIP after success.
if (Test-Path -LiteralPath $ChecksumFile) { Remove-Item -LiteralPath $ChecksumFile -Force }
& $Python (Join-Path $PSScriptRoot 'build_portable.py') --dist $Dist --output $Portable --version $Version
if ($LASTEXITCODE -ne 0) {
  throw 'Portable ZIP creation failed. Close any running build or file viewer and retry with -ReuseBuild.'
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
