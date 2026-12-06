"""Token gate used before PIN-protected operations."""

from __future__ import annotations

from ..core.errors import CtapError
from . import dialogs


def ensure_token(app, permissions: int, parent, on_ready, *, reason: str) -> None:
    """Prompt for the PIN and obtain a token with *permissions*, then call on_ready."""
    session = app.session
    if session is None:
        return
    if session.token and (session.token_permissions & permissions) == permissions:
        on_ready()
        return
    if not session.pin_set:
        dialogs.alert(
            parent,
            "PIN required",
            "This security key does not have a PIN yet. Set a PIN first.",
            kind="warning",
        )
        return

    def prompt() -> None:
        pin = dialogs.ask_pin(
            parent,
            "Enter PIN",
            reason,
        )
        if pin is None:
            return

        def job() -> bytes:
            try:
                return session.ensure_token(permissions, pin)
            except CtapError as exc:
                if exc.code == 0x31:
                    try:
                        exc.retries = session.get_retries()[0]  # type: ignore[attr-defined]
                    except Exception:
                        pass
                raise

        app.run(
            job,
            on_done=lambda _token: on_ready(),
            on_error=handle_error,
            busy="Verifying PIN…",
        )

    def handle_error(exc: BaseException) -> None:
        if isinstance(exc, CtapError):
            if exc.code == 0x31:
                retries = getattr(exc, "retries", None)
                if retries == 0:
                    dialogs.alert(
                        parent,
                        "PIN blocked",
                        "The PIN is blocked. Reset the security key to remove it.",
                        kind="error",
                    )
                    return
                remaining = f" {retries} attempts remaining." if retries is not None else ""
                dialogs.alert(
                    parent,
                    "Incorrect PIN",
                    "The PIN you entered is not correct." + remaining,
                    kind="error",
                )
                prompt()
                return
            if exc.code == 0x32:
                dialogs.alert(
                    parent,
                    "PIN blocked",
                    "The PIN is blocked. Reset the security key to remove it.",
                    kind="error",
                )
                return
            if exc.code == 0x34:
                dialogs.alert(
                    parent,
                    "PIN authentication blocked",
                    "Reconnect the security key, then try again.",
                    kind="warning",
                )
                return
            if exc.code == 0x35:
                dialogs.alert(
                    parent,
                    "No PIN set",
                    "This security key does not have a PIN yet.",
                    kind="warning",
                )
                return
            if exc.code == 0x37:
                dialogs.alert(
                    parent,
                    "PIN change required",
                    "The device requires you to change the PIN before this setting can be changed.",
                    kind="warning",
                )
                return
            if exc.code == 0x40:
                dialogs.alert(
                    parent,
                    "Permission denied",
                    "The PIN token does not grant the permission required for this operation.",
                    kind="warning",
                )
                return
        dialogs.alert(parent, "Operation failed", str(exc), kind="error")

    prompt()
