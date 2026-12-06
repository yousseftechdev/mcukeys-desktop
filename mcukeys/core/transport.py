"""CTAPHID transport over native USB HID.

A FIDO authenticator exposes a 64-byte HID report interface on usage page
``0xF1D0``.  Windows 10 1903+ hides that interface from non-elevated processes,
so the application checks for elevation and offers to relaunch itself.
"""

from __future__ import annotations

import os
import struct
import sys
import threading
import time
from collections.abc import Callable

try:  # pragma: no cover - import guard is exercised at runtime
    import hid
except Exception as exc:  # pragma: no cover
    hid = None  # type: ignore[assignment]
    _HID_IMPORT_ERROR = exc
else:
    _HID_IMPORT_ERROR = None

from .errors import DeviceNotFound, DevicePermissionError, HidError

PACKET_SIZE = 64
FIDO_USAGE_PAGE = 0xF1D0
FIDO_USAGE = 0x01
PICO_VID = 0x2E8A

CTAPHID_PING = 0x81
CTAPHID_MSG = 0x83
CTAPHID_INIT = 0x86
CTAPHID_CBOR = 0x90
CTAPHID_CANCEL = 0x91
CTAPHID_KEEPALIVE = 0xBB
CTAPHID_ERROR = 0xBF

BROADCAST_CID = 0xFFFFFFFF

LogFn = Callable[[str, str], None]
KeepAliveFn = Callable[[int], None]


def _noop_log(level: str, message: str) -> None:  # pragma: no cover
    pass


def hidapi_available() -> bool:
    return hid is not None


def is_elevated() -> bool:
    """Return True when the process can open the FIDO HID interface."""
    if os.name != "nt":
        return True
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # pragma: no cover - best effort
        return False


def enumerate_fido_devices() -> list[dict]:
    """Return FIDO HID interfaces visible to this process."""
    if hid is None:
        raise DeviceNotFound(f"hidapi is not available: {_HID_IMPORT_ERROR}")
    try:
        raw = hid.enumerate()
    except Exception as exc:
        raise DevicePermissionError(f"Could not enumerate HID devices: {exc}") from exc

    devices = []
    for item in raw:
        if item.get("usage_page") != FIDO_USAGE_PAGE:
            continue
        if item.get("usage", FIDO_USAGE) != FIDO_USAGE:
            continue
        devices.append(item)
    devices.sort(key=lambda d: (0 if d.get("vendor_id") == PICO_VID else 1, d.get("path") or b""))
    return devices


def describe_device(item: dict) -> dict:
    return {
        "path": item.get("path"),
        "vendor_id": item.get("vendor_id"),
        "product_id": item.get("product_id"),
        "product": item.get("product_string") or "FIDO Security Key",
        "manufacturer": item.get("manufacturer_string") or "",
        "serial": item.get("serial_number") or "",
        "interface": item.get("interface_number"),
        "is_pico": item.get("vendor_id") == PICO_VID,
    }


