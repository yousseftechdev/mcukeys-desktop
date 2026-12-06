"""Small hardware probe used during development.

Run it as administrator from the project root:

    sudo python tools/probe_device.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from mcukeys.core.errors import CtapError  # noqa: E402
from mcukeys.core.models import fmt_aaguid  # noqa: E402
from mcukeys.core.session import Session  # noqa: E402
from mcukeys.core.transport import describe_device, enumerate_fido_devices  # noqa: E402


def main() -> int:
    devices = enumerate_fido_devices()
    print(f"FIDO interfaces: {len(devices)}")
    for item in devices:
        print(f"  {describe_device(item)}")
    if not devices:
        return 1

    session = Session().connect(describe_device(devices[0]), log=print)
    try:
        print("\nGetInfo")
        for key in sorted(session.info, key=str):
            print(f"  {key!r}: {session.info[key]!r}")
        print(f"  AAGUID: {fmt_aaguid(session.aaguid)}")
        print(f"  Firmware: {session.firmware_text}")
        print(f"  Options: {session.options}")

        print("\nManagement configuration")
        if session.mgmt is None:
            print("  not available")
        else:
            print(f"  serial: {session.mgmt.serial_hex}")
            print(f"  version: {session.mgmt.version_text}")
            print(f"  capabilities: {session.mgmt.capabilities}")
            for tag, value in sorted(session.mgmt.raw.items()):
                print(f"  tag 0x{tag:02X}: {value.hex()}")

        print("\nPIN retries")
        try:
            print(f"  {session.get_retries()}")
        except CtapError as exc:
            print(f"  error: {exc}")

        print("\nPIN key agreement")
        try:
            from mcukeys.core.pin import PinProtocol

            protocol = PinProtocol(session.device).begin()
            print(f"  shared secret: {protocol.shared_secret.hex()}")
            print(f"  ephemeral public key: {protocol.public_key}")
        except CtapError as exc:
            print(f"  error: {exc}")
        return 0
    finally:
        session.disconnect()


if __name__ == "__main__":
    raise SystemExit(main())
