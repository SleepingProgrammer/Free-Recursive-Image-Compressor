$ErrorActionPreference = "Stop"
$ProjectDir = $PSScriptRoot

Write-Host "=== Image Compressor Build ===" -ForegroundColor Cyan

# Ensure PyInstaller is available
if (-not (python -m PyInstaller --version 2>$null)) {
    Write-Host "Installing PyInstaller..." -ForegroundColor Yellow
    python -m pip install pyinstaller
}

# Install project dependencies
Write-Host "Installing dependencies..." -ForegroundColor Yellow
python -m pip install -r "$ProjectDir\requirements.txt" --quiet

# Clean previous build artifacts
Write-Host "Cleaning previous build..." -ForegroundColor Yellow
Remove-Item -Recurse -Force "$ProjectDir\build" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$ProjectDir\dist"  -ErrorAction SilentlyContinue

# Build
Write-Host "Building .exe..." -ForegroundColor Yellow
python -m PyInstaller "$ProjectDir\compress_images.spec" --distpath "$ProjectDir\dist" --workpath "$ProjectDir\build"

if ($LASTEXITCODE -ne 0) {
    Write-Host "Build failed." -ForegroundColor Red
    exit 1
}

$Exe = "$ProjectDir\dist\compress_images.exe"
$Size = [math]::Round((Get-Item $Exe).Length / 1MB, 1)
Write-Host ""
Write-Host "Done: dist\compress_images.exe  ($Size MB)" -ForegroundColor Green