class FidoHidTransport:
    """A single CTAPHID channel on a FIDO HID interface."""

    def __init__(
        self,
        path: bytes,
        *,
        log: LogFn | None = None,
        on_keepalive: KeepAliveFn | None = None,
    ) -> None:
        self.path = path
        self.log = log or _noop_log
        self.on_keepalive = on_keepalive
        self._device = None
        self._cid = 0
        self._lock = threading.RLock()
        self._capabilities = 0

    # -- lifecycle ---------------------------------------------------------
    def open(self) -> None:
        if hid is None:
            raise DeviceNotFound(f"hidapi is not available: {_HID_IMPORT_ERROR}")
        device = hid.device()
        try:
            device.open_path(self.path)
        except Exception as exc:
            message = str(exc)
            if not is_elevated():
                raise DevicePermissionError(
                    "Windows blocked access to the FIDO HID interface. "
                    "Run MCUKeys Desktop as administrator."
                ) from exc
            raise DeviceNotFound(f"Could not open the security key: {message}") from exc
        try:
            device.set_nonblocking(False)
        except Exception:
            pass
        self._device = device
        self.log("info", f"Opened HID interface {self.path!r}")

    def close(self) -> None:
        if self._device is not None:
            try:
                self._device.close()
            except Exception:
                pass
            self._device = None
        self._cid = 0

    def __enter__(self) -> "FidoHidTransport":
        self.open()
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    # -- low-level framing -------------------------------------------------
    def _write_packet(self, packet: bytes) -> None:
        assert self._device is not None
        if len(packet) != PACKET_SIZE:
            raise ValueError("CTAPHID packets must be 64 bytes")
        # hidapi on Windows expects the HID report ID as the first byte.
        written = self._device.write(b"\x00" + packet)
        if written is not None and written < 0:
            raise HidError(0x7F, "HID write failed")

    def _read_packet(self, timeout_ms: int) -> bytes | None:
        assert self._device is not None
        try:
            data = self._device.read(PACKET_SIZE, timeout_ms)
        except Exception as exc:
            raise HidError(0x7F, f"HID read failed: {exc}") from exc
        if not data:
            return None
        return bytes(data)

    def _drain(self) -> None:
        for _ in range(8):
            packet = self._read_packet(5)
            if packet is None:
                return

    # -- channel management ------------------------------------------------
    def init(self, timeout: float = 3.0) -> dict:
        with self._lock:
            self._drain()
            nonce = os.urandom(8)
            payload = nonce
            self._write_first(BROADCAST_CID, CTAPHID_INIT, payload)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                remaining = max(1, int((deadline - time.monotonic()) * 1000))
                packet = self._read_packet(remaining)
                if packet is None:
                    continue
                if len(packet) < 19:
                    continue
                cid, cmd = struct.unpack(">IB", packet[:5])
                if cid != BROADCAST_CID or cmd != CTAPHID_INIT:
                    continue
                if packet[7:15] != nonce:
                    continue
                new_cid = struct.unpack(">I", packet[15:19])[0]
                self._cid = new_cid
                self._capabilities = packet[23] if len(packet) > 23 else 0
                self.log("debug", f"Allocated CTAPHID channel 0x{new_cid:08X}")
                return {
                    "cid": new_cid,
                    "protocol": packet[19] if len(packet) > 19 else 0,
                    "version": (
                        packet[20] if len(packet) > 20 else 0,
                        packet[21] if len(packet) > 21 else 0,
                        packet[22] if len(packet) > 22 else 0,
                    ),
                    "capabilities": self._capabilities,
                }
            raise HidError(0x05, "the security key did not answer CTAPHID INIT")

    def _write_first(self, cid: int, cmd: int, payload: bytes) -> None:
        header = struct.pack(">IBH", cid, cmd, len(payload))
        chunk = payload[: PACKET_SIZE - 7]
        packet = header + chunk
        packet += bytes(PACKET_SIZE - len(packet))
        self._write_packet(packet)

    def _write_continuation(self, cid: int, seq: int, chunk: bytes) -> None:
        header = struct.pack(">IB", cid, seq)
        packet = header + chunk[: PACKET_SIZE - 5]
        packet += bytes(PACKET_SIZE - len(packet))
        self._write_packet(packet)

    # -- messaging ---------------------------------------------------------
    def send(self, cmd: int, payload: bytes = b"", timeout: float = 20.0) -> bytes:
        """Send one CTAPHID message and return its response payload."""
        if self._device is None:
            raise DeviceNotFound("The security key is not open")
        with self._lock:
            if not self._cid:
                self.init()
            cid = self._cid
            self._write_first(cid, cmd, payload)
            sent = min(len(payload), PACKET_SIZE - 7)
            seq = 0
            while sent < len(payload):
                chunk = payload[sent : sent + PACKET_SIZE - 5]
                self._write_continuation(cid, seq, chunk)
                sent += len(chunk)
                seq += 1
            return self._read_response(cid, cmd, timeout)

    def _read_response(self, cid: int, cmd: int, timeout: float) -> bytes:
        deadline = time.monotonic() + timeout
        total = 0
        data = bytearray()
        expected_seq = 0
        started = False
        while time.monotonic() < deadline:
            remaining = max(1, int((deadline - time.monotonic()) * 1000))
            packet = self._read_packet(min(remaining, 1000))
            if packet is None:
                continue
            if len(packet) < 5:
                continue
            packet_cid, packet_cmd = struct.unpack(">IB", packet[:5])
            if packet_cid != cid:
                continue
            if packet_cmd == CTAPHID_KEEPALIVE:
                status = packet[5] if len(packet) > 5 else 0
                self.log("debug", f"Keepalive status {status}")
                if self.on_keepalive:
                    self.on_keepalive(status)
                continue
            if packet_cmd == CTAPHID_ERROR:
                code = packet[5] if len(packet) > 5 else 0x7F
                raise HidError(code)
            if not started:
                if packet_cmd != cmd:
                    # A late response from a previous request; ignore it.
                    continue
                if len(packet) < 7:
                    continue
                total = struct.unpack(">H", packet[5:7])[0]
                data += packet[7 : 7 + min(total, PACKET_SIZE - 7)]
                started = True
                if len(data) >= total:
                    return bytes(data[:total])
            else:
                # Continuation packets put the sequence number in the command
                # byte; high-bit commands are responses to other requests.
                sequence = packet_cmd & 0x7F
                if sequence != expected_seq:
                    continue
                expected_seq += 1
                data += packet[5 : 5 + min(total - len(data), PACKET_SIZE - 5)]
                if len(data) >= total:
                    return bytes(data[:total])
        raise HidError(0x05, f"timed out waiting for response to 0x{cmd:02X}")

    def cancel(self) -> None:
        if self._device is None or not self._cid:
            return
        with self._lock:
            self._write_first(self._cid, CTAPHID_CANCEL, b"")

    @property
    def cid(self) -> int:
        return self._cid

    @property
    def capabilities(self) -> int:
        return self._capabilities
