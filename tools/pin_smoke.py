"""Destructive PIN/config integration test.  Run only on a disposable key.

    sudo python tools/pin_smoke.py

The script sets a temporary PIN, exercises PIN tokens, credential-management
metadata, authenticator config, changes the PIN, and finally factory-resets the
key.  Everything on the key is erased by the reset.
"""

from __future__ import annotations

import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mcukeys.core.errors import CtapError  # noqa: E402
from mcukeys.core.pin import (  # noqa: E402
    CTAP_PERMISSION_ACFG,
    CTAP_PERMISSION_CM,
)
from mcukeys.core.session import Session  # noqa: E402
from mcukeys.core.transport import describe_device, enumerate_fido_devices  # noqa: E402

PIN = "246810"
NEW_PIN = "135791"


def log(message: str) -> None:
    print(message, flush=True)


def connect() -> Session:
    devices = enumerate_fido_devices()
    if not devices:
        raise RuntimeError("no FIDO HID interface; run as administrator")
    return Session().connect(
        describe_device(devices[0]), log=lambda level, message: None
    )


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


def main() -> int:
    session = connect()
    pin_set = False
    reset_done = False
    try:
        info = session.info
        log(f"connected: {session.product} firmware {session.firmware_text}")
        if info.get(4, {}).get("clientPin"):
            raise RuntimeError(
                "the key already has a PIN; this test refuses to overwrite it"
            )

        log("1. set PIN")
        session.set_pin(PIN)
        pin_set = True
        session.refresh()
        assert session.pin_set, "clientPin option did not become true"

        log(f"2. PIN retries: {session.get_retries()}")

        log("3. obtain credential-management PIN token")
        token = session.ensure_token(CTAP_PERMISSION_CM, PIN)
        assert len(token) == 32, "PIN token has the wrong length"

        log("4. read credential metadata")
        metadata = session.credentials_metadata(token)
        log(f"   metadata: {metadata}")

        log("5. enumerate relying parties")
        rps = session.list_relying_parties(token)
        log(f"   relying parties: {[rp.rp_id for rp in rps]}")

        log("6. change PIN")
        session.change_pin(PIN, NEW_PIN)
        session.refresh()
        assert session.pin_set, "clientPin option was lost after changing the PIN"

        log("7. obtain authenticator-config PIN token with the new PIN")
        config_token = session.ensure_token(CTAP_PERMISSION_ACFG, NEW_PIN)
        assert len(config_token) == 32

        log("8. set minimum PIN length to 5")
        session.set_min_pin_length(config_token, length=5)
        session.refresh()
        log(f"   reported minimum: {session.min_pin_length}")
        assert session.min_pin_length == 5

        log("9. factory reset (touch the key if it blinks)")
        session.reset()
        reset_done = True
        pin_set = False
        session.disconnect()

        log("10. wait for the key to come back")
        time.sleep(3.0)
        session = wait_for_device()
        session.refresh()
        log(f"   connected again: {session.product} firmware {session.firmware_text}")
        log(f"   PIN set: {session.pin_set}")
        assert not session.pin_set, "PIN still present after factory reset"
        log("OK: PIN, token, credential metadata and config flows verified")
        return 0
    finally:
        if pin_set and not reset_done:
            log("cleanup: attempting factory reset after a failure")
            try:
                session.reset()
                reset_done = True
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
