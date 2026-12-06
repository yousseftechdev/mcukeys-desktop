"""CTAPHID framing and channel tests."""

from __future__ import annotations

import struct

import pytest

from mcukeys.core.errors import HidError
from mcukeys.core.transport import (
    BROADCAST_CID,
    CTAPHID_CBOR,
    CTAPHID_ERROR,
    CTAPHID_INIT,
    CTAPHID_KEEPALIVE,
    FidoHidTransport,
    PACKET_SIZE,
)


class Recorder(FidoHidTransport):
    def __init__(self) -> None:
        super().__init__(b"fake")
        self.packets: list[bytes] = []

    def _write_packet(self, packet: bytes) -> None:
        assert len(packet) == PACKET_SIZE
        self.packets.append(packet)


class FakeTransport(FidoHidTransport):
    def __init__(self, responses: list[bytes | None]) -> None:
        super().__init__(b"fake")
        self.responses = list(responses)
        self.packets: list[bytes] = []
        self._device = object()

    def _write_packet(self, packet: bytes) -> None:
        self.packets.append(packet)

    def _read_packet(self, timeout_ms: int) -> bytes | None:
        if not self.responses:
            return None
        return self.responses.pop(0)


def _packet(cid: int, cmd: int, payload: bytes, total: int | None = None) -> bytes:
    data = struct.pack(">IBH", cid, cmd, len(payload) if total is None else total) + payload
    return data.ljust(PACKET_SIZE, b"\x00")


def _short_packet(cid: int, cmd: int, payload: bytes) -> bytes:
    """A CTAPHID packet without the two-byte length (keepalive, error, cont.)."""
    data = struct.pack(">IB", cid, cmd) + payload
    return data.ljust(PACKET_SIZE, b"\x00")


def test_first_packet_layout() -> None:
    recorder = Recorder()
    recorder._write_first(0x01020304, CTAPHID_CBOR, bytes(range(57)))
    packet = recorder.packets[0]
    cid, cmd, length = struct.unpack(">IBH", packet[:7])
    assert cid == 0x01020304
    assert cmd == CTAPHID_CBOR
    assert length == 57
    assert packet[7:64] == bytes(range(57))


def test_continuation_packets() -> None:
    recorder = Recorder()
    recorder._write_first(0x01020304, CTAPHID_CBOR, bytes(200))
    recorder._write_continuation(0x01020304, 0, bytes(59))
    recorder._write_continuation(0x01020304, 1, bytes(59))
    assert len(recorder.packets) == 3
    for sequence, packet in enumerate(recorder.packets[1:]):
        cid, cmd = struct.unpack(">IB", packet[:5])
        assert cid == 0x01020304
        assert cmd == sequence


def test_init_parses_response() -> None:
    transport = FakeTransport([None, None])
    # The response packet is built after the request nonce is known, so use a
    # small shim that answers once the INIT packet has been written.
    original_write = transport._write_packet

    def write(packet: bytes) -> None:
        original_write(packet)
        if len(transport.packets) == 1:
            nonce = packet[7:15]
            transport.responses.append(
                _packet(
                    BROADCAST_CID,
                    CTAPHID_INIT,
                    nonce
                    + struct.pack(">I", 0x11223344)
                    + bytes((2, 1, 0, 0, 0x05)),
                )
            )

    transport._write_packet = write  # type: ignore[method-assign]
    info = transport.init(timeout=1.0)
    assert info["cid"] == 0x11223344
    assert info["protocol"] == 2
    assert info["version"] == (1, 0, 0)
    assert info["capabilities"] == 0x05
    assert transport.cid == 0x11223344


def test_send_returns_payload() -> None:
    payload = b"\x00" + b"hello"
    transport = FakeTransport([_packet(0x01, CTAPHID_CBOR, payload)])
    transport._cid = 0x01
    assert transport.send(CTAPHID_CBOR, b"request", timeout=1.0) == payload


def test_send_handles_keepalive() -> None:
    payload = b"\x00ok"
    keepalive = _short_packet(0x01, CTAPHID_KEEPALIVE, b"\x01")
    transport = FakeTransport([keepalive, _packet(0x01, CTAPHID_CBOR, payload)])
    transport._cid = 0x01
    seen: list[int] = []
    transport.on_keepalive = seen.append
    assert transport.send(CTAPHID_CBOR, b"", timeout=1.0) == payload
    assert seen == [1]


def test_error_packet_raises() -> None:
    error = _short_packet(0x01, CTAPHID_ERROR, b"\x04")
    transport = FakeTransport([error])
    transport._cid = 0x01
    with pytest.raises(HidError) as info:
        transport.send(CTAPHID_CBOR, b"", timeout=1.0)
    assert info.value.code == 0x04


def test_large_response_is_reassembled() -> None:
    payload = bytes(range(200))
    first = _packet(0x01, CTAPHID_CBOR, payload[:57], total=len(payload))
    second = _short_packet(0x01, 0, payload[57:116])
    third = _short_packet(0x01, 1, payload[116:175])
    fourth = _short_packet(0x01, 2, payload[175:])
    transport = FakeTransport([first, second, third, fourth])
    transport._cid = 0x01
    assert transport.send(CTAPHID_CBOR, b"", timeout=1.0) == payload
