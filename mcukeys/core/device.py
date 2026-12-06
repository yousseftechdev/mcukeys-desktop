"""CTAP2 command layer for pico-fido authenticators."""

from __future__ import annotations

from collections.abc import Callable

from . import cbor
from .cbor import Raw
from .errors import CtapError
from .models import CredentialInfo, MgmtConfig, RpInfo, parse_mgmt_tlv
from .transport import CTAPHID_CBOR, FidoHidTransport

CTAP_MAKE_CREDENTIAL = 0x01
CTAP_GET_ASSERTION = 0x02
CTAP_GET_INFO = 0x04
CTAP_CLIENT_PIN = 0x06
CTAP_RESET = 0x07
CTAP_GET_NEXT_ASSERTION = 0x08
CTAP_CREDENTIAL_MGMT = 0x0A
CTAP_SELECTION = 0x0B
CTAP_LARGE_BLOBS = 0x0C
CTAP_CONFIG = 0x0D

CTAPHID_VENDOR_CBOR = 0xC1
CTAPHID_MGMT_CONFIG = 0xC2

# Authenticator config vendor command identifiers (from pico-fido ctap.h).
CONFIG_AUT_DISABLE = 0x0001A40F04A25ED9
CONFIG_EA_UPLOAD = 0x0002A674C29A8DCF
CONFIG_MCUV_NOTRQD = 0x000377913E17951F
CONFIG_AUT_ENABLE = 0x00043F56B34285E2
CONFIG_CREDENTIAL_EXPIRE = 0x0004E532E1FEB2FD
CONFIG_NORK = 0x00052B41F53590D3
CONFIG_CREDENTIAL_REVOKE = 0x0005961ECBA040F9
CONFIG_CREDENTIAL_BUTTON = 0x0005ABC39033A930
CONFIG_PIN_POLICY = 0x0007D70FE96C3897

CRED_MGMT_GET_METADATA = 0x01
CRED_MGMT_ENUMERATE_RPS_BEGIN = 0x02
CRED_MGMT_ENUMERATE_RPS_NEXT = 0x03
CRED_MGMT_ENUMERATE_CREDS_BEGIN = 0x04
CRED_MGMT_ENUMERATE_CREDS_NEXT = 0x05
CRED_MGMT_DELETE_CREDENTIAL = 0x06

PIN_POLICY_UPPER = 0x01
PIN_POLICY_LOWER = 0x02
PIN_POLICY_DIGIT = 0x04
PIN_POLICY_SYMBOL = 0x08
PIN_POLICY_ALPHANUMERIC = 0x07
PIN_POLICY_COMPLEX = 0x0F

LogFn = Callable[[str, str], None]


