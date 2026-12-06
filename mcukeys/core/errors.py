"""Error types and human-friendly descriptions for CTAP/CTAPHID failures."""

from __future__ import annotations

CTAP_ERROR_NAMES: dict[int, str] = {
    0x00: "CTAP2_OK",
    0x01: "CTAP1_ERR_INVALID_COMMAND",
    0x02: "CTAP1_ERR_INVALID_PARAMETER",
    0x03: "CTAP1_ERR_INVALID_LENGTH",
    0x04: "CTAP1_ERR_INVALID_SEQ",
    0x05: "CTAP1_ERR_TIMEOUT",
    0x06: "CTAP1_ERR_CHANNEL_BUSY",
    0x0A: "CTAP1_ERR_LOCK_REQUIRED",
    0x0B: "CTAP1_ERR_INVALID_CHANNEL",
    0x11: "CTAP2_ERR_CBOR_UNEXPECTED_TYPE",
    0x12: "CTAP2_ERR_INVALID_CBOR",
    0x14: "CTAP2_ERR_MISSING_PARAMETER",
    0x15: "CTAP2_ERR_LIMIT_EXCEEDED",
    0x17: "CTAP2_ERR_FP_DATABASE_FULL",
    0x18: "CTAP2_ERR_LARGE_BLOB_STORAGE_FULL",
    0x19: "CTAP2_ERR_CREDENTIAL_EXCLUDED",
    0x21: "CTAP2_ERR_PROCESSING",
    0x22: "CTAP2_ERR_INVALID_CREDENTIAL",
    0x23: "CTAP2_ERR_USER_ACTION_PENDING",
    0x24: "CTAP2_ERR_OPERATION_PENDING",
    0x25: "CTAP2_ERR_NO_OPERATIONS",
    0x26: "CTAP2_ERR_UNSUPPORTED_ALGORITHM",
    0x27: "CTAP2_ERR_OPERATION_DENIED",
    0x28: "CTAP2_ERR_KEY_STORE_FULL",
    0x2B: "CTAP2_ERR_UNSUPPORTED_OPTION",
    0x2C: "CTAP2_ERR_INVALID_OPTION",
    0x2D: "CTAP2_ERR_KEEPALIVE_CANCEL",
    0x2E: "CTAP2_ERR_NO_CREDENTIALS",
    0x2F: "CTAP2_ERR_USER_ACTION_TIMEOUT",
    0x30: "CTAP2_ERR_NOT_ALLOWED",
    0x31: "CTAP2_ERR_PIN_INVALID",
    0x32: "CTAP2_ERR_PIN_BLOCKED",
    0x33: "CTAP2_ERR_PIN_AUTH_INVALID",
    0x34: "CTAP2_ERR_PIN_AUTH_BLOCKED",
    0x35: "CTAP2_ERR_PIN_NOT_SET",
    0x36: "CTAP2_ERR_PUAT_REQUIRED",
    0x37: "CTAP2_ERR_PIN_POLICY_VIOLATION",
    0x39: "CTAP2_ERR_REQUEST_TOO_LARGE",
    0x3A: "CTAP2_ERR_ACTION_TIMEOUT",
    0x3B: "CTAP2_ERR_UP_REQUIRED",
    0x3C: "CTAP2_ERR_UV_BLOCKED",
    0x3D: "CTAP2_ERR_INTEGRITY_FAILURE",
    0x3E: "CTAP2_ERR_INVALID_SUBCOMMAND",
    0x3F: "CTAP2_ERR_UV_INVALID",
    0x40: "CTAP2_ERR_UNAUTHORIZED_PERMISSION",
    0x7F: "CTAP1_ERR_OTHER",
}

CTAP_ERROR_MESSAGES: dict[int, str] = {
    0x01: "The authenticator did not understand the command.",
    0x02: "The authenticator rejected a parameter.",
    0x03: "The request had an invalid length.",
    0x04: "Invalid CTAPHID sequence.",
    0x05: "The authenticator timed out.",
    0x06: "The channel is busy. Try again in a moment.",
    0x0B: "Invalid CTAPHID channel.",
    0x11: "The authenticator returned an unexpected CBOR type.",
    0x12: "The CBOR request was malformed.",
    0x14: "A required parameter is missing.",
    0x15: "The authenticator limit was exceeded.",
    0x19: "The credential is already excluded.",
    0x21: "The authenticator could not process the request.",
    0x25: "The authenticator has no pending operation.",
    0x26: "The requested algorithm is not supported.",
    0x27: "The operation was denied by the authenticator.",
    0x28: "The credential store is full.",
    0x2B: "This option is not supported by the authenticator.",
    0x2C: "This option is not valid for the authenticator.",
    0x2D: "The operation was cancelled.",
    0x2E: "No credentials were found.",
    0x2F: "The user action timed out. Touch the key and try again.",
    0x30: "The authenticator does not allow this operation.",
    0x31: "Incorrect PIN.",
    0x32: "The PIN is blocked. Reset the device to unlock it.",
    0x33: "PIN authentication failed.",
    0x34: "PIN authentication is blocked until the key is reconnected.",
    0x35: "No PIN is configured on this device.",
    0x36: "A PIN token with the required permission is needed.",
    0x37: "The PIN does not meet the device's policy.",
    0x39: "The request is too large for the authenticator.",
    0x3A: "The action timed out.",
    0x3B: "Touch the security key to continue.",
    0x3C: "User verification is blocked.",
    0x3D: "Integrity check failed.",
    0x3E: "The authenticator does not support this sub-command.",
    0x3F: "User verification failed.",
    0x40: "The PIN token lacks the required permission.",
    0x7F: "The authenticator reported an unspecified error.",
}


class CtapError(Exception):
    """A CTAP2 status code returned by the authenticator."""

    def __init__(self, code: int, detail: str | None = None) -> None:
        self.code = code & 0xFF
        self.name = CTAP_ERROR_NAMES.get(self.code, f"CTAP_ERROR_0x{self.code:02X}")
        self.detail = detail
        message = CTAP_ERROR_MESSAGES.get(self.code, self.name)
        if detail:
            message = f"{message} ({detail})"
        super().__init__(message)


class HidError(Exception):
    """A CTAPHID transport-level failure."""

    def __init__(self, code: int, detail: str | None = None) -> None:
        self.code = code & 0xFF
        names = {
            0x01: "invalid command",
            0x02: "invalid parameter",
            0x03: "invalid length",
            0x04: "invalid sequence",
            0x05: "message timeout",
            0x06: "channel busy",
            0x0A: "lock required",
            0x0B: "invalid channel",
            0x7F: "other error",
        }
        message = f"CTAPHID error: {names.get(self.code, f'0x{self.code:02X}')}"
        if detail:
            message = f"{message} ({detail})"
        super().__init__(message)


class DeviceNotFound(Exception):
    """No usable FIDO HID interface was found."""


class DevicePermissionError(DeviceNotFound):
    """The FIDO HID interface exists but cannot be opened (usually elevation)."""
