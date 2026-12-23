# MCUKeys Desktop

A small, dependency-light desktop manager for **pico-fido** security keys. It talks
CTAP2 directly to the key over the native USB HID interface — no browser, no
serial port, no background service.

MCUKeys Desktop is inspired by the PicoKeys Desktop App and PicoForge, but is
deliberately compact: Tkinter for the interface, `hidapi` for USB, and pure-Python
AES/P-256 so the packaged executable stays small. The interface follows Material
You (Material 3) theming.

## Features

- **Device overview** — product, serial, VID/PID, firmware version, AAGUID,
  CTAP versions, extensions, algorithms and authenticator options.
- **Hardware configuration** — reads the vendor `0xC2` management TLV: USB
  capabilities, enabled interfaces, form factor, device flags and config lock.
- **Passkeys** — enumerate resident relying parties and credentials, inspect
  user names and credential protection, and delete individual passkeys.
- **PIN management** — set or change the FIDO2 PIN, read retry counters, and see
  whether a PIN change is pending.
- **Configuration** — toggle always-UV, enable enterprise attestation, disable
  resident credentials, allow `makeCredential` without UV, change the minimum
  PIN length and set a PIN complexity policy.
- **Security** — factory reset with an explicit typed confirmation.
- **Firmware** — download official pico-fido releases or validate a local file,
  then flash RP2040/RP2350 (UF2 mass-storage) and ESP32-S2/S3 (ROM serial)
  keys from the built-in USB bootloaders.
- **Appearance** — Material You seed colour, light/dark/system mode and
  standard/medium/high contrast, applied live across the whole window.
- **Logs** — live CTAP traffic and application events, with filtering, copy and
  save.
- **CLI** — `info`, `passkeys`, `set-pin`, `change-pin` and `reset` for scripted
  or headless use.

## Requirements

- Windows 10/11 (the elevation flow is Windows-specific; the protocol layer and
  most of the UI also run on Linux and macOS).
- Python 3.10+ with Tk 8.6 for running from source.
- `hidapi` — the only required runtime dependency.
- **Administrator rights on Windows.** Since Windows 10 1903 the FIDO HID
  interface is hidden from standard processes. The app detects this and offers
  to relaunch itself elevated.
- Optional, only for flashing ESP32-S2/S3 keys: `esptool` and `pyserial`
  (`pip install -e ".[flash]"`). They are included in the packaged executable.
  RP2040/RP2350 UF2 flashing needs no extra dependency.

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e .
python -m mcukeys
```

To enable ESP32 serial flashing from source, install the optional extra:

```powershell
pip install -e ".[flash]"
```

The app requests elevation automatically. For UI development without touching a
device, pass `--no-elevate`:

```powershell
python -m mcukeys --no-elevate
```

## Build a single executable

```powershell
.\tools\build.ps1
```

The script creates `.venv`, installs the `[flash]` extra and PyInstaller, and
produces `dist\MCUKeys.exe` (windowed, one file). The executable still needs to
be started as administrator; the app handles the UAC prompt itself.

The default build bundles `esptool`, `pyserial` and esptool's stub-flasher data,
so both RP2040/RP2350 UF2 flashing and ESP32-S2/S3 serial flashing work without
a separate Python installation. A smaller variant without the ESP flashing
dependencies can be built with:

```powershell
.\tools\build.ps1 -NoFlash
```

That variant still supports RP2040/RP2350 UF2 flashing; the Firmware page
reports that the optional ESP packages are not installed. Use `-OutputPath` to
copy the finished executable to a specific file name.

## Firmware updates

Open the **Firmware** page in the sidebar. The flow is split into three steps:

1. **Hardware target** — choose Raspberry Pi Pico (RP2040), Raspberry Pi Pico 2
   (RP2350), ESP32-S2 or ESP32-S3. The page polls for a matching bootloader and
   shows live instructions for entering it manually.
   - **RP2040 / RP2350:** unplug the key, hold **BOOTSEL**, connect USB and
     release. A mass-storage drive containing `INFO_UF2.TXT` appears
     (`RPI-RP2` for RP2040, typically `RP2350` for Pico 2). The drive is matched
     by its UF2 family ID or board model.
   - **ESP32-S2 / ESP32-S3:** unplug the key, hold **BOOT** (GPIO0), connect USB
     and release. A USB serial port appears; the ROM loader normally reports
     USB VID `303A`.
   - There is no USB HID command to reboot pico-fido into its bootloader, so
     manual entry is required.
2. **Firmware source** — pick the official
   [polhenarejos/pico-fido](https://github.com/polhenarejos/pico-fido) GitHub
   release (**Stable** = newest tagged release, **Nightly** = `nightly-main`
   with fallback to other nightly builds) or browse to a **Local file**.
   - Downloads are cached under `%LOCALAPPDATA%\MCUKeys Desktop\firmware` (or
     `~/.cache/mcukeys/firmware` on other platforms).
   - Release assets are verified against the GitHub release SHA-256 digest when
     one is published. Older and current pico-fido asset names
     (`pico_fido_esp32-s3_8.0.bin`, `pico_fido_esp32s3-7.6.bin`,
     `pico_fido_pico2-8.2.uf2`, …) are recognised.
   - Every file is validated before flashing: UF2 headers, block size and board
     family ID for RP2040/RP2350; `0xE9` image header and chip ID for
     ESP32-S2/S3 merged images. A mismatch is reported instead of being flashed.
   - If GitHub is unreachable or rate-limited, download the firmware from the
     pico-fido releases page and use **Local file**.
3. **Flash** — the Flash button is enabled only when a valid image and matching
   bootloader are present. A confirmation dialog requires typing `FLASH`.
   - **RP2040/RP2350:** the validated `.uf2` is copied to the bootloader drive in
     chunks with progress. The bootloader programs the flash and reboots the key;
     the page waits for the drive to disappear.
   - **ESP32-S2/S3:** the validated merged `.bin` is written at `0x0` with the
     optional esptool API. The chip is verified against the selected target
     before writing and the key resets after flashing.
   - Do not unplug the key or close MCUKeys Desktop during a write. After the
     flash finishes the app attempts to reconnect over FIDO HID and logs the
     firmware version reported by the key.

Backup and restore are not included in this version. CCID/PCSC is unavailable
on many ESP32-S3 builds, so backup/restore remains deferred.

## Appearance

The **Appearance** page lets you choose a Material You seed colour (with presets
or a custom hex value), a light, dark or system mode, and a contrast level
(standard, medium or high). The Material 3 scheme is regenerated live and the
window rebuilds around it. The brightness button in the header toggles light and
dark mode quickly.

Settings are stored in `%APPDATA%\MCUKeys Desktop\settings.json` on Windows
(`~/.config/mcukeys/settings.json` on other platforms). Missing or invalid
values fall back to the default purple scheme.

## Command line

```powershell
sudo python -m mcukeys.cli info
sudo python -m mcukeys.cli passkeys
sudo python -m mcukeys.cli set-pin
sudo python -m mcukeys.cli change-pin
sudo python -m mcukeys.cli reset
```

`passkeys` prompts for the PIN. `reset` requires typing `RESET` unless `--yes` is
passed.

## How it works

```
mcukeys/
  core/
    cbor.py        RFC 8949 subset, with Raw values for signing exact bytes
    crypto.py      AES-256-CBC, HMAC-SHA256, P-256 ECDH
    pin.py         CTAP PIN protocol v1
    transport.py   CTAPHID framing over hidapi
    device.py      CTAP2 commands: GetInfo, clientPIN, credMgmt, config
    session.py     connection state and high-level operations
    models.py      dataclasses and management TLV parsing
    firmware.py    release matching, validation, UF2/ESP flashing helpers
  ui/
    theme.py       Material 3 colour engine, typography and ttk styles
    widgets.py     Material cards, buttons, chips, progress, switches, scroll
    dialogs.py     PIN, confirmation and policy dialogs
    tasks.py       single background worker for all device I/O
    pages/         device, passkeys, PIN, configuration, security, firmware,
                   logs, appearance, about
  app.py           main window, elevation, navigation
  cli.py           command-line companion
  settings.py      persisted appearance preferences
