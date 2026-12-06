"""Security and factory reset page."""

from __future__ import annotations

import tkinter as tk

from .. import dialogs, theme, widgets
from .base import Page


class SecurityPage(Page):
    name = "security"
    title = "Security"
    subtitle = "Device state and destructive operations"

    def build(self) -> None:
        self.retries: int | None = None
        self.power_cycle = False
        self._fetched = False
        self._fetching = False

    def on_show(self) -> None:
        super().on_show()
        self._maybe_fetch_retries()

    def render(self) -> None:
        self.clear()
        session = self.app.session
        if not session.connected:
            self.empty_state(
                "Not connected",
                "Connect a security key to inspect its security state.",
                action_text="Scan for devices",
                action=lambda: self.app.connect(),
            )
            return

        status = widgets.Card(
            self.container,
            title="Protection status",
            subtitle="A quick summary of the key's PIN protection.",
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
            retries_text = "Checking…" if not self._fetched else "Unavailable"
            color = theme.MUTED
        else:
            retries_text = str(self.retries)
            color = theme.SUCCESS if self.retries > 3 else theme.WARNING
            if self.retries <= 1:
                color = theme.DANGER
        grid.add("PIN retries remaining", retries_text, color=color)
        if self.power_cycle:
            grid.add(
                "Power cycle required",
                "Reconnect the security key before the next PIN attempt",
                color=theme.WARNING,
            )
        grid.add(
            "PIN change pending",
            "Yes" if session.force_pin_change else "No",
            color=theme.WARNING if session.force_pin_change else theme.TEXT,
        )
        grid.add(
            "Resident credentials",
            "Enabled" if session.options.get("rk") else "Disabled",
        )
        row = tk.Frame(status.body, bg=theme.CARD)
        row.pack(fill="x", pady=(12, 0))
        widgets.button(
            row, "Refresh status", self._refresh, kind="secondary"
        ).pack(side="left")
        if session.token:
            widgets.button(
                row, "Forget PIN token", self._forget_token, kind="ghost"
            ).pack(side="left", padx=(8, 0))

        warning = widgets.Card(
            self.container,
            title="Factory reset",
            subtitle="Erases every credential, the PIN and all configuration from the "
            "authenticator. This cannot be undone.",
            bg=theme.DANGER_DIM,
        )
        warning.pack(fill="x")
        tk.Label(
            warning.body,
            text="After a reset the key returns to factory defaults and can be set up "
            "again. The device may ask you to touch it to confirm. If the PIN is "
            "blocked, this is the only way to use the key again.",
            bg=theme.DANGER_DIM,
            fg=theme.TEXT,
            font=theme.FONT_SM,
            anchor="w",
            justify="left",
            wraplength=760,
        ).pack(fill="x")
        widgets.button(
            warning.body,
            "Factory reset…",
            self._reset,
            kind="danger",
        ).pack(anchor="w", pady=(14, 0))

    # -- status ------------------------------------------------------------
    def _maybe_fetch_retries(self) -> None:
        if (
            not self.app.session.connected
            or self._fetching
            or self._fetched
            or self.retries is not None
        ):
            return
        self._fetch()

    def _refresh(self) -> None:
        self._fetched = False
        self.retries = None
        self.power_cycle = False
        self._fetch()

    def _fetch(self) -> None:
        if self._fetching or not self.app.session.connected:
            return
        self._fetching = True
        self._fetched = True

        def job():
            return self.app.session.get_retries()

        def done(result) -> None:
            self._fetching = False
            self.retries, self.power_cycle = result
            self.render()

        def failed(exc: BaseException) -> None:
            self._fetching = False
            self.app.log.add("debug", f"Could not read PIN retries: {exc}")
            self.render()

        self.app.run(job, done, on_error=failed)

    def _forget_token(self) -> None:
        self.app.session.clear_token()
        self.app.set_status("PIN token cleared.")
        self.render()

    # -- reset -------------------------------------------------------------
    def _reset(self) -> None:
        if not dialogs.confirm(
            self.frame,
            "Factory reset",
            "This permanently erases all passkeys, the PIN and every configuration "
            "setting on the security key. Type RESET to confirm.",
            confirm_label="Erase everything",
            require_text="RESET",
        ):
            return

        def job():
            self.app.session.reset()

        def done(_result) -> None:
            session = self.app.session
            session.disconnect()
            self.app.log.add("warning", "Factory reset completed.")
            self.app.set_status("Factory reset complete. Waiting for the key to return…")
            self.app.invalidate_all()
            self.app.after_reset()

        self.app.run(
            job,
            done,
            on_error=self.app.report_error,
            busy="Resetting security key — touch the key if it blinks…",
        )
