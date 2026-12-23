"""Firmware releases, validation and flashing for pico-fido devices.

This module only uses the Python standard library.  ESP32 flashing additionally
requires the optional :mod:`esptool` and :mod:`pyserial` packages; they are
imported lazily so the rest of the application keeps working without them.

Supported targets are the built-in USB bootloaders:

* RP2040 / RP2350 mass-storage UF2 bootloaders (BOOTSEL)
* ESP32-S2 / ESP32-S3 ROM serial bootloaders (BOOT + RESET)
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import json
import os
import string
import struct
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path

REPO = "polhenarejos/pico-fido"
RELEASES_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=20"
USER_AGENT = "MCUKeys-Desktop"

# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class FirmwareError(Exception):
    """Base error for firmware download, validation and flashing."""


class DownloadError(FirmwareError):
    """A release could not be downloaded or verified."""


class ValidationError(FirmwareError):
    """A firmware image is not valid for the selected target."""


class FlasherError(FirmwareError):
    """A bootloader device could not be detected or written."""


class DependencyError(FirmwareError):
    """Optional flashing dependencies are not installed."""


# ---------------------------------------------------------------------------
# Targets
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FirmwareTarget:
    id: str
    label: str
    kind: str  # "rp" or "esp"
    extension: str
    uf2_family_ids: tuple[int, ...] = ()
    esp_chip_id: int | None = None
    esp_chip_name: str = ""
    esptool_chip: str = ""
    boot_steps: tuple[str, ...] = ()


TARGETS: dict[str, FirmwareTarget] = {
    "rp2040": FirmwareTarget(
        id="rp2040",
        label="Raspberry Pi Pico (RP2040)",
        kind="rp",
        extension=".uf2",
        uf2_family_ids=(0xE48BFF56,),
        boot_steps=(
            "Unplug the key and hold the BOOTSEL button.",
            "Connect the key by USB, then release BOOTSEL.",
            "A mass-storage drive named RPI-RP2 appears.",
        ),
    ),
    "rp2350": FirmwareTarget(
        id="rp2350",
        label="Raspberry Pi Pico 2 (RP2350)",
        kind="rp",
        extension=".uf2",
        # Official Pico 2 builds currently use the RP2350 RISC-V family ID;
        # the boot ROM also accepts the ARM secure and non-secure families.
        uf2_family_ids=(0xE48BFF57, 0xE48BFF58, 0xE48BFF59),
        boot_steps=(
            "Unplug the key and hold the BOOTSEL button.",
            "Connect the key by USB, then release BOOTSEL.",
            "A mass-storage drive named RP2350 appears.",
        ),
    ),
    "esp32s2": FirmwareTarget(
        id="esp32s2",
        label="ESP32-S2",
        kind="esp",
        extension=".bin",
        esp_chip_id=2,
        esp_chip_name="ESP32-S2",
        esptool_chip="esp32s2",
        boot_steps=(
            "Unplug the key and hold the BOOT (GPIO0) button.",
            "Connect the key by USB, then release BOOT.",
            "A USB serial port appears (VID 303A for the ROM loader).",
        ),
    ),
    "esp32s3": FirmwareTarget(
        id="esp32s3",
        label="ESP32-S3",
        kind="esp",
        extension=".bin",
        esp_chip_id=9,
        esp_chip_name="ESP32-S3",
        esptool_chip="esp32s3",
        boot_steps=(
            "Unplug the key and hold the BOOT (GPIO0) button.",
            "Connect the key by USB, then release BOOT.",
            "A USB serial port appears (VID 303A for the ROM loader).",
        ),
    ),
}

TARGET_OPTIONS = [(target.label, target.id) for target in TARGETS.values()]

# ---------------------------------------------------------------------------
# Release metadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    url: str
    size: int
    sha256: str = ""


@dataclass(frozen=True)
class ReleaseInfo:
    tag: str
    name: str
    prerelease: bool
    published_at: str
    html_url: str
    assets: tuple[ReleaseAsset, ...]


def _digest_sha256(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip().lower()
    if text.startswith("sha256:"):
        text = text[7:]
    if len(text) != 64:
        return ""
    try:
        bytes.fromhex(text)
    except ValueError:
        return ""
    return text


def parse_releases(payload: object) -> list[ReleaseInfo]:
    """Parse the JSON payload returned by the GitHub releases endpoint."""
    if not isinstance(payload, list):
        raise DownloadError("GitHub returned an unexpected release list.")
    releases: list[ReleaseInfo] = []
    for item in payload:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        assets: list[ReleaseAsset] = []
        for raw in item.get("assets") or []:
            if not isinstance(raw, dict):
                continue
            name = str(raw.get("name") or "")
            url = str(raw.get("browser_download_url") or "")
            if not name or not url:
                continue
            try:
                size = int(raw.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            assets.append(
                ReleaseAsset(
                    name=name,
                    url=url,
                    size=size,
                    sha256=_digest_sha256(raw.get("digest")),
                )
            )
        releases.append(
            ReleaseInfo(
                tag=str(item.get("tag_name") or ""),
                name=str(item.get("name") or item.get("tag_name") or ""),
                prerelease=bool(item.get("prerelease")),
                published_at=str(item.get("published_at") or ""),
                html_url=str(item.get("html_url") or ""),
                assets=tuple(assets),
            )
        )
    return releases


def target_for_filename(name: str) -> str | None:
    """Map a pico-fido release asset name to a target id."""
    lower = name.lower()
    if lower.endswith(".uf2"):
        if "pico2" in lower or "pico_2" in lower or "pico-2" in lower or "rp2350" in lower:
            return "rp2350"
        if "pico" in lower or "rp2040" in lower:
            return "rp2040"
        return None
    if lower.endswith(".bin"):
        if "s3" in lower:
            return "esp32s3"
        if "s2" in lower:
            return "esp32s2"
        return None
    return None


def match_asset(release: ReleaseInfo, target_id: str) -> ReleaseAsset | None:
    """Return the asset in *release* that matches *target_id*."""
    target = TARGETS.get(target_id)
    if target is None:
        return None
    candidates = [asset for asset in release.assets if target_for_filename(asset.name) == target_id]
    if not candidates:
        return None
    # Prefer the short, canonical release names (pico_fido_pico-*.uf2 etc.).
    candidates.sort(key=lambda asset: (len(asset.name), asset.name))
    return candidates[0]


def select_release(releases: Iterable[ReleaseInfo], channel: str = "stable") -> ReleaseInfo:
    """Pick the latest stable or nightly release from *releases*."""
    items = list(releases)
    if not items:
        raise DownloadError("No pico-fido releases are available.")
    if channel == "nightly":
        for tag in ("nightly-main", "nightly-development"):
            for release in items:
                if release.tag == tag:
                    return release
        for release in items:
            if release.prerelease:
                return release
    else:
        for release in items:
            if not release.prerelease:
                return release
    raise DownloadError(f"No {channel} pico-fido release is available.")


def fetch_releases(timeout: float = 20.0) -> list[ReleaseInfo]:
    """Fetch the release list from GitHub."""
    request = urllib.request.Request(
        RELEASES_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            raise DownloadError(
                "GitHub refused the release request (API rate limit). "
                "Try again later or choose a local firmware file."
            ) from exc
        raise DownloadError(f"GitHub release request failed (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise DownloadError(
            f"Could not read pico-fido releases from GitHub: {exc}. "
            "Check the network connection or choose a local firmware file."
        ) from exc
    return parse_releases(payload)


def default_cache_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / "MCUKeys Desktop" / "firmware"
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg:
        return Path(xdg) / "mcukeys" / "firmware"
    return Path.home() / ".cache" / "mcukeys" / "firmware"


def _safe_asset_name(name: str) -> str:
    cleaned = os.path.basename(name).replace("\\", "_").replace("/", "_")
    return cleaned or "firmware.bin"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


_ProgressCallback = Callable[[int, int], None]


def download_asset(
    asset: ReleaseAsset,
    cache_dir: Path | None = None,
    *,
    expected_sha256: str | None = None,
    progress: _ProgressCallback | None = None,
    timeout: float = 60.0,
) -> Path:
    """Download *asset* into the local firmware cache and verify its SHA-256."""
    directory = Path(cache_dir) if cache_dir is not None else default_cache_dir()
    directory.mkdir(parents=True, exist_ok=True)
    expected = _digest_sha256(expected_sha256 or asset.sha256)
    if expected_sha256 and not expected:
        raise DownloadError("The expected SHA-256 digest is malformed.")
    destination = directory / _safe_asset_name(asset.name)

    if destination.exists():
        try:
            if not expected or sha256_file(destination).lower() == expected:
                if progress:
                    size = destination.stat().st_size
                    progress(size, size)
                return destination
        except OSError:
            pass
        try:
            destination.unlink()
        except OSError:
            pass

    partial = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(asset.url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    written = 0
    total = max(0, int(asset.size or 0))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            header = response.headers.get("Content-Length")
            if header and header.isdigit():
                total = int(header)
            with partial.open("wb") as handle:
                while True:
                    chunk = response.read(64 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    digest.update(chunk)
                    written += len(chunk)
                    if progress:
                        progress(written, total or written)
                handle.flush()
                try:
                    os.fsync(handle.fileno())
                except OSError:
                    pass
        actual = digest.hexdigest()
        if expected and actual.lower() != expected:
            raise DownloadError(
                f"SHA-256 verification failed for {asset.name} "
                f"(expected {expected[:16]}…, got {actual[:16]}…)."
            )
        os.replace(partial, destination)
    except DownloadError:
        with contextlib.suppress(OSError):
            partial.unlink()
        raise
    except urllib.error.HTTPError as exc:
        with contextlib.suppress(OSError):
            partial.unlink()
        raise DownloadError(f"Downloading {asset.name} failed (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, OSError) as exc:
        with contextlib.suppress(OSError):
            partial.unlink()
        raise DownloadError(
            f"Downloading {asset.name} failed: {exc}. "
            "Check the network connection or choose a local firmware file."
        ) from exc
    if progress:
        progress(written, written)
    return destination


# ---------------------------------------------------------------------------
# Firmware file validation
# ---------------------------------------------------------------------------

UF2_MAGIC_START0 = 0x0A324655
UF2_MAGIC_START1 = 0x9E5D5157
UF2_MAGIC_END = 0x0AB16F30
UF2_FLAG_FAMILY_ID = 0x00002000
UF2_BLOCK_SIZE = 512
UF2_MAX_PAYLOAD = 476
ESP_IMAGE_MAGIC = 0xE9
MAX_FIRMWARE_SIZE = 64 * 1024 * 1024


@dataclass(frozen=True)
class FirmwareImage:
    path: Path
    target_id: str
    size: int
    sha256: str
    detail: str
    version: str = ""
    family_id: int | None = None
    chip_id: int | None = None

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def label(self) -> str:
        if self.version:
            return f"{self.version} · {self.path.name}"
        return self.path.name


def _validate_uf2_bytes(data: bytes, target: FirmwareTarget) -> tuple[int, int]:
    if len(data) < UF2_BLOCK_SIZE:
        raise ValidationError("The file is too small to be a UF2 firmware image.")
    if len(data) % UF2_BLOCK_SIZE != 0:
        raise ValidationError(
            "The UF2 file length is not a multiple of 512 bytes; the image is truncated."
        )
    families: set[int] = set()
    blocks = len(data) // UF2_BLOCK_SIZE
    for index in range(blocks):
        offset = index * UF2_BLOCK_SIZE
        start0, start1, flags = struct.unpack_from("<III", data, offset)
        end = struct.unpack_from("<I", data, offset + 508)[0]
        if start0 != UF2_MAGIC_START0 or start1 != UF2_MAGIC_START1 or end != UF2_MAGIC_END:
            raise ValidationError(
                f"Block {index + 1} has an invalid UF2 header; this is not a UF2 image."
            )
        payload_size = struct.unpack_from("<I", data, offset + 16)[0]
        if payload_size > UF2_MAX_PAYLOAD:
            raise ValidationError(
                f"Block {index + 1} declares an invalid payload size ({payload_size})."
            )
        if flags & UF2_FLAG_FAMILY_ID:
            families.add(struct.unpack_from("<I", data, offset + 28)[0])
    if not families:
        raise ValidationError("The UF2 image does not declare a board family ID.")
    expected = set(target.uf2_family_ids)
    if expected and not families.issubset(expected):
        actual = ", ".join(f"0x{family:08X}" for family in sorted(families))
        wanted = ", ".join(f"0x{family:08X}" for family in sorted(expected))
        raise ValidationError(
            f"This UF2 targets family {actual}, not {target.label} "
            f"(expected {wanted})."
        )
    return next(iter(families)), blocks


def _validate_esp_bytes(data: bytes, target: FirmwareTarget) -> tuple[int, int]:
    # Merged images can have 0xFF padding before the bootloader: on the
    # ESP32-S2 the bootloader starts at 0x1000, while the ESP32-S3 starts at 0.
    offset = 0
    while offset < len(data) and data[offset] == 0xFF:
        offset += 1
    if offset >= len(data) or offset > 0x20000:
        raise ValidationError(
            "This is not an ESP firmware image (no 0xE9 image header found)."
        )
    if len(data) < offset + 24:
        raise ValidationError("The file is too small to be an ESP firmware image.")
    if data[offset] != ESP_IMAGE_MAGIC:
        raise ValidationError(
            "This is not an ESP firmware image (missing 0xE9 image header)."
        )
    chip_id = int.from_bytes(data[offset + 12 : offset + 13], "little")
    if target.esp_chip_id is not None and chip_id != target.esp_chip_id:
        found = _esp_chip_name(chip_id)
        raise ValidationError(
            f"This image is built for {found} (chip ID {chip_id}), "
            f"not {target.label} (chip ID {target.esp_chip_id})."
        )
    return chip_id, offset


_ESP_CHIP_NAMES = {
    0: "ESP32",
    2: "ESP32-S2",
    5: "ESP32-C3",
    9: "ESP32-S3",
    12: "ESP32-C2",
    13: "ESP32-C6",
    16: "ESP32-H2",
}


def _esp_chip_name(chip_id: int) -> str:
    return _ESP_CHIP_NAMES.get(chip_id, f"unknown chip {chip_id}")


def validate_firmware(
    path: str | os.PathLike[str],
    target_id: str,
    *,
    expected_sha256: str | None = None,
) -> FirmwareImage:
    """Validate a local firmware file against the selected hardware target."""
    target = TARGETS.get(target_id)
    if target is None:
        raise ValidationError(f"Unknown firmware target: {target_id}")
    file_path = Path(path)
    try:
        stat = file_path.stat()
    except OSError as exc:
        raise ValidationError(f"Cannot read firmware file: {exc}") from exc
    if not file_path.is_file():
        raise ValidationError("The selected firmware path is not a file.")
    if stat.st_size == 0:
        raise ValidationError("The selected firmware file is empty.")
    if stat.st_size > MAX_FIRMWARE_SIZE:
        raise ValidationError("The selected firmware file is unexpectedly large.")
    try:
        data = file_path.read_bytes()
    except OSError as exc:
        raise ValidationError(f"Cannot read firmware file: {exc}") from exc
    actual_sha = hashlib.sha256(data).hexdigest()
    expected = _digest_sha256(expected_sha256)
    if expected_sha256 and not expected:
        raise ValidationError("The expected SHA-256 digest is malformed.")
    if expected and actual_sha.lower() != expected:
        raise ValidationError(
            "SHA-256 verification failed: the file does not match the release digest."
        )

    if target.kind == "rp":
        family_id, blocks = _validate_uf2_bytes(data, target)
        detail = (
            f"UF2 image · {blocks} blocks · family 0x{family_id:08X} · "
            f"SHA-256 {actual_sha[:16]}…"
        )
        return FirmwareImage(
            path=file_path,
            target_id=target_id,
            size=len(data),
            sha256=actual_sha,
            detail=detail,
            family_id=family_id,
        )

    chip_id, offset = _validate_esp_bytes(data, target)
    bootloader = f"bootloader at 0x{offset:X} · " if offset else ""
    detail = (
        f"Merged ESP image · {target.label} (chip ID {chip_id}) · "
        f"{bootloader}SHA-256 {actual_sha[:16]}…"
    )
    return FirmwareImage(
        path=file_path,
        target_id=target_id,
        size=len(data),
        sha256=actual_sha,
        detail=detail,
        chip_id=chip_id,
    )


# ---------------------------------------------------------------------------
# RP2040 / RP2350 UF2 mass-storage bootloaders
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Uf2Drive:
    path: Path
    bootloader: str = ""
    model: str = ""
    board_id: str = ""
    family_id: int | None = None

    @property
    def label(self) -> str:
        return str(self.path)

    @property
    def description(self) -> str:
        parts = [part for part in (self.board_id, self.model) if part]
        return " · ".join(parts) if parts else self.label


def parse_info_uf2(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    lines = text.splitlines()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if ":" in stripped:
            key, value = stripped.split(":", 1)
            fields[key.strip().lower()] = value.strip()
        elif index == 0 and "bootloader" not in fields:
            fields["bootloader"] = stripped
    return fields


def _parse_family(text: str) -> int | None:
    value = text.strip().lower()
    if not value:
        return None
    if value.startswith("0x"):
        value = value[2:]
    try:
        return int(value, 16)
    except ValueError:
        return None


def _candidate_roots() -> Iterator[Path]:
    if os.name == "nt":
        letters: list[str] = []
        try:
            import ctypes

            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.GetLogicalDrives.restype = ctypes.c_uint
            kernel32.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
            kernel32.GetDriveTypeW.restype = ctypes.c_uint
            mask = int(kernel32.GetLogicalDrives())
            for index in range(26):
                if not (mask & (1 << index)):
                    continue
                letter = string.ascii_uppercase[index]
                if letter in "AB":
                    continue
                # Only inspect local/removable drives; skip network shares,
                # optical drives and empty card-reader slots which can block.
                drive_type = int(kernel32.GetDriveTypeW(f"{letter}:\\"))
                if drive_type in (2, 3):  # DRIVE_REMOVABLE, DRIVE_FIXED
                    letters.append(letter)
        except Exception:
            letters = [letter for letter in string.ascii_uppercase if letter not in "AB"]
        for letter in letters:
            root = Path(f"{letter}:\\")
            try:
                if root.is_dir():
                    yield root
            except OSError:
                continue
        return
    for base in (Path("/media"), Path("/run/media"), Path("/Volumes"), Path("/mnt")):
        try:
            if not base.is_dir():
                continue
            for child in base.iterdir():
                if not child.is_dir():
                    continue
                yield child
                # Linux desktop environments mount removable media under
                # /media/<user>/<label> or /run/media/<user>/<label>.
                if base in (Path("/media"), Path("/run/media")):
                    try:
                        for grandchild in child.iterdir():
                            if grandchild.is_dir():
                                yield grandchild
                    except OSError:
                        continue
        except OSError:
            continue


def find_uf2_drives(roots: Iterable[Path] | None = None) -> list[Uf2Drive]:
    """Return removable drives exposing an ``INFO_UF2.TXT`` bootloader file."""
    drives: list[Uf2Drive] = []
    candidates = list(roots) if roots is not None else _candidate_roots()
    for root in candidates:
        info = Path(root) / "INFO_UF2.TXT"
        try:
            if not info.is_file():
                continue
            text = info.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        fields = parse_info_uf2(text)
        drives.append(
            Uf2Drive(
                path=Path(root),
                bootloader=fields.get("bootloader", ""),
                model=fields.get("model", ""),
                board_id=fields.get("board-id", ""),
                family_id=_parse_family(fields.get("family-id", "")),
            )
        )
    return drives


def drive_matches_target(drive: Uf2Drive, target_id: str) -> bool:
    target = TARGETS.get(target_id)
    if target is None or target.kind != "rp":
        return False
    if drive.family_id is not None and target.uf2_family_ids:
        return drive.family_id in target.uf2_family_ids
    board = f"{drive.board_id} {drive.model}".lower()
    if target_id == "rp2350":
        return "2350" in board or "pico 2" in board or "pico2" in board
    return (
        ("rp2" in board or "pico" in board)
        and "2350" not in board
        and "pico 2" not in board
        and "pico2" not in board
    )


def find_uf2_drive(target_id: str, *, drives: Iterable[Uf2Drive] | None = None) -> Uf2Drive | None:
    items = list(drives) if drives is not None else find_uf2_drives()
    for drive in items:
        if drive_matches_target(drive, target_id):
            return drive
    return None


def flash_uf2(
    image_path: str | os.PathLike[str],
    drive_path: str | os.PathLike[str],
    *,
    progress: Callable[[int, int], None] | None = None,
    chunk_size: int = 32 * 1024,
) -> Path:
    """Copy a validated UF2 image to a bootloader drive."""
    source = Path(image_path)
    root = Path(drive_path)
    try:
        info = root / "INFO_UF2.TXT"
        if not info.is_file():
            raise FlasherError(
                f"The UF2 bootloader is no longer present at {root}. "
                "Re-enter BOOTSEL mode and refresh the drive list."
            )
    except OSError as exc:
        raise FlasherError(f"Cannot access bootloader drive {root}: {exc}") from exc
    destination = root / source.name
    try:
        total = source.stat().st_size
    except OSError as exc:
        raise FlasherError(f"Cannot read firmware file: {exc}") from exc
    written = 0
    try:
        with source.open("rb") as reader, destination.open("wb") as writer:
            while True:
                chunk = reader.read(chunk_size)
                if not chunk:
                    break
                writer.write(chunk)
                writer.flush()
                written += len(chunk)
                if progress:
                    progress(written, total)
            try:
                os.fsync(writer.fileno())
            except OSError:
                pass
    except OSError as exc:
        raise FlasherError(
            f"Writing to {root} failed: {exc}. The key may have restarted or "
            "the bootloader drive was removed."
        ) from exc
    if progress and total:
        progress(total, total)
    return destination


def wait_for_uf2_drive_removal(
    drive_path: str | os.PathLike[str],
    *,
    timeout: float = 20.0,
    interval: float = 0.25,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Wait until the bootloader drive disappears after a UF2 write."""
    root = Path(drive_path)
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        try:
            present = (root / "INFO_UF2.TXT").is_file()
        except OSError:
            present = False
        if not present:
            return True
        if time.monotonic() >= deadline:
            return False
        sleep(interval)


