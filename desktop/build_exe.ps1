$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "1/3 Building React frontend..." -ForegroundColor Cyan
Push-Location frontend
npm run build
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Host "2/3 Running PyInstaller onefile build..." -ForegroundColor Cyan
Stop-Process -Name ClipSlicer,AutoTTVideo -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 600
& "$Root\backend\.venv\Scripts\pyinstaller.exe" --clean --noconfirm "$Root\desktop\ClipSlicer.spec"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$ExePath = Join-Path $Root "dist\ClipSlicer.exe"
if (-not (Test-Path $ExePath)) {
    Write-Error "Build finished without producing $ExePath"
    exit 1
}

$SizeMB = [math]::Round((Get-Item $ExePath).Length / 1MB, 1)
Write-Host "3/3 Done: $ExePath ($SizeMB MB)" -ForegroundColor Green
