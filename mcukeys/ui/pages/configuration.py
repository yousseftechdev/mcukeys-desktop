"""Authenticator configuration page."""

from __future__ import annotations

import tkinter as tk

from ...core.device import (
    CONFIG_MCUV_NOTRQD,
    CONFIG_NORK,
    CONFIG_PIN_POLICY,
)
from ...core.pin import CTAP_PERMISSION_ACFG
from .. import dialogs, gate, theme, widgets
from .base import Page


class ConfigurationPage(Page):
    name = "configuration"
    title = "Configuration"
    subtitle = "Authenticator behaviour and policy"

    def build(self) -> None:
        pass

    def render(self) -> None:
        self.clear()
        session = self.app.session
        if not session.connected:
            self.empty_state(
                "Not connected",
                "Connect a security key to change its configuration.",
                action_text="Scan for devices",
                action=lambda: self.app.connect(),
            )
            return
        if not session.pin_set:
            self.empty_state(
                "A PIN is required",
                "Authenticator configuration is protected by the FIDO2 PIN. Set a PIN first.",
                action_text="Go to PIN settings",
                action=lambda: self.app.show_page("pin"),
            )
            return

        banner = widgets.Card(self.container, padding=14)
        banner.pack(fill="x", pady=(0, 14))
        tk.Label(
            banner.body,
            text="Changes on this page require a PIN token with the "
            "authenticatorConfiguration permission. The key may ask you to touch it.",
            bg=theme.CARD,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
            justify="left",
            wraplength=780,
        ).pack(fill="x")

        self._user_verification_card(session)
        self._enterprise_attestation_card(session)
        self._credential_card(session)
        self._pin_policy_card(session)

    # -- cards -------------------------------------------------------------
    def _user_verification_card(self, session) -> None:
        always_uv = bool(session.options.get("alwaysUv", False))
        card = widgets.Card(
            self.container,
            title="User verification",
            subtitle="Always UV requires a PIN for every credential creation and assertion.",
        )
        card.pack(fill="x", pady=(0, 14))
        self._row(
            card.body,
            "Always require user verification",
            "Enabled" if always_uv else "Disabled",
            "Toggle always UV",
            self._toggle_always_uv,
            value_color=theme.SUCCESS if always_uv else theme.MUTED,
        )

    def _enterprise_attestation_card(self, session) -> None:
        card = widgets.Card(
            self.container,
            title="Enterprise attestation",
            subtitle="Enables the enterpriseAttestation option for managed deployments.",
        )
        card.pack(fill="x", pady=(0, 14))
        self._row(
            card.body,
            "Enterprise attestation support",
            "Available" if session.options.get("ep") else "Not reported",
            "Enable enterprise attestation",
            self._enable_enterprise_attestation,
        )

    def _credential_card(self, session) -> None:
        card = widgets.Card(
            self.container,
            title="Credential storage",
            subtitle="Controls how credentials are created on this key.",
        )
        card.pack(fill="x", pady=(0, 14))
        resident = bool(session.options.get("rk", False))
        uv_not_required = bool(session.options.get("makeCredUvNotRqd", False))
        self._row(
            card.body,
            "Resident (discoverable) credentials",
            "Enabled" if resident else "Disabled",
            "Disable resident keys" if resident else "Enable resident keys",
            self._toggle_resident_keys,
            enabled=session.supports_config(CONFIG_NORK),
            note="When disabled, new credentials are non-discoverable. Existing passkeys are kept.",
            value_color=theme.SUCCESS if resident else theme.MUTED,
        )
        widgets.divider(card.body, pady=12)
        self._row(
            card.body,
            "makeCredential without user verification",
            "Allowed" if uv_not_required else "Not allowed",
            "Require UV again" if uv_not_required else "Allow without UV",
            self._toggle_make_cred_uv,
            enabled=session.supports_config(CONFIG_MCUV_NOTRQD),
            note="Controls whether sites may create credentials without a UV step.",
            value_color=theme.WARNING if uv_not_required else theme.MUTED,
        )

    def _pin_policy_card(self, session) -> None:
        card = widgets.Card(
            self.container,
            title="PIN policy",
            subtitle="Minimum length and character-class requirements enforced by the key.",
        )
        card.pack(fill="x", pady=(0, 4))
        grid = widgets.KeyValueGrid(card.body)
        grid.pack(fill="x")
        grid.add("Minimum PIN length", str(session.min_pin_length))
        grid.add("Maximum PIN length", str(session.max_pin_length))
        grid.add(
            "PIN change pending",
            "Yes" if session.force_pin_change else "No",
            color=theme.WARNING if session.force_pin_change else theme.TEXT,
        )
        grid.add(
            "Complexity policy",
            "Configured" if session.pin_policy_present else "Default",
        )
        if session.pin_policy_url:
            grid.add("Policy URL", session.pin_policy_url)

        row = tk.Frame(card.body, bg=theme.CARD)
        row.pack(fill="x", pady=(12, 0))
        widgets.button(
            row, "Change minimum length", self._change_min_length, kind="secondary"
        ).pack(side="left")
        policy_button = widgets.button(
            row,
            "Edit complexity policy",
            self._change_policy,
            kind="secondary",
        )
        policy_button.pack(side="left", padx=(8, 0))
        if not session.supports_config(CONFIG_PIN_POLICY):
            policy_button.configure(state=tk.DISABLED)

    # -- widgets -----------------------------------------------------------
    def _row(
        self,
        parent: tk.Misc,
        title: str,
        value: str,
        button_text: str,
        command,
        *,
        enabled: bool = True,
        note: str | None = None,
        value_color: str = theme.TEXT,
    ) -> None:
        row = tk.Frame(parent, bg=theme.CARD)
        row.pack(fill="x")
        text = tk.Frame(row, bg=theme.CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(
            text,
            text=title,
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_BOLD,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            text,
            text=value,
            bg=theme.CARD,
            fg=value_color,
            font=theme.FONT_SM,
            anchor="w",
        ).pack(fill="x", pady=(2, 0))
        if note:
            tk.Label(
                text,
                text=note,
                bg=theme.CARD,
                fg=theme.SUBTLE,
                font=theme.FONT_XS,
                anchor="w",
                justify="left",
                wraplength=520,
            ).pack(fill="x", pady=(3, 0))
        button = widgets.button(row, button_text, command, kind="secondary")
        button.pack(side="right", padx=(12, 0))
        if not enabled:
            button.configure(state=tk.DISABLED)

    # -- actions -----------------------------------------------------------
    def _with_token(self, action, busy: str, success: str, reason: str) -> None:
        def after_token() -> None:
            def job():
                current = self.app.session
                action(current, current.token)
                current.refresh()

            def done(_result) -> None:
                self.app.log.add("info", success)
                self.app.set_status(success)
                self.app.invalidate_all()

            self.app.run(job, done, on_error=self.app.report_error, busy=busy)

        gate.ensure_token(
            self.app,
            CTAP_PERMISSION_ACFG,
            self.frame,
            after_token,
            reason=reason,
        )

    def _toggle_always_uv(self) -> None:
        session = self.app.session
        currently = bool(session.options.get("alwaysUv", False))
        target = "disable" if currently else "enable"
        if not dialogs.confirm(
            self.frame,
            "Always require UV",
            f"{target.capitalize()} always-UV mode? The authenticator will "
            f"{'stop' if currently else 'start'} requiring a PIN for every operation.",
            confirm_label=f"{target.capitalize()} always UV",
            danger=False,
        ):
            return
        self._with_token(
            lambda current, token: current.toggle_always_uv(token),
            "Updating user verification…",
            f"Always UV {target}d.",
            "Change the always-UV setting.",
        )

    def _enable_enterprise_attestation(self) -> None:
        if not dialogs.confirm(
            self.frame,
            "Enterprise attestation",
            "Enable the enterpriseAttestation option? This is intended for managed "
            "deployments and cannot always be undone without a reset.",
            confirm_label="Enable",
            danger=False,
        ):
            return
        self._with_token(
            lambda current, token: current.enable_enterprise_attestation(token),
            "Enabling enterprise attestation…",
            "Enterprise attestation enabled.",
            "Enable enterprise attestation.",
        )

    def _toggle_resident_keys(self) -> None:
        session = self.app.session
        enabled = bool(session.options.get("rk", False))
        if enabled:
            title = "Disable resident keys"
            message = (
                "New credentials will be created as non-discoverable. Existing "
                "passkeys remain on the key but no new passkeys will be stored."
            )
            label = "Disable resident keys"
        else:
            title = "Enable resident keys"
            message = (
                "The key will start storing discoverable passkeys again. Existing "
                "non-discoverable credentials are not affected."
            )
            label = "Enable resident keys"
        if not dialogs.confirm(
            self.frame, title, message, confirm_label=label, danger=enabled
        ):
            return
        self._with_token(
            lambda current, token: current.set_no_resident_keys(token),
            "Updating credential storage…",
            "Resident keys disabled." if enabled else "Resident keys enabled.",
            "Toggle resident credential storage.",
        )

    def _toggle_make_cred_uv(self) -> None:
        session = self.app.session
        allowed = bool(session.options.get("makeCredUvNotRqd", False))
        if allowed:
            title = "Require user verification"
            message = (
                "Credential creation will require a user-verification step again. "
                "This restores the stricter default behaviour."
            )
            label = "Require UV"
        else:
            title = "Allow makeCredential without UV"
            message = (
                "This lets sites create credentials without a user-verification "
                "step. Only do this if you understand the security trade-off."
            )
            label = "Allow"
        if not dialogs.confirm(
            self.frame, title, message, confirm_label=label, danger=not allowed
        ):
            return
        self._with_token(
            lambda current, token: current.set_make_cred_uv_not_required(token),
            "Updating user verification policy…",
            "User verification requirement updated.",
            "Toggle the UV requirement for credential creation.",
        )

    def _change_min_length(self) -> None:
        session = self.app.session
        result = dialogs.ask_min_length(
            self.frame, session.min_pin_length, session.max_pin_length
        )
        if result is None:
            return
        length, force_change = result
        self._with_token(
            lambda current, token: current.set_min_pin_length(
                token, length=length, force_change=force_change
            ),
            "Updating PIN policy…",
            f"Minimum PIN length set to {length}.",
            "Change the minimum PIN length.",
        )

    def _change_policy(self) -> None:
        session = self.app.session
        result = dialogs.ask_policy(
            self.frame, session.pin_policy_url, session.pin_policy_present
        )
        if result is None:
            return
        policy, url = result
        self._with_token(
            lambda current, token: current.set_pin_policy(token, policy, url),
            "Updating PIN complexity…",
            "PIN complexity policy updated.",
            "Change the PIN complexity policy.",
        )