# ---------------------------------------------------------------------------
# ESP32-S2 / ESP32-S3 serial bootloaders
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SerialPortInfo:
    device: str
    description: str = ""
    vid: int | None = None
    pid: int | None = None
    serial_number: str = ""

    @property
    def is_esp_rom(self) -> bool:
        return self.vid == 0x303A

    @property
    def label(self) -> str:
        parts = [self.device]
        if self.description:
            parts.append(self.description)
        if self.vid is not None and self.pid is not None:
            parts.append(f"{self.vid:04X}:{self.pid:04X}")
        return " — ".join(parts)


FLASH_EXTRA_COMMAND = 'pip install "mcukeys-desktop[flash]"'


def flash_dependency_status() -> tuple[bool, str]:
    """Return whether optional ESP flashing dependencies are importable."""
    missing = [
        name for name in ("esptool", "serial") if importlib.util.find_spec(name) is None
    ]
    if not missing:
        return True, ""
    packages = []
    if "esptool" in missing:
        packages.append("esptool")
    if "serial" in missing:
        packages.append("pyserial")
    detail = "ESP flashing needs the optional packages " + " and ".join(packages) + "."
    if getattr(sys, "frozen", False):
        return (
            False,
            detail
            + " They are not bundled in this executable; run MCUKeys Desktop from "
            'a source checkout and install them with: pip install -e ".[flash]"',
        )
    return (
        False,
        detail
        + f" Install them with: {FLASH_EXTRA_COMMAND} "
        '(or pip install -e ".[flash]" in a source checkout).',
    )


