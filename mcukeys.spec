# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

block_cipher = None

# hidapi ships native DLLs.
binaries = collect_dynamic_libs("hid")

# ESP flashing support is bundled so the packaged app can flash ESP32-S2/S3
# keys without a separate Python environment.  esptool loads its stub flasher
# JSON at runtime and pyserial selects its port backend dynamically, so both
# need their data files and submodules collected explicitly.
datas = collect_data_files("esptool")
hiddenimports = [
    "hid",
    *collect_submodules("esptool"),
    *collect_submodules("esp_pylib"),
    *collect_submodules("serial"),
]

a = Analysis(
    ["mcukeys/__main__.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        "setuptools",
        "pip",
        "unittest",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="MCUKeys",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
