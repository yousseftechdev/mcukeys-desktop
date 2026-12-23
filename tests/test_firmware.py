"""Tests for firmware release matching, validation and flashing helpers."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from mcukeys.core import firmware
from mcukeys.core.firmware import (
    FirmwareError,
    FlasherError,
    ReleaseAsset,
    ReleaseInfo,
    ValidationError,
    Uf2Drive,
    drive_matches_target,
    flash_esptool,
    flash_uf2,
    format_size,
    match_asset,
    parse_releases,
    select_release,
    validate_firmware,
)


def make_uf2(family_id: int = 0xE48BFF57, blocks: int = 2) -> bytes:
    out = bytearray()
    for index in range(blocks):
        block = bytearray(512)
        struct.pack_into("<III", block, 0, 0x0A324655, 0x9E5D5157, 0x00002000)
        struct.pack_into("<I", block, 12, index * 256)
        struct.pack_into("<I", block, 16, 256)
        struct.pack_into("<I", block, 20, index)
        struct.pack_into("<I", block, 24, blocks)
        struct.pack_into("<I", block, 28, family_id)
        block[32:32 + 256] = bytes([index + 1]) * 256
        struct.pack_into("<I", block, 508, 0x0AB16F30)
        out += block
    return bytes(out)


def make_esp_image(chip_id: int = 9, extra: int = 64) -> bytes:
    header = bytearray(24)
    header[0] = 0xE9
    header[1] = 0x01
    header[2] = 0x02
    header[3] = 0x20
    header[12] = chip_id
    return bytes(header) + b"\x00" * extra


def test_target_for_filename_handles_release_naming() -> None:
    assert firmware.target_for_filename("pico_fido_pico-8.2.uf2") == "rp2040"
    assert firmware.target_for_filename("pico_fido_pico2-8.2.uf2") == "rp2350"
    assert firmware.target_for_filename("pico_fido_esp32-s2.bin") == "esp32s2"
    assert firmware.target_for_filename("pico_fido_esp32-s3_8.0.bin") == "esp32s3"
    assert firmware.target_for_filename("pico_fido_esp32s3-7.6.bin") == "esp32s3"
    assert firmware.target_for_filename("pico_fido_esp32s2-7.6.bin") == "esp32s2"
    assert firmware.target_for_filename("notes.txt") is None


def test_parse_releases_and_select_channel() -> None:
    payload = [
        {
            "tag_name": "nightly-main",
            "name": "Nightly Stable",
            "prerelease": True,
            "draft": False,
            "assets": [
                {
                    "name": "pico_fido_esp32-s3.bin",
                    "browser_download_url": "https://example.test/nightly.bin",
                    "size": 1024,
                    "digest": "sha256:" + "ab" * 32,
                }
            ],
        },
        {
            "tag_name": "v8.0",
            "name": "Version 8",
            "prerelease": False,
            "draft": False,
            "assets": [
                {
                    "name": "pico_fido_pico-8.0.uf2",
                    "browser_download_url": "https://example.test/pico.uf2",
                    "size": 2048,
                    "digest": "sha256:" + "cd" * 32,
                },
                {
                    "name": "pico_fido_esp32-s3_8.0.bin",
                    "browser_download_url": "https://example.test/s3.bin",
                    "size": 4096,
                    "digest": "not-a-digest",
                },
            ],
        },
        {"tag_name": "draft", "draft": True, "assets": []},
    ]
    releases = parse_releases(payload)
    assert [item.tag for item in releases] == ["nightly-main", "v8.0"]
    assert releases[0].assets[0].sha256 == "ab" * 32
    assert releases[1].assets[0].size == 2048
    assert releases[1].assets[1].sha256 == ""

    stable = select_release(releases, "stable")
    assert stable.tag == "v8.0"
    nightly = select_release(releases, "nightly")
    assert nightly.tag == "nightly-main"

    assert match_asset(stable, "rp2040").name == "pico_fido_pico-8.0.uf2"
    assert match_asset(stable, "esp32s3").name == "pico_fido_esp32-s3_8.0.bin"
    assert match_asset(stable, "rp2350") is None
    assert match_asset(stable, "esp32s2") is None


def test_select_release_requires_matching_channel() -> None:
    releases = [ReleaseInfo("v1", "v1", False, "", "", ())]
    with pytest.raises(FirmwareError):
        select_release(releases, "nightly")
    with pytest.raises(FirmwareError):
        select_release([], "stable")


def test_validate_uf2_accepts_matching_family(tmp_path: Path) -> None:
    path = tmp_path / "pico2.uf2"
    path.write_bytes(make_uf2())
    image = validate_firmware(path, "rp2350")
    assert image.family_id == 0xE48BFF57
    assert image.target_id == "rp2350"
    assert image.size == 1024
    assert len(image.sha256) == 64
    assert "2 blocks" in image.detail
    # The RP2350 boot ROM accepts the ARM secure and non-secure families too.
    for family in (0xE48BFF58, 0xE48BFF59):
        alt = _write(tmp_path / f"pico2-{family:x}.uf2", make_uf2(family))
        assert validate_firmware(alt, "rp2350").family_id == family

    esp = validate_firmware(_write(tmp_path / "fw.bin", make_esp_image(9)), "esp32s3")
    assert esp.chip_id == 9
    assert esp.target_id == "esp32s3"
    # ESP32-S2 merged images pad 0xFF up to the bootloader at 0x1000.
    padded = b"\xff" * 0x1000 + make_esp_image(2)
    esp_s2 = validate_firmware(_write(tmp_path / "s2.bin", padded), "esp32s2")
    assert esp_s2.chip_id == 2
    assert "0x1000" in esp_s2.detail


def _write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def test_validate_uf2_rejects_wrong_family_and_broken_blocks(tmp_path: Path) -> None:
    rp2040 = _write(tmp_path / "pico.uf2", make_uf2(0xE48BFF56))
    with pytest.raises(ValidationError, match="targets family"):
        validate_firmware(rp2040, "rp2350")
    assert validate_firmware(rp2040, "rp2040").family_id == 0xE48BFF56

    truncated = _write(tmp_path / "cut.uf2", make_uf2()[:-10])
    with pytest.raises(ValidationError, match="multiple of 512"):
        validate_firmware(truncated, "rp2350")

    corrupt = bytearray(make_uf2())
    corrupt[0] = 0
    with pytest.raises(ValidationError, match="UF2"):
        validate_firmware(_write(tmp_path / "bad.uf2", bytes(corrupt)), "rp2350")

    no_family = bytearray(make_uf2())
    struct.pack_into("<I", no_family, 8, 0)
    struct.pack_into("<I", no_family, 520, 0)
    with pytest.raises(ValidationError, match="family ID"):
        validate_firmware(_write(tmp_path / "nofam.uf2", bytes(no_family)), "rp2350")

    esp_as_rp = _write(tmp_path / "wrong.uf2", make_esp_image())
    with pytest.raises(ValidationError):
        validate_firmware(esp_as_rp, "rp2040")


def test_validate_esp_rejects_wrong_chip_and_magic(tmp_path: Path) -> None:
    image = _write(tmp_path / "s2.bin", make_esp_image(2))
    with pytest.raises(ValidationError, match="ESP32-S2"):
        validate_firmware(image, "esp32s3")
    assert validate_firmware(image, "esp32s2").chip_id == 2

    bad_magic = bytearray(make_esp_image(9))
    bad_magic[0] = 0
    with pytest.raises(ValidationError, match="0xE9"):
        validate_firmware(_write(tmp_path / "bad.bin", bytes(bad_magic)), "esp32s3")

    with pytest.raises(ValidationError):
        validate_firmware(_write(tmp_path / "tiny.bin", b"\xE9" * 10), "esp32s3")


def test_validate_checks_sha256_and_missing_files(tmp_path: Path) -> None:
    path = _write(tmp_path / "fw.bin", make_esp_image(9))
    good = validate_firmware(path, "esp32s3").sha256
    assert validate_firmware(path, "esp32s3", expected_sha256=good).sha256 == good
    assert validate_firmware(path, "esp32s3", expected_sha256="sha256:" + good).sha256 == good
    with pytest.raises(ValidationError, match="SHA-256"):
        validate_firmware(path, "esp32s3", expected_sha256="00" * 32)
    with pytest.raises(ValidationError, match="malformed"):
        validate_firmware(path, "esp32s3", expected_sha256="nope")
    with pytest.raises(ValidationError):
        validate_firmware(tmp_path / "missing.bin", "esp32s3")
    with pytest.raises(ValidationError):
        validate_firmware(tmp_path, "esp32s3")


def test_parse_info_uf2_and_drive_matching(tmp_path: Path) -> None:
    root = tmp_path / "RPI-RP2"
    root.mkdir()
    (root / "INFO_UF2.TXT").write_text(
        "UF2 Bootloader v1.0\nModel: Raspberry Pi RP2\nBoard-ID: RPI-RP2\n",
        encoding="utf-8",
    )
    drives = firmware.find_uf2_drives([root])
    assert len(drives) == 1
    drive = drives[0]
    assert drive.path == root
    assert drive.board_id == "RPI-RP2"
    assert drive.family_id is None
    assert drive.bootloader.startswith("UF2 Bootloader")
    assert drive_matches_target(drive, "rp2040")
    assert not drive_matches_target(drive, "rp2350")
    assert drive_matches_target(drive, "esp32s3") is False

    for family in (0xE48BFF57, 0xE48BFF59):
        pico2 = Uf2Drive(Path("E:/"), board_id="RP2350", family_id=family)
        assert drive_matches_target(pico2, "rp2350")
        assert not drive_matches_target(pico2, "rp2040")
    assert firmware.find_uf2_drive("rp2040", drives=drives).path == root


def test_flash_uf2_copies_file_and_reports_progress(tmp_path: Path) -> None:
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    (drive_root / "INFO_UF2.TXT").write_text("UF2 Bootloader\nBoard-ID: RP2350\n", encoding="utf-8")
    image = tmp_path / "pico2.uf2"
    image.write_bytes(make_uf2())
    events: list[tuple[int, int]] = []
    destination = flash_uf2(image, drive_root, progress=lambda done, total: events.append((done, total)), chunk_size=256)
    assert destination == drive_root / "pico2.uf2"
    assert destination.read_bytes() == image.read_bytes()
    assert events[-1] == (1024, 1024)
    assert len(events) > 1

    assert not firmware.wait_for_uf2_drive_removal(
        drive_root, timeout=0.0, interval=0.001, sleep=lambda _: None
    )
    (drive_root / "INFO_UF2.TXT").unlink()
    assert firmware.wait_for_uf2_drive_removal(
        drive_root, timeout=0.0, interval=0.001, sleep=lambda _: None
    )
    missing = tmp_path / "gone"
    with pytest.raises(FlasherError, match="no longer present"):
        flash_uf2(image, missing)


def test_download_asset_uses_cache_and_verifies(tmp_path: Path, monkeypatch) -> None:
    data = b"firmware-bytes"

    class FakeResponse:
        def __init__(self, body: bytes) -> None:
            self._body = body
            self.headers = {"Content-Length": str(len(body))}

        def read(self, size: int = -1) -> bytes:
            if not self._body:
                return b""
            chunk, self._body = self._body[:size], self._body[size:]
            return chunk

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    calls = {"count": 0}

    def fake_urlopen(request, timeout=60):
        calls["count"] += 1
        return FakeResponse(data)

    monkeypatch.setattr(firmware.urllib.request, "urlopen", fake_urlopen)
    import hashlib

    digest = hashlib.sha256(data).hexdigest()
    asset = ReleaseAsset("fw.bin", "https://example.test/fw.bin", len(data), digest)
    progress: list[tuple[int, int]] = []
    cached = firmware.download_asset(
        asset, tmp_path, progress=lambda done, total: progress.append((done, total))
    )
    assert cached.read_bytes() == data
    assert progress[-1] == (len(data), len(data))
    # A second call is served from the cache without touching the network.
    cached_again = firmware.download_asset(asset, tmp_path)
    assert cached_again == cached
    assert calls["count"] == 1

    bad = ReleaseAsset("bad.bin", "https://example.test/bad.bin", len(data), "00" * 32)
    with pytest.raises(firmware.DownloadError, match="SHA-256"):
        firmware.download_asset(bad, tmp_path)
    assert not (tmp_path / "bad.bin").exists()


def test_flash_esptool_missing_dependency_hint(monkeypatch) -> None:
    monkeypatch.setattr(firmware, "flash_dependency_status", lambda: (False, "install esptool"))
    with pytest.raises(firmware.DependencyError, match="install esptool"):
        flash_esptool("fw.bin", "COM9", "esp32s3")


def test_flash_esptool_v5_adapter(monkeypatch, tmp_path: Path) -> None:
    image = _write(tmp_path / "fw.bin", make_esp_image(9))

    class FakePort:
        closed = False

        def close(self) -> None:
            self.closed = True

    class FakeEsp:
        CHIP_NAME = "ESP32-S3"
        _port = FakePort()

    fake_esp = FakeEsp()
    records: dict[str, object] = {}

    class FakeEsptool:
        __version__ = "5.7.0"

        @staticmethod
        def connect_esp(**kwargs):
            records["connect"] = kwargs
            return fake_esp

        @staticmethod
        def main(argv, esp=None):
            records["argv"] = list(argv)
            records["esp"] = esp
            print("Writing at 0x0...")

    monkeypatch.setattr(firmware, "flash_dependency_status", lambda: (True, ""))
    import builtins

    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "esptool":
            return FakeEsptool
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    events: list[tuple[float, str]] = []
    flash_esptool(image, "COM7", "esp32s3", progress=lambda value, text: events.append((value, text)))
    assert records["connect"]["port"] == "COM7"
    assert records["connect"]["before"] == "no-reset"
    argv = records["argv"]
    assert argv[argv.index("write-flash") + 1 :] == ["0x0", str(image)]
    assert records["esp"] is fake_esp
    assert fake_esp._port.closed
    assert events[-1][0] == 1.0


def test_flash_esptool_rejects_mismatched_chip(monkeypatch, tmp_path: Path) -> None:
    image = _write(tmp_path / "fw.bin", make_esp_image(2))

    class FakeEsp:
        CHIP_NAME = "ESP32-S2"
        _port = None

    class FakeEsptool:
        __version__ = "4.9.0"

        @staticmethod
        def detect_chip(**kwargs):
            return FakeEsp()

    monkeypatch.setattr(firmware, "flash_dependency_status", lambda: (True, ""))
    import builtins

    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "esptool":
            return FakeEsptool
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(FlasherError, match="ESP32-S2"):
        flash_esptool(image, "COM7", "esp32s3")


def test_flash_dependency_status_reports_missing_packages(monkeypatch) -> None:
    monkeypatch.setattr(firmware.importlib.util, "find_spec", lambda name: None)
    ok, hint = firmware.flash_dependency_status()
    assert not ok
    assert "esptool" in hint and "pyserial" in hint
    assert 'pip install "mcukeys-desktop[flash]"' in hint
    assert "from source" not in hint

    monkeypatch.setattr(firmware.sys, "frozen", True, raising=False)
    ok, frozen_hint = firmware.flash_dependency_status()
    assert not ok
    assert "not bundled in this executable" in frozen_hint
    assert 'pip install -e ".[flash]"' in frozen_hint

    monkeypatch.setattr(firmware.importlib.util, "find_spec", lambda name: object())
    assert firmware.flash_dependency_status() == (True, "")


def test_list_serial_ports_prefers_esp_rom_ports(monkeypatch) -> None:
    import sys
    import types
    from types import SimpleNamespace

    class FakeListPorts:
        @staticmethod
        def comports():
            return [
                SimpleNamespace(device="COM3", description="USB Serial", vid=0x1234, pid=0x5678, serial_number=""),
                SimpleNamespace(device="COM9", description="USB JTAG/serial debug unit", vid=0x303A, pid=0x1001, serial_number="ABC"),
                SimpleNamespace(device="", description="bogus", vid=None, pid=None, serial_number=""),
            ]

    serial_mod = types.ModuleType("serial")
    tools_mod = types.ModuleType("serial.tools")
    tools_mod.list_ports = FakeListPorts  # type: ignore[attr-defined]
    serial_mod.tools = tools_mod  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "serial", serial_mod)
    monkeypatch.setitem(sys.modules, "serial.tools", tools_mod)

    ports = firmware.list_serial_ports()
    assert [port.device for port in ports] == ["COM9", "COM3"]
    assert ports[0].is_esp_rom
    assert not ports[1].is_esp_rom
    assert "303A" in ports[0].label


def test_format_size() -> None:
    assert format_size(0) == "0 B"
    assert format_size(2048) == "2.0 KB"
    assert format_size(3 * 1024 * 1024) == "3.0 MB"