class FidoDevice:
    """High-level CTAP2 operations over an open CTAPHID transport."""

    def __init__(self, transport: FidoHidTransport, log: LogFn | None = None) -> None:
        self.transport = transport
        self.log = log or (lambda level, message: None)
        self.info: dict = {}
        self.mgmt: MgmtConfig | None = None

    # -- low level ---------------------------------------------------------
    def _unwrap(self, response: bytes) -> dict:
        if not response:
            return {}
        status = response[0]
        if status:
            raise CtapError(status)
        if len(response) == 1:
            return {}
        value = cbor.decode(response[1:])
        if not isinstance(value, dict):
            return {"value": value}
        return value

    def _cbor(self, command: int, params: dict | None = None, timeout: float = 20.0) -> dict:
        body = bytes((command,))
        if params is not None:
            body += cbor.encode(params)
        self.log("tx", f"CTAP 0x{command:02X} ({len(body)} bytes)")
        response = self.transport.send(CTAPHID_CBOR, body, timeout=timeout)
        return self._unwrap(response)

    # -- information -------------------------------------------------------
    def get_info(self) -> dict:
        self.info = self._cbor(CTAP_GET_INFO)
        return self.info

    def management_config(self) -> MgmtConfig:
        response = self.transport.send(CTAPHID_MGMT_CONFIG, b"", timeout=3.0)
        # The vendor response is a TLV blob prefixed with its overall length;
        # it does not carry a CTAP status byte.
        self.mgmt = parse_mgmt_tlv(response)
        return self.mgmt

    # -- client PIN --------------------------------------------------------
    def client_pin(self, params: dict, timeout: float = 20.0) -> dict:
        return self._cbor(CTAP_CLIENT_PIN, params, timeout=timeout)

    # -- credential management --------------------------------------------
    def cred_mgmt(
        self,
        subcommand: int,
        params: dict | None = None,
        token: bytes | None = None,
        timeout: float = 20.0,
    ) -> dict:
        from .crypto import hmac_sha256

        params_bytes = cbor.encode(params) if params is not None else b""
        request: dict = {1: subcommand}
        if params is not None:
            request[2] = Raw(params_bytes)
        if token is not None:
            message = bytes((subcommand,)) + params_bytes
            request[3] = 1
            request[4] = hmac_sha256(token, message)[:16]
        return self._cbor(CTAP_CREDENTIAL_MGMT, request, timeout=timeout)

    def credentials_metadata(self, token: bytes) -> dict:
        response = self.cred_mgmt(CRED_MGMT_GET_METADATA, None, token)
        return {
            "existing": int(response.get(1, 0)),
            "remaining": int(response.get(2, 0)),
        }

    def list_relying_parties(self, token: bytes) -> list[RpInfo]:
        result: list[RpInfo] = []
        try:
            first = self.cred_mgmt(CRED_MGMT_ENUMERATE_RPS_BEGIN, None, token)
        except CtapError as exc:
            if exc.code == 0x2E:  # NO_CREDENTIALS
                return []
            raise
        total = int(first.get(5, 1))
        result.append(_parse_rp(first))
        while len(result) < total:
            try:
                item = self.cred_mgmt(CRED_MGMT_ENUMERATE_RPS_NEXT)
            except CtapError as exc:
                if exc.code == 0x2E:
                    break
                raise
            result.append(_parse_rp(item))
        return result

    def list_credentials(self, token: bytes, rp_id_hash: bytes) -> list[CredentialInfo]:
        try:
            first = self.cred_mgmt(
                CRED_MGMT_ENUMERATE_CREDS_BEGIN, {1: rp_id_hash}, token
            )
        except CtapError as exc:
            if exc.code == 0x2E:
                return []
            raise
        total = int(first.get(9, 1))
        result = [_parse_credential(first, total)]
        while len(result) < total:
            try:
                item = self.cred_mgmt(CRED_MGMT_ENUMERATE_CREDS_NEXT)
            except CtapError as exc:
                if exc.code == 0x2E:
                    break
                raise
            result.append(_parse_credential(item, total))
        return result

    def delete_credential(self, token: bytes, credential_id: bytes) -> None:
        # CTAP 2.1 subCommandParams is an integer-keyed map: 2 = descriptor.
        self.cred_mgmt(
            CRED_MGMT_DELETE_CREDENTIAL,
            {2: {"id": credential_id, "type": "public-key"}},
            token,
        )

    # -- authenticator config ---------------------------------------------
    def config(self, subcommand: int, params: dict | None = None, token: bytes = b"") -> None:
        from .crypto import hmac_sha256

        params_bytes = cbor.encode(params) if params is not None else b""
        message = b"\xFF" * 32 + bytes((CTAP_CONFIG, subcommand)) + params_bytes
        request: dict = {1: subcommand}
        if params is not None:
            request[2] = Raw(params_bytes)
        request[3] = 1
        request[4] = hmac_sha256(token, message)[:16]
        self._cbor(CTAP_CONFIG, request)

    def toggle_always_uv(self, token: bytes) -> None:
        self.config(0x02, None, token)

    def enable_enterprise_attestation(self, token: bytes) -> None:
        self.config(0x01, None, token)

    def set_min_pin_length(
        self,
        token: bytes,
        *,
        length: int | None = None,
        rp_ids: list[str] | None = None,
        force_change: bool | None = None,
        pin_policy: bool | None = None,
    ) -> None:
        params: dict = {}
        if length is not None:
            params[1] = length
        if rp_ids is not None:
            params[2] = list(rp_ids)
        if force_change is not None:
            params[3] = force_change
        if pin_policy is not None:
            params[4] = pin_policy
        self.config(0x03, params or None, token)

    def vendor_config(
        self,
        token: bytes,
        vendor_command: int,
        *,
        byte_value: bytes | None = None,
        int_value: int | None = None,
        text_value: str | None = None,
        bool_value: bool | None = None,
    ) -> None:
        params: dict = {1: vendor_command}
        if byte_value is not None:
            params[2] = byte_value
        if int_value is not None:
            params[3] = int_value
        if text_value is not None:
            params[4] = text_value
        if bool_value is not None:
            params[5] = bool_value
        self.config(0xFF, params, token)

    def set_no_resident_keys(self, token: bytes) -> None:
        self.vendor_config(token, CONFIG_NORK)

    def set_make_cred_uv_not_required(self, token: bytes) -> None:
        self.vendor_config(token, CONFIG_MCUV_NOTRQD)

    def set_pin_policy(self, token: bytes, policy: int, url: str | None = None) -> None:
        self.vendor_config(
            token,
            CONFIG_PIN_POLICY,
            int_value=policy,
            byte_value=url.encode("utf-8") if url else None,
        )

    # -- vendor CBOR -------------------------------------------------------
    def vendor_cbor(self, vendor_command: int, params: dict | None = None) -> dict:
        body = bytes((vendor_command,))
        body += cbor.encode(params or {})
        response = self.transport.send(CTAPHID_VENDOR_CBOR, body, timeout=20.0)
        return self._unwrap(response)

    # -- reset -------------------------------------------------------------
    def reset(self, timeout: float = 45.0) -> None:
        self._cbor(CTAP_RESET, None, timeout=timeout)


def _parse_rp(response: dict) -> RpInfo:
    rp = response.get(3) or {}
    rp_id = rp.get("id", "") if isinstance(rp, dict) else str(rp)
    return RpInfo(rp_id=rp_id, rp_id_hash=bytes(response.get(4, b"")))


def _parse_credential(response: dict, total: int) -> CredentialInfo:
    user = response.get(6) or {}
    descriptor = response.get(7) or {}
    credential = CredentialInfo()
    if isinstance(user, dict):
        credential.user_id = bytes(user.get("id", b""))
        credential.user_name = str(user.get("name", ""))
        credential.display_name = str(user.get("displayName", ""))
    if isinstance(descriptor, dict):
        credential.credential_id = bytes(descriptor.get("id", b""))
    public_key = response.get(8)
    if isinstance(public_key, dict):
        credential.public_key = public_key
    credential.cred_protect = int(response.get(10, 0))
    large_blob = response.get(11)
    if isinstance(large_blob, (bytes, bytearray)):
        credential.large_blob_key = bytes(large_blob)
    credential.third_party_payment = bool(response.get(12, False))
    credential.total = total
    return credential
