"""Connection state and high-level pico-fido operations."""

from __future__ import annotations

from collections.abc import Callable

from .device import FidoDevice
from .models import CredentialInfo, MgmtConfig, RpInfo
from .pin import PinProtocol
from .transport import FidoHidTransport

LogFn = Callable[[str, str], None]
KeepAliveFn = Callable[[int], None]


class Session:
    """An open connection to one authenticator."""

    def __init__(self) -> None:
        self.transport: FidoHidTransport | None = None
        self.device: FidoDevice | None = None
        self.descriptor: dict = {}
        self.info: dict = {}
        self.mgmt: MgmtConfig | None = None
        self.token: bytes | None = None
        self.token_permissions: int = 0
        self.keepalive_status: int | None = None

    # -- lifecycle ---------------------------------------------------------
    def connect(
        self,
        descriptor: dict,
        *,
        log: LogFn | None = None,
        on_keepalive: KeepAliveFn | None = None,
    ) -> "Session":
        transport = FidoHidTransport(
            descriptor["path"], log=log, on_keepalive=on_keepalive
        )
        transport.open()
        try:
            transport.init()
            device = FidoDevice(transport, log=log)
            info = device.get_info()
            mgmt: MgmtConfig | None
            try:
                mgmt = device.management_config()
            except Exception:
                mgmt = None
        except Exception:
            transport.close()
            raise
        self.transport = transport
        self.device = device
        self.descriptor = descriptor
        self.info = info
        self.mgmt = mgmt
        self.token = None
        self.token_permissions = 0
        return self

    def disconnect(self) -> None:
        if self.transport is not None:
            self.transport.close()
        self.transport = None
        self.device = None
        self.info = {}
        self.mgmt = None
        self.token = None
        self.token_permissions = 0

    def refresh(self) -> None:
        if not self.device:
            raise RuntimeError("not connected")
        self.info = self.device.get_info()
        try:
            self.mgmt = self.device.management_config()
        except Exception:
            self.mgmt = None

    # -- descriptive properties -------------------------------------------
    @property
    def connected(self) -> bool:
        return self.device is not None

    @property
    def path(self) -> bytes | None:
        return self.descriptor.get("path")

    @property
    def product(self) -> str:
        return self.descriptor.get("product") or "Pico Security Key"

    @property
    def manufacturer(self) -> str:
        return self.descriptor.get("manufacturer") or ""

    @property
    def serial(self) -> str:
        return self.descriptor.get("serial") or ""

    @property
    def vendor_id(self) -> int:
        return int(self.descriptor.get("vendor_id") or 0)

    @property
    def product_id(self) -> int:
        return int(self.descriptor.get("product_id") or 0)

    @property
    def is_pico(self) -> bool:
        return bool(self.descriptor.get("is_pico"))

    @property
    def versions(self) -> list[str]:
        value = self.info.get(1)
        return [str(item) for item in value] if isinstance(value, list) else []

    @property
    def extensions(self) -> list[str]:
        value = self.info.get(2)
        return [str(item) for item in value] if isinstance(value, list) else []

    @property
    def aaguid(self) -> bytes:
        value = self.info.get(3)
        return bytes(value) if isinstance(value, (bytes, bytearray)) else b""

    @property
    def options(self) -> dict:
        value = self.info.get(4)
        return value if isinstance(value, dict) else {}

    @property
    def algorithms(self) -> list[dict]:
        value = self.info.get(0x0A)
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    @property
    def transports(self) -> list[str]:
        value = self.info.get(9)
        return [str(item) for item in value] if isinstance(value, list) else []

    @property
    def pin_set(self) -> bool:
        return bool(self.options.get("clientPin", False))

    @property
    def min_pin_length(self) -> int:
        value = self.info.get(0x0D, 4)
        return int(value) if isinstance(value, int) else 4

    @property
    def supported_config_commands(self) -> list[int]:
        value = self.info.get(0x15, [])
        return [int(item) for item in value] if isinstance(value, list) else []

    def supports_config(self, vendor_command: int) -> bool:
        commands = self.supported_config_commands
        return not commands or vendor_command in commands

    @property
    def max_pin_length(self) -> int:
        value = self.info.get(0x1D, 63)
        return int(value) if isinstance(value, int) else 63

    @property
    def force_pin_change(self) -> bool:
        return bool(self.info.get(0x0C, False))

    @property
    def pin_policy_present(self) -> bool:
        return bool(self.info.get(0x1B, False))

    @property
    def pin_policy_url(self) -> str:
        value = self.info.get(0x1C, b"")
        if isinstance(value, (bytes, bytearray)):
            return bytes(value).decode("utf-8", "replace")
        return ""

    @property
    def firmware_version(self) -> int:
        value = self.info.get(0x0E, 0)
        return int(value) if isinstance(value, int) else 0

    @property
    def firmware_text(self) -> str:
        version = self.firmware_version
        if not version:
            return "-"
        return f"{version >> 8}.{version & 0xFF}"

    # -- PIN ---------------------------------------------------------------
    def get_retries(self) -> tuple[int, bool]:
        if not self.device:
            raise RuntimeError("not connected")
        return PinProtocol(self.device).get_retries()

    def ensure_token(self, permissions: int, pin: str) -> bytes:
        if not self.device:
            raise RuntimeError("not connected")
        if self.token and (self.token_permissions & permissions) == permissions:
            return self.token
        protocol = PinProtocol(self.device).begin()
        token = protocol.get_token(pin, permissions)
        self.token = token
        self.token_permissions = permissions
        return token

    def clear_token(self) -> None:
        self.token = None
        self.token_permissions = 0

    def set_pin(self, pin: str) -> None:
        if not self.device:
            raise RuntimeError("not connected")
        PinProtocol(self.device).begin().set_pin(pin)
        self.clear_token()

    def change_pin(self, current: str, new: str) -> None:
        if not self.device:
            raise RuntimeError("not connected")
        PinProtocol(self.device).begin().change_pin(current, new)
        self.clear_token()

    # -- passkeys ----------------------------------------------------------
    def credentials_metadata(self, token: bytes) -> dict:
        if not self.device:
            raise RuntimeError("not connected")
        return self.device.credentials_metadata(token)

    def list_relying_parties(self, token: bytes) -> list[RpInfo]:
        if not self.device:
            raise RuntimeError("not connected")
        return self.device.list_relying_parties(token)

    def list_credentials(self, token: bytes, rp_id_hash: bytes) -> list[CredentialInfo]:
        if not self.device:
            raise RuntimeError("not connected")
        return self.device.list_credentials(token, rp_id_hash)

    def delete_credential(self, token: bytes, credential_id: bytes) -> None:
        if not self.device:
            raise RuntimeError("not connected")
        self.device.delete_credential(token, credential_id)

    # -- config ------------------------------------------------------------
    def toggle_always_uv(self, token: bytes) -> None:
        assert self.device
        self.device.toggle_always_uv(token)

    def enable_enterprise_attestation(self, token: bytes) -> None:
        assert self.device
        self.device.enable_enterprise_attestation(token)

    def set_min_pin_length(
        self,
        token: bytes,
        *,
        length: int | None = None,
        force_change: bool | None = None,
        rp_ids: list[str] | None = None,
        pin_policy: bool | None = None,
    ) -> None:
        assert self.device
        self.device.set_min_pin_length(
            token,
            length=length,
            force_change=force_change,
            rp_ids=rp_ids,
            pin_policy=pin_policy,
        )

    def set_no_resident_keys(self, token: bytes) -> None:
        assert self.device
        self.device.set_no_resident_keys(token)

    def set_make_cred_uv_not_required(self, token: bytes) -> None:
        assert self.device
        self.device.set_make_cred_uv_not_required(token)

    def set_pin_policy(self, token: bytes, policy: int, url: str = "") -> None:
        assert self.device
        self.device.set_pin_policy(token, policy, url or None)

    def reset(self) -> None:
        assert self.device
        self.device.reset()
        self.clear_token()
