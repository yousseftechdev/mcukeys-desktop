"""Model and management TLV tests."""

from __future__ import annotations

from mcukeys.core.models import (
    CredentialInfo,
    algorithm_name,
    capability_names,
    fmt_aaguid,
    form_factor_name,
    parse_mgmt_tlv,
)


def test_parse_mgmt_tlv_with_length_prefix() -> None:
    payload = bytes.fromhex(
        "01"  # tag USB supported
        "02" "02" "23"  # 0x0223
        "02" "04" "00" "d2" "51" "85"  # serial
        "04" "01" "01"  # form factor USB
        "05" "03" "08" "00" "00"  # version 8.0.0
        "08" "01" "80"  # flags
        "0a" "01" "00"  # config lock
    )
    data = bytes((len(payload),)) + payload
    config = parse_mgmt_tlv(data)
    assert config.usb_supported == 0x0223
    assert config.serial.hex() == "00d25185"
    assert config.version == (8, 0, 0)
    assert config.form_factor == 1
    assert config.flags == 0x80
    assert config.eject_supported
    assert config.config_lock == 0
    assert "FIDO2" in config.capabilities
    assert "U2F" in config.capabilities


def test_parse_mgmt_tlv_without_prefix() -> None:
    payload = bytes.fromhex("020400d25185")
    config = parse_mgmt_tlv(payload)
    assert config.serial.hex() == "00d25185"


def test_algorithm_name_supports_cose_and_getinfo_shapes() -> None:
    assert algorithm_name({3: -7}) == "ES256"
    assert algorithm_name({"alg": -35, "type": "public-key"}) == "ES384"
    assert algorithm_name({3: -999}) == "alg -999"


def test_formatters() -> None:
    assert fmt_aaguid(bytes.fromhex("89fb94b706c936739b7e30526d968145")) == (
        "89fb94b7-06c9-3673-9b7e-30526d968145"
    )
    assert fmt_aaguid(b"") == "-"
    assert form_factor_name(1) == "USB"
    assert form_factor_name(99) == "0x63"
    assert capability_names(0x0202) == ["FIDO2", "U2F"]


def test_credential_labels() -> None:
    credential = CredentialInfo(
        user_name="alice@example.com",
        display_name="Alice",
        credential_id=b"\x01\x02",
    )
    assert credential.label == "alice@example.com"
    assert credential.subtitle == "Alice"
    assert credential.cred_protect_label == "0x00"
