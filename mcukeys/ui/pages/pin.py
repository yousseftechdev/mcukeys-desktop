"""PIN management page."""

from __future__ import annotations

import tkinter as tk

from ...core.errors import CtapError
from .. import dialogs, theme, widgets
from .base import Page


class PinPage(Page):
    name = "pin"
    title = "PIN"
    subtitle = "Set, change and inspect the FIDO2 PIN"

    def build(self) -> None:
        self.retries: int | None = None
        self.power_cycle = False
        self._retries_fetched = False
        self._fetching_retries = False

    def on_show(self) -> None:
        super().on_show()
        self._maybe_fetch_retries()

    def render(self) -> None:
        self.clear()
        session = self.app.session
        if not session.connected:
            self.empty_state(
                "Not connected",
                "Connect a security key to manage its PIN.",
                action_text="Scan for devices",
                action=lambda: self.app.connect(),
            )
            return

        status = widgets.Card(
            self.container,
            title="PIN status",
            subtitle="Retry counters are reported by the authenticator and reset after a successful unlock.",
        )
        status.pack(fill="x", pady=(0, 14))
        grid = widgets.KeyValueGrid(status.body)
        grid.pack(fill="x")
        grid.add(
            "PIN",
            "Set" if session.pin_set else "Not set",
            color=theme.SUCCESS if session.pin_set else theme.WARNING,
        )
        if self.retries is None:
            retries_text = "Checking…" if not self._retries_fetched else "Unavailable"
            retries_color = theme.MUTED
        else:
            retries_text = str(self.retries)
            retries_color = theme.SUCCESS if self.retries > 3 else theme.WARNING
            if self.retries <= 1:
                retries_color = theme.DANGER
        grid.add("PIN retries remaining", retries_text, color=retries_color)
        if self.power_cycle:
            grid.add(
                "Power cycle required",
                "Yes — reconnect the key before the next attempt",
                color=theme.WARNING,
            )
        grid.add("Minimum length", str(session.min_pin_length))
        grid.add("Maximum length", str(session.max_pin_length))
        if session.force_pin_change:
            grid.add(
                "PIN change pending",
                "The device requires a PIN change",
                color=theme.WARNING,
            )
        if session.pin_policy_present:
            grid.add("Complexity policy", "Custom policy configured")
            if session.pin_policy_url:
                grid.add("Policy URL", session.pin_policy_url)

        row = tk.Frame(status.body, bg=theme.CARD)
        row.pack(fill="x", pady=(14, 0))
        if session.pin_set:
            widgets.button(row, "Change PIN", self._change_pin, kind="primary").pack(
                side="left"
            )
        else:
            widgets.button(row, "Set PIN", self._set_pin, kind="primary").pack(side="left")
        widgets.button(
            row, "Refresh retries", self._refresh_retries, kind="secondary"
        ).pack(side="left", padx=(8, 0))
        if session.pin_policy_present:
            widgets.button(
                row,
                "Edit complexity policy",
                lambda: self.app.show_page("configuration"),
                kind="ghost",
            ).pack(side="left", padx=(8, 0))

        notes = widgets.Card(
            self.container,
            title="How the PIN protects the key",
            subtitle="The PIN is used to derive a PIN token that authorises passkey management "
            "and authenticator configuration. It never leaves the device in clear text.",
        )
        notes.pack(fill="x")
        for text in (
            "pico-fido locks the key for a short time after repeated incorrect attempts.",
            "Removing the PIN is not supported; a factory reset erases the PIN together with "
            "every stored passkey.",
            "If a PIN change is pending, the device refuses configuration changes until the "
            "PIN has been changed.",
        ):
            tk.Label(
                notes.body,
                text="•  " + text,
                bg=theme.CARD,
                fg=theme.MUTED,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
                wraplength=760,
            ).pack(fill="x", pady=2)

    # -- retries -----------------------------------------------------------
    def _maybe_fetch_retries(self) -> None:
        session = self.app.session
        if (
            not session.connected
            or self._fetching_retries
            or self._retries_fetched
            or self.retries is not None
        ):
            return
        self._fetch_retries()

    def _refresh_retries(self) -> None:
        self._retries_fetched = False
        self.retries = None
        self.power_cycle = False
        self._fetch_retries()

    def _fetch_retries(self) -> None:
        if self._fetching_retries or not self.app.session.connected:
            return
        self._fetching_retries = True
        self._retries_fetched = True

        def job():
            return self.app.session.get_retries()

        def done(result) -> None:
            self._fetching_retries = False
            self.retries, self.power_cycle = result
            self.render()

        def failed(exc: BaseException) -> None:
            self._fetching_retries = False
            self._retries_fetched = True
            self.app.log.add("debug", f"Could not read PIN retries: {exc}")
            self.render()

        self.app.run(job, done, on_error=failed)

    # -- PIN changes -------------------------------------------------------
    def _set_pin(self) -> None:
        session = self.app.session
        pin = dialogs.ask_new_pin(
            self.frame,
            "Set a PIN",
            "Choose a PIN for this security key. It protects passkeys and device settings.",
            min_len=session.min_pin_length,
            max_len=session.max_pin_length,
        )
        if pin is None:
            return

        def job():
            current = self.app.session
            current.set_pin(pin)
            current.refresh()
            return current.get_retries()

        def done(result) -> None:
            self.retries, self.power_cycle = result
            self._retries_fetched = True
            self.app.log.add("info", "PIN was set.")
            self.app.set_status("PIN set successfully.")
            self.app.invalidate_all()
            dialogs.alert(
                self.frame,
                "PIN set",
                "The PIN was set successfully. Remember it: the PIN cannot be recovered, "
                "and a factory reset is required if it is lost.",
                kind="success",
            )

        self.app.run(
            job,
            done,
            on_error=self._pin_error,
            busy="Setting PIN…",
        )

    def _change_pin(self) -> None:
        session = self.app.session
        result = dialogs.ask_change_pin(
            self.frame,
            "Change PIN",
            min_len=session.min_pin_length,
            max_len=session.max_pin_length,
        )
        if result is None:
            return
        current_pin, new_pin = result

        def job():
            current = self.app.session
            current.change_pin(current_pin, new_pin)
            current.refresh()
            return current.get_retries()

        def done(retries) -> None:
            self.retries, self.power_cycle = retries
            self._retries_fetched = True
            self.app.log.add("info", "PIN was changed.")
            self.app.set_status("PIN changed successfully.")
            self.app.invalidate_all()
            dialogs.alert(
                self.frame,
                "PIN changed",
                "The PIN was changed successfully.",
                kind="success",
            )

        self.app.run(
            job,
            done,
            on_error=self._pin_error,
            busy="Changing PIN…",
        )

    def _pin_error(self, exc: BaseException) -> None:
        session = self.app.session
        if isinstance(exc, CtapError):
            if exc.code == 0x31:
                session.clear_token()
                self._refresh_retries()
                dialogs.alert(
                    self.frame,
                    "Incorrect PIN",
                    "The current PIN is not correct. Check the remaining attempts before "
                    "trying again.",
                    kind="error",
                )
                return
            if exc.code == 0x32:
                dialogs.alert(
                    self.frame,
                    "PIN blocked",
                    "The PIN is blocked. A factory reset is required to use the key again.",
                    kind="error",
                )
                return
            if exc.code == 0x37:
                dialogs.alert(
                    self.frame,
                    "PIN rejected",
                    "The new PIN does not satisfy the authenticator's PIN policy.",
                    kind="warning",
                )
                return
        self.app.report_error(exc)
