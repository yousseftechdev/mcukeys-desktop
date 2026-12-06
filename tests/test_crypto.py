"""Cryptographic primitive tests."""

from __future__ import annotations

import hashlib
import hmac

from mcukeys.core import crypto
from mcukeys.core.pin import PinProtocol


def test_aes256_block_vector() -> None:
    key = bytes(range(32))
    plaintext = bytes.fromhex("00112233445566778899aabbccddeeff")
    expected = bytes.fromhex("8ea2b7ca516745bfeafc49904b496089")
    ciphertext = crypto._encrypt_block(key, plaintext)
    assert ciphertext == expected
    assert crypto._decrypt_block(key, ciphertext) == plaintext


def test_aes256_cbc_nist_vector() -> None:
    key = bytes.fromhex(
        "603deb1015ca71be2b73aef0857d7781"
        "1f352c073b6108d72d9810a30914dff4"
    )
    iv = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    plaintext = bytes.fromhex(
        "6bc1bee22e409f96e93d7e117393172a"
        "ae2d8a571e03ac9c9eb76fac45af8e51"
    )
    expected = bytes.fromhex(
        "f58c4c04d6e5f1ba779eabfb5f7bfbd6"
        "9cfc4e967edb808d679f777bc6702c7d"
    )
    assert crypto.aes_cbc_encrypt(key, plaintext, iv) == expected
    assert crypto.aes_cbc_decrypt(key, expected, iv) == plaintext


def test_zero_iv_is_default() -> None:
    key = bytes(32)
    data = bytes(16)
    assert crypto.aes_cbc_encrypt(key, data) == crypto.aes_cbc_encrypt(
        key, data, bytes(16)
    )


def test_hmac_sha256_vector() -> None:
    # RFC 4231, test case 2.
    key = b"Jefe"
    data = b"what do ya want for nothing?"
    expected = bytes.fromhex(
        "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"
    )
    assert crypto.hmac_sha256(key, data) == expected


def test_p256_generator_is_on_curve() -> None:
    assert crypto.p256_is_on_curve((crypto.P256_GX, crypto.P256_GY))
    assert not crypto.p256_is_on_curve((crypto.P256_GX, crypto.P256_GY + 1))


def test_p256_ecdh_is_symmetric() -> None:
    private_a, public_a = crypto.p256_generate()
    private_b, public_b = crypto.p256_generate()
    shared_a = crypto.p256_ecdh(private_a, public_b)
    shared_b = crypto.p256_ecdh(private_b, public_a)
    assert shared_a == shared_b
    assert len(shared_a) == 32


def test_pin_protocol_primitives() -> None:
    protocol = PinProtocol(device=None)
    protocol.shared_secret = bytes(range(32))
    plaintext = b"\x01" * 32
    ciphertext = protocol.encrypt(plaintext)
    assert protocol.decrypt(ciphertext) == plaintext
    assert protocol.authenticate(b"hello") == crypto.hmac_sha256(
        protocol.shared_secret, b"hello"
    )[:16]

    pin = "1234"
    expected = crypto.aes_cbc_encrypt(
        protocol.shared_secret, hashlib.sha256(pin.encode()).digest()[:16]
    )
    assert protocol.pin_hash_enc(pin) == expected


def test_constant_time_compare() -> None:
    assert crypto.constant_time_compare(b"abc", b"abc")
    assert not crypto.constant_time_compare(b"abc", b"abd")


def test_hmac_matches_stdlib() -> None:
    key = b"key"
    data = b"data"
    assert crypto.hmac_sha256(key, data) == hmac.new(
        key, data, hashlib.sha256
    ).digest()
