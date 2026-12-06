"""CTAP2 command encoding and credential-management parsing."""

from __future__ import annotations

import pytest

from mcukeys.core import cbor
from mcukeys.core.crypto import hmac_sha256
from mcukeys.core.device import (
    CRED_MGMT_DELETE_CREDENTIAL,
    FidoDevice,
)
from mcukeys.core.errors import CtapError
from mcukeys.core.transport import CTAPHID_CBOR


class FakeTransport:
    def __init__(self, responses: list[bytes]) -> None:
        self.responses = list(responses)
        self.sent: list[tuple[int, bytes]] = []

    def send(self, command: int, body: bytes, timeout: float = 20.0) -> bytes:
        self.sent.append((command, body))
        return self.responses.pop(0) if self.responses else b"\x00"


def _success(payload: dict | None = None) -> bytes:
    return b"\x00" + (cbor.encode(payload) if payload is not None else b"")


def test_delete_credential_uses_integer_keyed_params() -> None:
    token = bytes(range(32))
    credential_id = b"\xAB" * 32
    transport = FakeTransport([_success()])
    device = FidoDevice(transport)  # type: ignore[arg-type]

    device.delete_credential(token, credential_id)

    command, body = transport.sent[0]
    assert command == CTAPHID_CBOR
    assert body[0] == 0x0A
    request = cbor.decode(body[1:])
    assert request[1] == CRED_MGMT_DELETE_CREDENTIAL
    # The firmware expects subCommandParams = {2: credential descriptor}.
    assert request[2] == {2: {"id": credential_id, "type": "public-key"}}
    params = cbor.encode({2: {"id": credential_id, "type": "public-key"}})
    assert request[3] == 1
    assert request[4] == hmac_sha256(
        token, bytes((CRED_MGMT_DELETE_CREDENTIAL,)) + params
    )[:16]


def test_list_relying_parties_reads_total_and_next() -> None:
    token = b"\x01" * 32
    first = _success({3: {"id": "example.com"}, 4: b"\x11" * 32, 5: 2})
    second = _success({3: {"id": "example.org"}, 4: b"\x22" * 32, 5: 2})
    transport = FakeTransport([first, second])
    device = FidoDevice(transport)  # type: ignore[arg-type]

    rps = device.list_relying_parties(token)

    assert [rp.rp_id for rp in rps] == ["example.com", "example.org"]
    assert rps[0].rp_id_hash == b"\x11" * 32
    assert len(transport.sent) == 2


def test_list_relying_parties_handles_no_credentials() -> None:
    transport = FakeTransport([b"\x2E"])
    device = FidoDevice(transport)  # type: ignore[arg-type]

    assert device.list_relying_parties(b"\x00" * 32) == []


def test_list_credentials_parses_user_and_descriptor() -> None:
    token = b"\x02" * 32
    response = _success(
        {
            6: {
                "id": b"user-id",
                "name": "alice",
                "displayName": "Alice Example",
            },
            7: {"id": b"\xCC" * 16, "type": "public-key"},
            9: 1,
            10: 2,
            11: b"\xDD" * 32,
            12: True,
        }
    )
    transport = FakeTransport([response])
    device = FidoDevice(transport)  # type: ignore[arg-type]

    credentials = device.list_credentials(token, b"\x11" * 32)

    assert len(credentials) == 1
    credential = credentials[0]
    assert credential.user_name == "alice"
    assert credential.display_name == "Alice Example"
    assert credential.credential_id == b"\xCC" * 16
    assert credential.cred_protect == 2
    assert credential.large_blob_key == b"\xDD" * 32
    assert credential.third_party_payment is True


def test_ctap_error_status_is_raised() -> None:
    transport = FakeTransport([b"\x31"])
    device = FidoDevice(transport)  # type: ignore[arg-type]

    with pytest.raises(CtapError) as info:
        device.credentials_metadata(b"\x00" * 32)
    assert info.value.code == 0x31
