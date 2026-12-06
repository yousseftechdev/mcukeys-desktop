"""End-to-end passkey test: create, enumerate, delete, reset.

    sudo python tools/passkey_smoke.py

This creates a resident credential on the key (touch it when it blinks), then
uses the credential-management commands to list relying parties and credentials,
deletes the credential, and finally factory-resets the key.
"""

from __future__ import annotations

import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mcukeys.core.crypto import hmac_sha256  # noqa: E402
from mcukeys.core.errors import CtapError  # noqa: E402
from mcukeys.core.pin import CTAP_PERMISSION_CM, CTAP_PERMISSION_MC  # noqa: E402
from mcukeys.core.session import Session  # noqa: E402
from mcukeys.core.transport import describe_device, enumerate_fido_devices  # noqa: E402

PIN = "246810"
RP_ID = "mcukeys.example"
USER_NAME = "mcukeys-test-user"


def log(message: str) -> None:
    print(message, flush=True)


def connect() -> Session:
    devices = enumerate_fido_devices()
    if not devices:
        raise RuntimeError("no FIDO HID interface; run as administrator")
    return Session().connect(describe_device(devices[0]), log=lambda level, msg: None)


def wait_for_device(timeout: float = 30.0) -> Session:
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            session = connect()
            session.refresh()
            return session
        except Exception as exc:  # noqa: BLE001 - retry while the key reboots
            last_error = exc
            time.sleep(1.0)
    raise RuntimeError(f"security key did not return: {last_error}")


def make_credential(session: Session, token: bytes) -> None:
    assert session.device
    client_data_hash = os.urandom(32)
    params = {
        1: client_data_hash,
        2: {"id": RP_ID, "name": "MCUKeys Test"},
        3: {
            "id": b"mcukeys-test-user-id",
            "name": USER_NAME,
            "displayName": "MCUKeys Test User",
        },
        4: [{"type": "public-key", "alg": -7}],
        7: {"rk": True},
        8: hmac_sha256(token, client_data_hash)[:16],
        9: 1,
    }
    log("   touch the key if it blinks…")
    response = session.device._cbor(0x01, params, timeout=60.0)
    if 1 not in response:
        raise RuntimeError("makeCredential returned no attestation format")


def main() -> int:
    session = connect()
    pin_set = False
    reset_done = False
    try:
        session.refresh()
        if session.pin_set:
            raise RuntimeError("the key already has a PIN; refusing to overwrite it")

        log("1. set PIN")
        session.set_pin(PIN)
        pin_set = True
        session.refresh()
        assert session.pin_set

        log("2. make a resident credential")
        token = session.ensure_token(CTAP_PERMISSION_MC, PIN)
        make_credential(session, token)
        session.refresh()

        log("3. enumerate relying parties")
        token = session.ensure_token(CTAP_PERMISSION_CM, PIN)
        rps = session.list_relying_parties(token)
        log(f"   {[(rp.rp_id, rp.rp_id_hash.hex()[:16]) for rp in rps]}")
        assert any(rp.rp_id == RP_ID for rp in rps), "new RP was not listed"

        rp = next(rp for rp in rps if rp.rp_id == RP_ID)
        log("4. enumerate credentials for the RP")
        credentials = session.list_credentials(token, rp.rp_id_hash)
        log(
            f"   {[(c.user_name, c.credential_id.hex()[:16], c.cred_protect) for c in credentials]}"
        )
        assert credentials, "credential enumeration returned nothing"
        assert any(c.user_name == USER_NAME for c in credentials), "user missing"

        log("5. delete the credential")
        for credential in credentials:
            session.delete_credential(token, credential.credential_id)

        log("6. verify the credential is gone")
        remaining = session.list_credentials(token, rp.rp_id_hash)
        log(f"   remaining: {[c.user_name for c in remaining]}")
        assert not remaining, "credential still present after deletion"
        assert not session.list_relying_parties(token), "RP still present after deletion"

        log("7. factory reset")
        session.reset()
        reset_done = True
        session.disconnect()
        time.sleep(3.0)
        session = wait_for_device()
        session.refresh()
        assert not session.pin_set, "PIN still present after reset"
        log("OK: credential create/enumerate/delete flows verified")
        return 0
    finally:
        if pin_set and not reset_done:
            log("cleanup: factory reset after a failure")
            try:
                session.reset()
                log("cleanup: reset complete")
            except Exception as exc:  # noqa: BLE001 - best effort
                log(f"cleanup: reset failed: {exc}")
        try:
            session.disconnect()
        except Exception:
            pass


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (CtapError, RuntimeError, AssertionError) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
