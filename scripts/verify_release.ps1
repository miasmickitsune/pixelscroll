[CmdletBinding()]
param(
  [string]$Version = '',
  [switch]$SkipChecksums
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
if (-not $Version) { $Version = (Get-Content -LiteralPath (Join-Path $Root 'frontend\package.json') -Raw | ConvertFrom-Json).version }
$Dist = Join-Path $Root 'backend\dist\Pixelscroll'
$Release = Join-Path $Root 'release'
$Portable = Join-Path $Release "Pixelscroll-Portable-$Version.zip"
$Installer = Join-Path $Release "Pixelscroll-Setup-$Version.exe"
$Manifest = Join-Path $Release "Pixelscroll-$Version-SHA256.txt"

if (-not (Test-Path -LiteralPath $Portable -PathType Leaf)) { throw "Portable ZIP missing: $Portable" }
if (Test-Path -LiteralPath (Join-Path $Dist 'Pixelscroll-Portable.bat')) {
  throw 'Portable launcher leaked into the installed PyInstaller distribution.'
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead($Portable)
try {
  $names = @($zip.Entries | ForEach-Object { $_.FullName.Replace('\', '/') })
  $required = @(
    'Pixelscroll.exe',
    'Pixelscroll-Portable.bat',
    '_internal/frontend/dist/index.html',
    '_internal/frontend/dist/build-info.json',
    '_internal/frontend/dist/favicon.ico',
    '_internal/frontend/dist/pixelscroll-mark.svg',
    ("_internal/branding/pixelscroll-$Version.ico"),
    '_internal/worker/audio_worker.py',
    '_internal/prompts/storyteller.txt',
    '_internal/prompts/explainer.txt',
    '_internal/prompts/comic.txt'
  )
  foreach ($item in $required) {
    if ($names -notcontains $item) { throw "Portable archive is missing $item" }
  }
  # Only top-level portable data directories are forbidden. Nested package
  # assets such as _internal/pythonnet/runtime are required dependencies.
  foreach ($name in $names) {
    if ($name -match '^(UserData|Projects|Runtime|Models|Logs)/' -or $name -match '(^|/)catalog\.sqlite$') {
      throw "Portable archive contains user data or managed runtime: $name"
    }
  }
  # Compress-Archive on Windows may write entry names with backslashes.
  # ZipArchive.GetEntry requires the *exact original* entry name, so retrieve
  # the entry using the same normalized path used by the required-file check.
  $buildInfoEntry = $null
  foreach ($candidate in $zip.Entries) {
    if ($candidate.FullName.Replace('\', '/') -eq '_internal/frontend/dist/build-info.json') {
      $buildInfoEntry = $candidate
      break
    }
  }
  if ($null -eq $buildInfoEntry) {
    throw 'Portable archive is missing _internal/frontend/dist/build-info.json'
  }
  $stream = $buildInfoEntry.Open()
  try {
    $reader = [System.IO.StreamReader]::new($stream)
    try {
      $info = $reader.ReadToEnd() | ConvertFrom-Json
      if ($null -eq $info -or [string]::IsNullOrWhiteSpace([string]$info.ui_version)) {
        throw 'Portable archive build-info.json has no ui_version.'
      }
      if ($info.ui_version -ne $Version) { throw "Archive UI version $($info.ui_version) differs from $Version" }
    } finally { $reader.Dispose() }
  } finally { $stream.Dispose() }
} finally { $zip.Dispose() }

if (-not $SkipChecksums) {
  if (-not (Test-Path -LiteralPath $Manifest -PathType Leaf)) { throw "Checksum manifest missing: $Manifest" }
  $lines = @(Get-Content -LiteralPath $Manifest | Where-Object { $_.Trim() })
  $files = @($Portable)
  if (Test-Path -LiteralPath $Installer -PathType Leaf) { $files += $Installer }
  if ($lines.Count -ne $files.Count) { throw 'Checksum manifest has an unexpected number of entries.' }
  foreach ($file in $files) {
    $expected = ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()) + '  ' + (Split-Path -Leaf $file)
    if ($lines -notcontains $expected) { throw "SHA-256 mismatch: $file" }
  }
}
if ($SkipChecksums) {
  Write-Host "Release archive for $Version verified (contents and UI version; checksums skipped)." -ForegroundColor Green
} else {
  Write-Host "Release artifacts for $Version verified (archive contents and hashes)." -ForegroundColor Green
}
