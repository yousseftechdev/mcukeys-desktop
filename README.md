# MCUKeys Desktop

A small, dependency-light desktop manager for **pico-fido** security keys. It talks
CTAP2 directly to the key over the native USB HID interface — no browser, no
serial port, no background service.

MCUKeys Desktop is inspired by the PicoKeys Desktop App and PicoForge, but is
deliberately compact: Tkinter for the interface, `hidapi` for USB, and pure-Python
AES/P-256 so the packaged executable stays small.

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
- **Logs** — live CTAP traffic and application events, with filtering, copy and
  save.
- **CLI** — `info`, `passkeys`, `set-pin`, `change-pin` and `reset` for scripted
  or headless use.

## Requirements

- Windows 10/11 (the elevation flow is Windows-specific; the protocol layer also
  runs on Linux and macOS).
- Python 3.10+ with Tk 8.6 for running from source.
- `hidapi` — the only runtime dependency.
- **Administrator rights on Windows.** Since Windows 10 1903 the FIDO HID
  interface is hidden from standard processes. The app detects this and offers
  to relaunch itself elevated.

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e .
python -m mcukeys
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

The script creates `.venv`, installs PyInstaller and `hidapi`, and produces
`dist\MCUKeys.exe` (windowed, one file). The executable still needs to be started
as administrator; the app handles the UAC prompt itself.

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
  ui/
    theme.py       dark Tk theme
    widgets.py     cards, pills, toggles, scroll frame, spinner
    dialogs.py     PIN, confirmation and policy dialogs
    tasks.py       single background worker for all device I/O
    pages/         device, passkeys, PIN, configuration, security, logs, about
  app.py           main window, elevation, navigation
  cli.py           command-line companion
```

All device I/O runs on one background thread so the Tk event loop stays
responsive. The PIN is only kept in memory long enough to obtain a PIN token and
is never written to disk.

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

## Tests

```powershell
pip install pytest
python -m pytest
```

The tests cover CBOR, AES/P-256/HMAC vectors, PIN protocol primitives,
management TLV parsing and CTAPHID framing/reassembly. They do not require a
device.

## Limitations

- pico-fido exposes CCID on a second interface, but on many ESP32-S3 builds that
  interface fails to start (`CM_PROB_FAILED_START`). PIV/OpenPGP applet
  management and LED configuration are therefore out of scope for now.
- PIN removal is not supported by the firmware; use a factory reset.
- Only PIN protocol v1 is implemented. The firmware also supports v2, but v1 is
  sufficient for the desktop flows above.
- The application is not affiliated with the pico-fido or PicoKeys projects.

## License

MIT. See [LICENSE](LICENSE).
