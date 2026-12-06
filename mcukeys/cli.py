"""Command-line companion for MCUKeys Desktop."""

from __future__ import annotations

import argparse
import getpass
import sys

from . import __app_name__, __version__
from .core.errors import CtapError, DeviceNotFound
from .core.models import algorithm_name, fmt_aaguid
from .core.pin import CTAP_PERMISSION_CM
from .core.session import Session
from .core.transport import describe_device, enumerate_fido_devices, is_elevated


def _open_session() -> Session:
    devices = enumerate_fido_devices()
    if not devices:
        raise DeviceNotFound(
            "No FIDO HID interface was found. Run this command as administrator."
        )
    descriptor = describe_device(devices[0])
    return Session().connect(descriptor, log=lambda level, message: None)


def _print_info(session: Session) -> None:
    print(f"{__app_name__} {__version__}")
    print(f"Product          {session.product}")
    print(f"Manufacturer     {session.manufacturer or 'Unknown'}")
    print(f"Serial           {session.serial or '-'}")
    print(f"VID:PID          {session.vendor_id:04X}:{session.product_id:04X}")
    print(f"Firmware         {session.firmware_text}")
    print(f"AAGUID           {fmt_aaguid(session.aaguid)}")
    print(f"Versions         {', '.join(session.versions) or '-'}")
    print(f"Extensions       {', '.join(session.extensions) or '-'}")
    print(f"Transports       {', '.join(session.transports) or '-'}")
    print(f"PIN set          {'yes' if session.pin_set else 'no'}")
    print(f"Min PIN length   {session.min_pin_length}")
    print(f"Max PIN length   {session.max_pin_length}")
    options = session.options
    if options:
        print("Options")
        for key in sorted(options, key=str):
            print(f"  {key:<20} {options[key]}")
    algorithms = [algorithm_name(item) for item in session.algorithms]
    if algorithms:
        print(f"Algorithms       {', '.join(algorithms)}")
    if session.mgmt is not None:
        mgmt = session.mgmt
        print(f"Config version   {mgmt.version_text}")
        print(f"USB capabilities {', '.join(mgmt.capabilities) or '-'}")


def _ask_pin(prompt: str = "PIN: ") -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    return getpass.getpass(prompt)


def _cmd_info(_args) -> int:
    session = _open_session()
    try:
        _print_info(session)
    finally:
        session.disconnect()
    return 0


def _cmd_passkeys(args) -> int:
    session = _open_session()
    try:
        if not session.pin_set:
            print("This security key has no PIN; no passkeys can be stored.", file=sys.stderr)
            return 2
        pin = args.pin or _ask_pin()
        token = session.ensure_token(CTAP_PERMISSION_CM, pin)
        meta = session.credentials_metadata(token)
        print(
            f"{meta.get('existing', 0)} credentials stored, "
            f"{meta.get('remaining', 0)} slots free"
        )
        rps = session.list_relying_parties(token)
        if not rps:
            print("No resident relying parties.")
            return 0
        for rp in rps:
            print(f"\n{rp.rp_id}")
            for credential in session.list_credentials(token, rp.rp_id_hash):
                print(
                    f"  - {credential.label}"
                    f"  [{credential.user_name or 'no username'}]"
                    f"  {credential.credential_id.hex()[:24]}…"
                    f"  ({credential.cred_protect_label})"
                )
    finally:
        session.disconnect()
    return 0


def _cmd_set_pin(_args) -> int:
    session = _open_session()
    try:
        if session.pin_set:
            print("A PIN is already set. Use change-pin instead.", file=sys.stderr)
            return 2
        pin = _ask_pin("New PIN: ")
        confirm = _ask_pin("Confirm PIN: ")
        if pin != confirm:
            print("The PINs do not match.", file=sys.stderr)
            return 2
        session.set_pin(pin)
        print("PIN set.")
    finally:
        session.disconnect()
    return 0


def _cmd_change_pin(_args) -> int:
    session = _open_session()
    try:
        current = _ask_pin("Current PIN: ")
        new = _ask_pin("New PIN: ")
        confirm = _ask_pin("Confirm new PIN: ")
        if new != confirm:
            print("The PINs do not match.", file=sys.stderr)
            return 2
        session.change_pin(current, new)
        print("PIN changed.")
    finally:
        session.disconnect()
    return 0


def _cmd_reset(args) -> int:
    if not args.yes:
        answer = input("This erases all credentials and the PIN. Type RESET to continue: ")
        if answer.strip() != "RESET":
            print("Aborted.", file=sys.stderr)
            return 2
    session = _open_session()
    try:
        print("Waiting for the security key. Touch it if it blinks…")
        session.reset()
        print("Factory reset complete.")
    finally:
        session.disconnect()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcukeys-cli",
        description="Command-line companion for MCUKeys Desktop.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    info = sub.add_parser("info", help="show device information")
    info.set_defaults(func=_cmd_info)

    passkeys = sub.add_parser("passkeys", help="list resident passkeys")
    passkeys.add_argument("--pin", help="FIDO2 PIN (prompted when omitted)")
    passkeys.set_defaults(func=_cmd_passkeys)

    set_pin = sub.add_parser("set-pin", help="set a PIN on a key that has none")
    set_pin.set_defaults(func=_cmd_set_pin)

    change_pin = sub.add_parser("change-pin", help="change the FIDO2 PIN")
    change_pin.set_defaults(func=_cmd_change_pin)

    reset = sub.add_parser("reset", help="factory reset the security key")
    reset.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    reset.set_defaults(func=_cmd_reset)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not is_elevated():
        print(
            "Warning: not running as administrator; the FIDO HID interface may be hidden.",
            file=sys.stderr,
        )
    try:
        return args.func(args)
    except CtapError as exc:
        print(f"CTAP error: {exc}", file=sys.stderr)
        return 1
    except DeviceNotFound as exc:
        print(f"Device error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
