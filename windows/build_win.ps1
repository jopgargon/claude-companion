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

curl.exe -fsSL --retry 3 -o $zipPath "https://github.com/XTLS/Xray-core/releases/latest/download/Xray-windows-64.zip"
if ($LASTEXITCODE -ne 0) { throw "Failed to download Xray-windows-64.zip" }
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
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
& $py -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install requirements failed" }

Write-Host "=== [4/4] Building ClaudeCompanion.exe via PyInstaller ==="
if (Test-Path "build") { Remove-Item "build" -Recurse -Force }
if (Test-Path "dist") { Remove-Item "dist" -Recurse -Force }

& $py -m PyInstaller --noconfirm --clean "ClaudeCompanion.spec"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

$builtExe = Join-Path $PSScriptRoot "dist\ClaudeCompanion.exe"
if (-not (Test-Path $builtExe)) { throw "Expected $builtExe was not produced" }

$outExe = Join-Path $PSScriptRoot "dist\ClaudeCompanion-Windows-x64.exe"
Copy-Item -Path $builtExe -Destination $outExe -Force
Write-Host "Build complete: $outExe"
