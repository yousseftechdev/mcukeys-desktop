"""Data helpers shared by the protocol layer and the UI."""

from __future__ import annotations

from dataclasses import dataclass, field

CAP_OTP = 0x0001
CAP_U2F = 0x0002
CAP_OPENPGP = 0x0008
CAP_PIV = 0x0010
CAP_OATH = 0x0020
CAP_HSMAUTH = 0x0100
CAP_FIDO2 = 0x0200

CAPABILITY_NAMES = (
    (CAP_FIDO2, "FIDO2"),
    (CAP_U2F, "U2F"),
    (CAP_OTP, "OTP"),
    (CAP_OATH, "OATH"),
    (CAP_PIV, "PIV"),
    (CAP_OPENPGP, "OpenPGP"),
    (CAP_HSMAUTH, "HSM Auth"),
)

FORM_FACTORS = {
    0x00: "Unknown",
    0x01: "USB",
    0x02: "NFC",
    0x03: "Bluetooth",
    0x04: "Hybrid",
}

FLAG_EJECT = 0x80

COSE_ALGORITHMS = {
    -7: "ES256",
    -8: "EdDSA",
    -35: "ES384",
    -36: "ES512",
    -37: "PS256",
    -38: "PS384",
    -39: "PS512",
    -47: "ES256K",
    -257: "RS256",
    -258: "RS384",
    -259: "RS512",
}


def fmt_aaguid(value: bytes) -> str:
    if not value:
        return "-"
    text = value.hex()
    if len(text) == 32:
        return f"{text[0:8]}-{text[8:12]}-{text[12:16]}-{text[16:20]}-{text[20:32]}"
    return text


def capability_names(bits: int) -> list[str]:
    return [name for bit, name in CAPABILITY_NAMES if bits & bit]


def form_factor_name(value: int | None) -> str:
    if value is None:
        return "-"
    return FORM_FACTORS.get(value, f"0x{value:02X}")


def algorithm_name(cose: dict) -> str:
    try:
        alg = cose.get(3, cose.get("alg", 0))
        alg = int(alg)
    except Exception:
        return "?"
    return COSE_ALGORITHMS.get(alg, f"alg {alg}")


@dataclass
class MgmtConfig:
    """The TLV blob returned by the vendor ``0xC2`` management command."""

    serial: bytes = b""
    version: tuple[int, int, int] | None = None
    usb_supported: int = 0
    usb_enabled: int | None = None
    form_factor: int | None = None
    flags: int | None = None
    config_lock: int | None = None
    raw: dict[int, bytes] = field(default_factory=dict)

    @property
    def serial_hex(self) -> str:
        return self.serial.hex().upper() if self.serial else "-"

    @property
    def version_text(self) -> str:
        if not self.version:
            return "-"
        return ".".join(str(part) for part in self.version)

    @property
    def capabilities(self) -> list[str]:
        return capability_names(self.usb_supported)

    @property
    def enabled_capabilities(self) -> list[str]:
        if self.usb_enabled is None:
            return []
        return capability_names(self.usb_enabled)

    @property
    def eject_supported(self) -> bool:
        return bool(self.flags is not None and self.flags & FLAG_EJECT)


def parse_mgmt_tlv(data: bytes) -> MgmtConfig:
    """Parse the management TLV, tolerating an optional length/status byte."""
    if data and data[0] == len(data) - 1:
        data = data[1:]
    config = MgmtConfig()
    index = 0
    while index + 1 < len(data):
        tag = data[index]
        length = data[index + 1]
        value = data[index + 2 : index + 2 + length]
        if len(value) != length:
            break
        config.raw[tag] = value
        index += 2 + length
    if 0x02 in config.raw:
        config.serial = config.raw[0x02]
    if 0x05 in config.raw and len(config.raw[0x05]) >= 3:
        version = config.raw[0x05]
        config.version = (version[0], version[1], version[2])
    if 0x01 in config.raw and len(config.raw[0x01]) >= 2:
        config.usb_supported = int.from_bytes(config.raw[0x01][:2], "big")
    if 0x03 in config.raw and len(config.raw[0x03]) >= 2:
        config.usb_enabled = int.from_bytes(config.raw[0x03][:2], "big")
    if 0x04 in config.raw and config.raw[0x04]:
        config.form_factor = config.raw[0x04][0]
    if 0x08 in config.raw and config.raw[0x08]:
        config.flags = config.raw[0x08][0]
    if 0x0A in config.raw and config.raw[0x0A]:
        config.config_lock = config.raw[0x0A][0]
    return config


@dataclass
class RpInfo:
    rp_id: str
    rp_id_hash: bytes


@dataclass
class CredentialInfo:
    user_id: bytes = b""
    user_name: str = ""
    display_name: str = ""
    credential_id: bytes = b""
    public_key: dict | None = None
    cred_protect: int = 0
    third_party_payment: bool = False
    total: int = 0
    large_blob_key: bytes | None = None

    @property
    def label(self) -> str:
        return self.user_name or self.display_name or "(unnamed account)"

    @property
    def subtitle(self) -> str:
        if self.display_name and self.display_name != self.user_name:
            return self.display_name
        return self.credential_id.hex()[:24] + "..." if self.credential_id else ""

    @property
    def cred_protect_label(self) -> str:
        return {
            0x01: "UV optional",
            0x02: "UV optional with list",
            0x03: "UV required",
        }.get(self.cred_protect, f"0x{self.cred_protect:02X}")
