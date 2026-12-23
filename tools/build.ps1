# Build MCUKeys Desktop into a single windowed executable.
param(
    # Build the smaller variant without the optional esptool/pyserial packages.
    # RP2040/RP2350 UF2 flashing still works; ESP32 serial flashing is disabled.
    [switch]$NoFlash,
    # Optional copy destination for the finished executable.
    [string]$OutputPath = ""
)

$ErrorActionPreference = "Stop"

$callerDir = (Get-Location).Path
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

$python = Join-Path $root ".venv\Scripts\python.exe"
$pip = Join-Path $root ".venv\Scripts\pip.exe"

# Native tools write progress and deprecation warnings to stderr; treat only
# their exit codes as failures rather than letting PowerShell stop on stderr.
$ErrorActionPreference = "Continue"
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
& $pip install --upgrade -e ".[flash]" pyinstaller
if ($LASTEXITCODE -ne 0) { throw "dependency installation failed" }

if ($NoFlash) {
    $env:MCUKEYS_BUNDLE_FLASH = "0"
} else {
    Remove-Item Env:MCUKEYS_BUNDLE_FLASH -ErrorAction SilentlyContinue
}

& $python -m PyInstaller --noconfirm --clean mcukeys.spec
$buildCode = $LASTEXITCODE
$ErrorActionPreference = "Stop"
if ($buildCode -ne 0) { throw "PyInstaller build failed with exit code $buildCode" }

if ($OutputPath) {
    $resolved = if ([System.IO.Path]::IsPathRooted($OutputPath)) {
        $OutputPath
    } else {
        Join-Path $callerDir $OutputPath
    }
    $destination = [System.IO.Path]::GetFullPath($resolved)
    $parent = Split-Path -Parent $destination
    if ($parent) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    Copy-Item -Path (Join-Path $root "dist\MCUKeys.exe") -Destination $destination -Force
    Write-Host ""
    Write-Host "Built $destination"
} else {
    Write-Host ""
    Write-Host "Built $root\dist\MCUKeys.exe"
}

if ($NoFlash) {
    Write-Host "Variant: without esptool/pyserial (UF2 flashing only)."
} else {
    Write-Host "Variant: with esptool/pyserial (UF2 and ESP32 serial flashing)."
}
Write-Host "Run it as administrator so Windows exposes the FIDO HID interface."
