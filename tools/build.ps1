# Build MCUKeys Desktop into a single windowed executable.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

$python = Join-Path $root ".venv\Scripts\python.exe"
$pip = Join-Path $root ".venv\Scripts\pip.exe"

& $python -m pip install --upgrade pip
& $pip install --upgrade -e ".[flash]" pyinstaller

& $python -m PyInstaller --noconfirm --clean mcukeys.spec

Write-Host ""
Write-Host "Built $root\dist\MCUKeys.exe"
Write-Host "Run it as administrator so Windows exposes the FIDO HID interface."
