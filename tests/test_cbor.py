"""CBOR encoder/decoder tests."""

from __future__ import annotations

import pytest

from mcukeys.core import cbor
from mcukeys.core.cbor import CborError, Raw, Tagged


def test_roundtrip_structures() -> None:
    value = {
        "name": "pico",
        "count": 42,
        "negative": -7,
        "bytes": b"\x00\x01\xff",
        "list": [1, 2, True, False, None],
        "nested": {"a": {"b": [3, 4]}},
    }
    assert cbor.decode(cbor.encode(value)) == value


def test_integer_boundaries() -> None:
    for number in (0, 23, 24, 255, 256, 65535, 65536, 2**32 - 1, 2**32, 2**63):
        assert cbor.decode(cbor.encode(number)) == number
        assert cbor.decode(cbor.encode(-1 - number)) == -1 - number


def test_known_vector() -> None:
    assert cbor.encode({"a": 1, "b": [2, 3]}) == bytes.fromhex("a26161016162820203")


def test_map_keys_are_sorted() -> None:
    encoded = cbor.encode({3: "c", 1: "a", 2: "b"})
    assert encoded == bytes.fromhex("a3016161026162036163")


def test_raw_embedding() -> None:
    inner = cbor.encode({2: 3})
    encoded = cbor.encode({1: Raw(inner)})
    assert cbor.decode(encoded) == {1: {2: 3}}


def test_tagged_value() -> None:
    encoded = cbor.encode(Tagged(24, b"data"))
    decoded = cbor.decode(encoded)
    assert isinstance(decoded, Tagged)
    assert decoded.tag == 24
    assert decoded.value == b"data"


def test_truncated_document() -> None:
    with pytest.raises(CborError):
        cbor.decode(b"\x82\x01")


def test_indefinite_length_rejected() -> None:
    with pytest.raises(CborError):
        cbor.decode(b"\x5f\x41\x00\xff")
