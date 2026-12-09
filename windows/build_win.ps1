param(
    [switch]$CI
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$env:PYTHONHOME = $null
$env:PYTHONPATH = $null

Write-Host "=== [1/4] Downloading official Xray-core for Windows x64 ==="
$xrayDir = Join-Path $PSScriptRoot "vendor\xray"
New-Item -ItemType Directory -Force -Path $xrayDir | Out-Null
$zipPath = Join-Path $env:TEMP "Xray-windows-64.zip"

Invoke-WebRequest -Uri "https://github.com/XTLS/Xray-core/releases/latest/download/Xray-windows-64.zip" -OutFile $zipPath -UseBasicParsing
Expand-Archive -Path $zipPath -DestinationPath $xrayDir -Force
Remove-Item $zipPath -Force -ErrorAction SilentlyContinue

if (-not $CI) {
    Write-Host "=== [2/4] Preparing local Python virtual environment ==="
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        python -m venv .venv
    }
    $py = ".\.venv\Scripts\python.exe"
} else {
    $py = "python"
}

Write-Host "=== [3/4] Installing dependencies ==="
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements.txt

Write-Host "=== [4/4] Building ClaudeCompanion.exe via PyInstaller ==="
if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
if (Test-Path "dist") { Remove-Item "dist" -Recurse -Force }

& $py -m PyInstaller --noconfirm --clean "ClaudeCompanion.spec"

$outExe = Join-Path $PSScriptRoot "dist\ClaudeCompanion-Windows-x64.exe"
Copy-Item -Path (Join-Path $PSScriptRoot "dist\ClaudeCompanion.exe") -Destination $outExe -Force
Write-Host "Build complete: $outExe"