```

All device I/O and firmware downloads/flashing run on one background thread so
the Tk event loop stays responsive. The PIN is only kept in memory long enough
to obtain a PIN token and is never written to disk. Firmware validation and
downloads use only the Python standard library; `esptool` and `pyserial` are
imported lazily and only for ESP32 flashing. They are bundled in the packaged
executable and optional when running from source, with an install hint when
missing.

### Protocol notes

- Transport is CTAPHID on usage page `0xF1D0`, 64-byte reports, channel
  allocated with `CTAPHID_INIT`.
- PIN protocol v1: P-256 ECDH → `SHA-256(X)` shared secret, AES-256-CBC with a
  zero IV, and `HMAC-SHA256(secret, message)[:16]` authentication.
- Credential management signatures cover `subcommand || CBOR(params)`.
- Authenticator config signatures cover
  `0xFF*32 || 0x0D || subcommand || CBOR(params)`.
- Vendor config commands (disable resident keys, relax UV, PIN policy) are sent
  through authenticator config subcommand `0xFF`.
- UF2 images use the standard 512-byte blocks; RP2040 family `0xE48BFF56` and
  RP2350 families `0xE48BFF57`/`0xE48BFF58`/`0xE48BFF59` are accepted.
- ESP merged images are written at `0x0`; ESP32-S2 images may start with `0xFF`
  padding before the `0xE9` bootloader at `0x1000`.

## Tests

```powershell
pip install pytest
python -m pytest
```

The tests cover CBOR, AES/P-256/HMAC vectors, PIN protocol primitives,
management TLV parsing, CTAPHID framing/reassembly, firmware asset matching,
UF2/ESP validation, download cache/digest verification, UF2 copy behaviour and
the ESP esptool adapter (with fakes). They do not require a device or network.
Development UI smoke helpers live in `tools/ui_smoke.py`,
`tools/ui_theme_smoke.py` and `tools/ui_screenshots.py`.

## Limitations

- pico-fido exposes CCID on a second interface, but on many ESP32-S3 builds that
  interface fails to start (`CM_PROB_FAILED_START`). PIV/OpenPGP applet
  management and LED configuration are therefore out of scope for now.
- Backup and restore are not implemented yet.
- Firmware flashing only uses built-in USB bootloaders (UF2 mass-storage for
  RP2040/RP2350, ROM serial for ESP32-S2/S3). SWD/JTAG flashing is not supported.
- PIN removal is not supported by the firmware; use a factory reset.
- Only PIN protocol v1 is implemented. The firmware also supports v2, but v1 is
  sufficient for the desktop flows above.
- The application is not affiliated with the pico-fido or PicoKeys projects.

## License

MIT. See [LICENSE](LICENSE).
