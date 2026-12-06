"""CTAP2 PIN protocol v1 (ECDH P-256 + AES-256-CBC + HMAC-SHA256)."""

from __future__ import annotations

from . import crypto

CTAP_PERMISSION_MC = 0x01
CTAP_PERMISSION_GA = 0x02
CTAP_PERMISSION_CM = 0x04
CTAP_PERMISSION_BE = 0x08
CTAP_PERMISSION_LBW = 0x10
CTAP_PERMISSION_ACFG = 0x20
CTAP_PERMISSION_PCMR = 0x40

CLIENT_PIN_GET_RETRIES = 0x01
CLIENT_PIN_GET_KEY_AGREEMENT = 0x02
CLIENT_PIN_SET_PIN = 0x03
CLIENT_PIN_CHANGE_PIN = 0x04
CLIENT_PIN_GET_PIN_TOKEN = 0x05
CLIENT_PIN_GET_PIN_UV_AUTH_TOKEN = 0x09


def cose_key(public: tuple[int, int]) -> dict:
    x, y = public
    return {
        1: 2,  # kty: EC2
        3: -25,  # alg: ECDH-ES + HKDF-256
        -1: 1,  # crv: P-256
        -2: x.to_bytes(32, "big"),
        -3: y.to_bytes(32, "big"),
    }


class PinProtocol:
    """One ephemeral key-agreement session for a PIN operation."""

    def __init__(self, device) -> None:
        self.device = device
        self.shared_secret: bytes = b""
        self.public_key: tuple[int, int] | None = None
        self._private_key: int = 0

    def begin(self) -> "PinProtocol":
        response = self.device.client_pin(
            {1: 1, 2: CLIENT_PIN_GET_KEY_AGREEMENT}, timeout=10.0
        )
        cose = response.get(1)
        if not isinstance(cose, dict):
            raise ValueError("authenticator did not return a key agreement key")
        try:
            peer = (int.from_bytes(cose[-2], "big"), int.from_bytes(cose[-3], "big"))
        except (KeyError, TypeError) as exc:
            raise ValueError("malformed key agreement key") from exc
        self._private_key, self.public_key = crypto.p256_generate()
        x = crypto.p256_ecdh(self._private_key, peer)
        self.shared_secret = crypto.sha256(x)
        return self

    # -- primitives --------------------------------------------------------
    def encrypt(self, plaintext: bytes) -> bytes:
        return crypto.aes_cbc_encrypt(self.shared_secret, plaintext)

    def decrypt(self, ciphertext: bytes) -> bytes:
        return crypto.aes_cbc_decrypt(self.shared_secret, ciphertext)

    def authenticate(self, message: bytes) -> bytes:
        return crypto.hmac_sha256(self.shared_secret, message)[:16]

    def pin_hash_enc(self, pin: str) -> bytes:
        return self.encrypt(crypto.sha256(pin.encode("utf-8"))[:16])

    # -- high-level commands ----------------------------------------------
    def get_token(self, pin: str, permissions: int) -> bytes:
        if not self.public_key:
            raise RuntimeError("begin() must be called first")
        params = {
            1: 1,
            2: CLIENT_PIN_GET_PIN_UV_AUTH_TOKEN,
            3: cose_key(self.public_key),
            6: self.pin_hash_enc(pin),
            9: permissions,
        }
        response = self.device.client_pin(params, timeout=20.0)
        encrypted = response.get(2)
        if not isinstance(encrypted, (bytes, bytearray)):
            raise ValueError("authenticator did not return a PIN token")
        token = self.decrypt(bytes(encrypted))
        if len(token) != 32:
            raise ValueError("authenticator returned a malformed PIN token")
        return token

    def set_pin(self, new_pin: str) -> None:
        if not self.public_key:
            raise RuntimeError("begin() must be called first")
        padded = new_pin.encode("utf-8").ljust(64, b"\x00")
        if len(padded) != 64:
            raise ValueError("PIN is too long")
        encrypted = self.encrypt(padded)
        auth = self.authenticate(encrypted)
        params = {
            1: 1,
            2: CLIENT_PIN_SET_PIN,
            3: cose_key(self.public_key),
            4: auth,
            5: encrypted,
        }
        self.device.client_pin(params, timeout=20.0)

    def change_pin(self, current_pin: str, new_pin: str) -> None:
        if not self.public_key:
            raise RuntimeError("begin() must be called first")
        padded = new_pin.encode("utf-8").ljust(64, b"\x00")
        if len(padded) != 64:
            raise ValueError("PIN is too long")
        new_pin_enc = self.encrypt(padded)
        current_hash_enc = self.pin_hash_enc(current_pin)
        auth = self.authenticate(new_pin_enc + current_hash_enc)
        params = {
            1: 1,
            2: CLIENT_PIN_CHANGE_PIN,
            3: cose_key(self.public_key),
            4: auth,
            5: new_pin_enc,
            6: current_hash_enc,
        }
        self.device.client_pin(params, timeout=20.0)

    def get_retries(self) -> tuple[int, bool]:
        response = self.device.client_pin(
            {1: 1, 2: CLIENT_PIN_GET_RETRIES}, timeout=10.0
        )
        retries = int(response.get(3, 8))
        power_cycle = bool(response.get(4, False))
        return retries, power_cycle
