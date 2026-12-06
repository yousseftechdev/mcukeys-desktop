"""Minimal CBOR (RFC 8949) encoder/decoder.

Only the subset used by CTAP2 is implemented, plus a :class:`Raw` wrapper that
lets callers splice pre-encoded CBOR into a larger structure.  That wrapper is
important for pico-fido's vendor config command, whose PIN signature covers the
exact bytes of the sub-command parameter map.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass


class CborError(ValueError):
    """Raised when a CBOR document cannot be encoded or decoded."""


@dataclass(frozen=True)
class Raw:
    """A blob of already-encoded CBOR to embed verbatim."""

    data: bytes


@dataclass(frozen=True)
class Tagged:
    """A CBOR tagged value."""

    tag: int
    value: object


def _head(major: int, value: int) -> bytes:
    if value < 0:
        raise CborError("negative argument to _head")
    if value < 24:
        return bytes(((major << 5) | value,))
    if value < 0x100:
        return bytes(((major << 5) | 24, value))
    if value < 0x10000:
        return bytes(((major << 5) | 25,)) + struct.pack(">H", value)
    if value < 0x100000000:
        return bytes(((major << 5) | 26,)) + struct.pack(">I", value)
    if value < 0x10000000000000000:
        return bytes(((major << 5) | 27,)) + struct.pack(">Q", value)
    raise CborError("integer is too large for CBOR")


def encode(value: object) -> bytes:
    """Encode *value* as CBOR bytes."""
    out = bytearray()
    _encode(value, out)
    return bytes(out)


def _encode(value: object, out: bytearray) -> None:
    if isinstance(value, Raw):
        out += value.data
    elif value is None:
        out.append(0xF6)
    elif value is True:
        out.append(0xF5)
    elif value is False:
        out.append(0xF4)
    elif isinstance(value, int):
        if value >= 0:
            out += _head(0, value)
        else:
            out += _head(1, -1 - value)
    elif isinstance(value, (bytes, bytearray, memoryview)):
        data = bytes(value)
        out += _head(2, len(data))
        out += data
    elif isinstance(value, str):
        data = value.encode("utf-8")
        out += _head(3, len(data))
        out += data
    elif isinstance(value, (list, tuple)):
        out += _head(4, len(value))
        for item in value:
            _encode(item, out)
    elif isinstance(value, dict):
        items = list(value.items())
        try:
            items.sort(key=lambda kv: kv[0])
        except TypeError:
            pass
        out += _head(5, len(items))
        for key, item in items:
            _encode(key, out)
            _encode(item, out)
    elif isinstance(value, Tagged):
        out += _head(6, value.tag)
        _encode(value.value, out)
    else:  # pragma: no cover - defensive
        raise CborError(f"cannot encode {type(value).__name__}")


class _Reader:
    __slots__ = ("data", "pos")

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def _take(self, count: int) -> bytes:
        end = self.pos + count
        if end > len(self.data):
            raise CborError("truncated CBOR document")
        chunk = self.data[self.pos : end]
        self.pos = end
        return chunk

    def _argument(self, additional: int) -> int:
        if additional < 24:
            return additional
        if additional == 24:
            return self._take(1)[0]
        if additional == 25:
            return struct.unpack(">H", self._take(2))[0]
        if additional == 26:
            return struct.unpack(">I", self._take(4))[0]
        if additional == 27:
            return struct.unpack(">Q", self._take(8))[0]
        if additional == 31:
            raise CborError("indefinite-length items are not supported")
        raise CborError(f"reserved additional information value {additional}")

    def value(self) -> object:
        if self.pos >= len(self.data):
            raise CborError("unexpected end of CBOR document")
        initial = self._take(1)[0]
        major = initial >> 5
        additional = initial & 0x1F

        if major == 7:
            if additional == 20:
                return False
            if additional == 21:
                return True
            if additional == 22:
                return None
            if additional == 23:
                return None  # undefined
            if additional == 25:
                return _decode_half(struct.unpack(">H", self._take(2))[0])
            if additional == 26:
                return struct.unpack(">f", self._take(4))[0]
            if additional == 27:
                return struct.unpack(">d", self._take(8))[0]
            return additional

        argument = self._argument(additional)

        if major == 0:
            return argument
        if major == 1:
            return -1 - argument
        if major == 2:
            return self._take(argument)
        if major == 3:
            return self._take(argument).decode("utf-8", "replace")
        if major == 4:
            return [self.value() for _ in range(argument)]
        if major == 5:
            result: dict[object, object] = {}
            for _ in range(argument):
                key = self.value()
                result[key] = self.value()
            return result
        if major == 6:
            return Tagged(argument, self.value())
        raise CborError(f"unsupported CBOR major type {major}")


def _decode_half(bits: int) -> float:
    sign = -1.0 if bits & 0x8000 else 1.0
    exponent = (bits >> 10) & 0x1F
    mantissa = bits & 0x3FF
    if exponent == 0:
        return sign * 2.0**-14 * (mantissa / 1024.0)
    if exponent == 31:
        return sign * (float("inf") if mantissa == 0 else float("nan"))
    return sign * 2.0 ** (exponent - 15) * (1.0 + mantissa / 1024.0)


def decode(data: bytes) -> object:
    """Decode one CBOR value from *data*."""
    return _Reader(bytes(data)).value()
