$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Venv = Join-Path $Backend '.venv'

# Fail closed: never package a stale frontend when npm/TypeScript/Vite fails.
$UiVersion = (Get-Content (Join-Path $Frontend 'package.json') -Raw | ConvertFrom-Json).version
$BackendConfig = Get-Content (Join-Path $Backend 'app\config.py') -Raw
$InstallerDefinition = Get-Content (Join-Path $Root 'installer\pixelscroll.iss') -Raw
if ($BackendConfig -notmatch ('APP_VERSION\s*=\s*"' + [regex]::Escape($UiVersion) + '"')) {
  throw "Version mismatch: frontend is $UiVersion but backend differs."
}
if ($InstallerDefinition -notmatch ('#define AppVersion "' + [regex]::Escape($UiVersion) + '"')) {
  throw "Version mismatch: frontend is $UiVersion but Inno installer differs."
}


if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw 'Python Launcher is required.' }
py -3.11 --version
if ($LASTEXITCODE -ne 0) { throw "Python 3.11 launcher failed." }
if (-not (Test-Path $Venv)) { py -3.11 -m venv $Venv }
$Python = Join-Path $Venv 'Scripts\python.exe'
& $Python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Python pip upgrade failed." }
& $Python -m pip install -r (Join-Path $Backend 'requirements-build.txt')
if ($LASTEXITCODE -ne 0) { throw "Python build dependencies could not be installed." }

Push-Location $Frontend
try {
  if (-not (Test-Path 'node_modules')) {
    npm install
    if ($LASTEXITCODE -ne 0) { throw 'npm install failed. No package will be created.' }
  }
  $FrontendDist = Join-Path $Frontend 'dist'
  if (Test-Path $FrontendDist) { Remove-Item $FrontendDist -Recurse -Force }
  npm run build
  if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed. Refusing to package stale UI assets.' }
  if (-not (Test-Path (Join-Path $FrontendDist 'index.html'))) {
    throw 'Frontend build did not produce index.html. Refusing to package stale assets.'
  }
  # Vite normally copies public assets into dist, but some local build states or
  # custom public-dir settings may omit the SVG mark. Restore it from the
  # canonical branding asset before PyInstaller collects the frontend folder.
  $BrandMarkSource = Join-Path $Root 'assets\branding\pixelscroll-mark.svg'
  $BrandMarkTarget = Join-Path $FrontendDist 'pixelscroll-mark.svg'
  $BrandMarkMissing = -not (Test-Path -LiteralPath $BrandMarkTarget -PathType Leaf)
  if (-not $BrandMarkMissing) {
    $BrandMarkMissing = (Get-Item -LiteralPath $BrandMarkTarget).Length -le 0
  }
  if ($BrandMarkMissing) {
    if (-not (Test-Path -LiteralPath $BrandMarkSource -PathType Leaf)) {
      throw 'Pixelscroll SVG mark is missing from both the frontend build and assets/branding.'
    }
    Copy-Item -LiteralPath $BrandMarkSource -Destination $BrandMarkTarget -Force
    Write-Host 'Restored Pixelscroll SVG mark into the frontend bundle.' -ForegroundColor Cyan
  }
  $BuildInfo = @{ ui_version = $UiVersion; built_at_utc = [DateTime]::UtcNow.ToString('o') } | ConvertTo-Json
  # Windows PowerShell 5.1 writes a UTF-8 BOM by default; keep JSON clean.
  [System.IO.File]::WriteAllText((Join-Path $FrontendDist 'build-info.json'), $BuildInfo, [System.Text.UTF8Encoding]::new($false))
  Write-Host "Frontend $UiVersion freshly built and verified." -ForegroundColor Cyan

  Set-Location $Backend
  $Dist = Join-Path $Backend 'dist\Pixelscroll'
  if (Test-Path $Dist) { Remove-Item $Dist -Recurse -Force }
  $AddData = "$(Join-Path $Frontend 'dist');frontend/dist"
  $PromptData = "$(Join-Path $Root 'prompts');prompts"
  $WorkerData = "$(Join-Path $Backend 'worker');worker"
  $BrandIcon = Join-Path $Root 'assets\branding\pixelscroll.ico'
  $VersionedBrandIcon = Join-Path $Root ('assets\branding\pixelscroll-' + $UiVersion + '.ico')
  $IconData = "$VersionedBrandIcon;branding"
  if (-not (Test-Path -LiteralPath $BrandIcon -PathType Leaf) -or -not (Test-Path -LiteralPath $VersionedBrandIcon -PathType Leaf)) {
    throw 'Brand icon missing. Cannot build a Windows executable with generic placeholder icon.'
  }
  $VersionFile = Join-Path $Backend 'Pixelscroll-version-info.txt'
  & $Python (Join-Path $Root 'scripts\generate_version_info.py') --version $UiVersion --output $VersionFile
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $VersionFile)) {
    throw 'Could not generate Windows executable version metadata.'
  }
  & $Python -m PyInstaller --noconfirm --clean --onedir --windowed `
    --name Pixelscroll `
    --icon $BrandIcon `
    --version-file $VersionFile `
    --paths $Backend `
    --add-data $AddData `
    --add-data $PromptData `
    --add-data $WorkerData `
    --add-data $IconData `
    --collect-all webview `
    --collect-all uvicorn `
    desktop.py
  if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed. No package will be created.' }
  if (-not (Test-Path (Join-Path $Dist 'Pixelscroll.exe'))) { throw 'PyInstaller did not create Pixelscroll.exe.' }
  # Verify PyInstaller actually embedded the freshly built frontend and audio worker.
  # Never repackage an incomplete onedir build, even if the .exe exists.
  $RequiredBundleFiles = @(
    '_internal\frontend\dist\index.html',
    '_internal\frontend\dist\build-info.json',
    '_internal\frontend\dist\favicon.ico',
    '_internal\frontend\dist\pixelscroll-mark.svg',
    ('_internal\branding\pixelscroll-' + $UiVersion + '.ico'),
    '_internal\worker\audio_worker.py',
    '_internal\prompts\storyteller.txt',
    '_internal\prompts\explainer.txt',
    '_internal\prompts\comic.txt'
  )
  foreach ($relative in $RequiredBundleFiles) {
    $candidate = Join-Path $Dist $relative
    if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
      throw "Desktop package is missing a required asset: $relative"
    }
  }
  & $Python (Join-Path $Root 'scripts\verify_windows_icon.py') (Join-Path $Dist 'Pixelscroll.exe')
  if ($LASTEXITCODE -ne 0) { throw 'The Windows executable does not contain a valid embedded application icon.' }
  $BundledBuildInfo = Get-Content -LiteralPath (Join-Path $Dist '_internal\frontend\dist\build-info.json') -Raw | ConvertFrom-Json
  if ($BundledBuildInfo.ui_version -ne $UiVersion) {
    throw "Bundled frontend version $($BundledBuildInfo.ui_version) does not match $UiVersion."
  }

} finally {
  Pop-Location
}

Write-Host 'Desktop build created in backend\dist\Pixelscroll.' -ForegroundColor Green
Write-Host 'Run the Windows acceptance checklist before distributing a public release.' -ForegroundColor Yellow