def list_serial_ports() -> list[SerialPortInfo]:
    """List serial ports, preferring Espressif ROM devices first."""
    try:
        from serial.tools import list_ports  # type: ignore[import-not-found]
    except ImportError:
        return []
    ports: list[SerialPortInfo] = []
    try:
        entries = list(list_ports.comports())
    except Exception:
        return []
    for entry in entries:
        ports.append(
            SerialPortInfo(
                device=str(getattr(entry, "device", "") or ""),
                description=str(getattr(entry, "description", "") or ""),
                vid=getattr(entry, "vid", None),
                pid=getattr(entry, "pid", None),
                serial_number=str(getattr(entry, "serial_number", "") or ""),
            )
        )
    ports = [port for port in ports if port.device]
    ports.sort(key=lambda port: (not port.is_esp_rom, port.device))
    return ports


class _LogCapture:
    def __init__(self, limit: int = 8000) -> None:
        self.limit = limit
        self.parts: list[str] = []
        self.size = 0

    def write(self, text: str) -> int:
        if not text:
            return 0
        self.parts.append(text)
        self.size += len(text)
        while self.size > self.limit and self.parts:
            removed = self.parts.pop(0)
            self.size -= len(removed)
        return len(text)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False

    def tail(self, lines: int = 3) -> str:
        text = "".join(self.parts).strip()
        if not text:
            return ""
        parts = [line.strip() for line in text.splitlines() if line.strip()]
        return " ".join(parts[-lines:])


@contextlib.contextmanager
def _capture_stdio() -> Iterator[_LogCapture]:
    capture = _LogCapture()
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout = capture  # type: ignore[assignment]
    sys.stderr = capture  # type: ignore[assignment]
    try:
        yield capture
    finally:
        sys.stdout, sys.stderr = old_out, old_err


def _esptool_major(esptool_module: object) -> int:
    raw = str(getattr(esptool_module, "__version__", "0"))
    head = raw.split(".", 1)[0]
    try:
        return int(head)
    except ValueError:
        return 0


def _normalized_chip(name: str) -> str:
    return name.replace("-", "").replace("_", "").replace(" ", "").upper()


def flash_esptool(
    image_path: str | os.PathLike[str],
    port: str,
    target_id: str,
    *,
    progress: Callable[[float, str], None] | None = None,
    baud: int = 460800,
    connect_attempts: int = 3,
) -> None:
    """Flash a merged ESP image at ``0x0`` using the optional esptool API."""
    target = TARGETS.get(target_id)
    if target is None or target.kind != "esp":
        raise FlasherError("The selected target is not an ESP32 device.")
    ok, hint = flash_dependency_status()
    if not ok:
        raise DependencyError(hint)
    try:
        import esptool  # type: ignore[import-not-found]
    except ImportError as exc:
        raise DependencyError(hint or "esptool is not installed.") from exc

    def report(value: float, text: str) -> None:
        if progress:
            progress(max(0.0, min(1.0, value)), text)

    major = _esptool_major(esptool)
    if major and major < 4:
        raise DependencyError(
            "ESP flashing requires esptool 4 or newer. "
            f"Upgrade it with: {FLASH_EXTRA_COMMAND}"
        )

    report(0.02, f"Connecting to {target.label} on {port}…")
    esp = None
    with _capture_stdio() as capture:
        try:
            try:
                if major >= 5 and hasattr(esptool, "connect_esp"):
                    esp = esptool.connect_esp(
                        port=port,
                        chip="auto",
                        initial_baud=115200,
                        before="no-reset",
                        connect_attempts=connect_attempts,
                    )
                else:
                    connect_mode = "no-reset" if major >= 5 else "no_reset"
                    esp = esptool.detect_chip(  # type: ignore[attr-defined]
                        port=port,
                        baud=115200,
                        connect_mode=connect_mode,
                        connect_attempts=connect_attempts,
                    )
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
                if code != 0:
                    tail = capture.tail()
                    raise FlasherError(
                        "Could not connect to the ESP bootloader"
                        + (f": {tail}" if tail else ".")
                    ) from exc
                raise FlasherError("Could not connect to the ESP bootloader.") from exc
            except FirmwareError:
                raise
            except BaseException as exc:  # noqa: BLE001 - converted to flasher error
                detail = str(exc) or type(exc).__name__
                tail = capture.tail()
                if tail and tail not in detail:
                    detail = f"{detail} ({tail})"
                raise FlasherError(f"Could not connect to the ESP bootloader: {detail}") from exc

            detected = str(getattr(esp, "CHIP_NAME", "") or "")
            if detected and _normalized_chip(detected) != _normalized_chip(target.esp_chip_name):
                raise FlasherError(
                    f"The connected chip is {detected}, not {target.label}. "
                    "Select the matching hardware target before flashing."
                )
            report(0.12, f"Connected to {detected or target.label}…")
            report(0.2, "Erasing and writing firmware at 0x0…")

            command = "write-flash" if major >= 5 else "write_flash"
            argv = [
                "--chip",
                target.esptool_chip,
                "--port",
                port,
                "--baud",
                str(int(baud)),
                command,
                "0x0",
                str(Path(image_path)),
            ]
            try:
                esptool.main(argv, esp=esp)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
                if code != 0:
                    tail = capture.tail()
                    raise FlasherError(
                        "esptool exited with an error" + (f": {tail}" if tail else ".")
                    ) from exc
            except FirmwareError:
                raise
            except BaseException as exc:  # noqa: BLE001 - converted to flasher error
                tail = capture.tail()
                detail = str(exc) or type(exc).__name__
                if tail and tail not in detail:
                    detail = f"{detail} ({tail})"
                raise FlasherError(f"ESP flashing failed: {detail}") from exc
        finally:
            if esp is not None:
                port_obj = getattr(esp, "_port", None)
                if port_obj is not None:
                    with contextlib.suppress(Exception):
                        port_obj.close()
    report(0.98, "Finalizing…")
    report(1.0, "Flash complete.")


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def format_size(size: int | float | None) -> str:
    value = float(size or 0)
    if value < 1024:
        return f"{int(value)} B"
    for unit in ("KB", "MB", "GB"):
        value /= 1024.0
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
    return f"{value:.1f} GB"


def describe_prepared(image: FirmwareImage) -> str:
    target = TARGETS.get(image.target_id)
    target_label = target.label if target else image.target_id
    version = f"{image.version} · " if image.version else ""
    return f"{version}{image.name} · {target_label} · {format_size(image.size)}"


def with_version(image: FirmwareImage, version: str) -> FirmwareImage:
    return replace(image, version=version)
