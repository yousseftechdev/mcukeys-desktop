"""Device overview page."""

from __future__ import annotations

import tkinter as tk

from ...core.models import algorithm_name, fmt_aaguid, form_factor_name
from .. import theme, widgets
from .base import Page


def _onoff(value: bool) -> str:
    return "Enabled" if value else "Disabled"


class DevicePage(Page):
    name = "device"
    title = "Device"
    subtitle = "Connection, firmware and authenticator capabilities"

    def build(self) -> None:
        pass

    def render(self) -> None:
        self.clear()
        session = self.app.session
        if not session.connected:
            self._render_disconnected()
            return

        hero = widgets.Card(self.container, bg=theme.CARD, padding=20)
        hero.pack(fill="x", pady=(0, 14))
        top = tk.Frame(hero.body, bg=theme.CARD)
        top.pack(fill="x")
        left = tk.Frame(top, bg=theme.CARD)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(
            left,
            text=session.product,
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_XL,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            left,
            text=f"{session.manufacturer or 'Unknown vendor'}  ·  "
            f"VID {session.vendor_id:04X}  PID {session.product_id:04X}",
            bg=theme.CARD,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
        ).pack(fill="x", pady=(4, 0))
        status = tk.Frame(top, bg=theme.CARD)
        status.pack(side="right", anchor="ne")
        widgets.Pill(
            status, "● Connected", fg=theme.SUCCESS, bg=theme.SUCCESS_DIM
        ).pack(anchor="e")
        tk.Label(
            status,
            text=session.serial or "no serial",
            bg=theme.CARD,
            fg=theme.SUBTLE,
            font=theme.FONT_XS,
            anchor="e",
        ).pack(anchor="e", pady=(6, 0))

        self._identity_card(session)
        self._firmware_card(session)
        self._options_card(session)
        self._management_card(session)
        self._algorithms_card(session)

    def _render_disconnected(self) -> None:
        frame = self.empty_state(
            "No security key detected",
            "Plug in a pico-fido compatible security key over USB. "
            "The FIDO HID interface is only visible to elevated processes on Windows, "
            "so MCUKeys Desktop must run as administrator.",
            action_text="Scan for devices",
            action=lambda: self.app.connect(),
        )
        if not self.app.elevated:
            tk.Label(
                frame,
                text="This window is not elevated. Restart as administrator to see the key.",
                bg=theme.BG,
                fg=theme.WARNING,
                font=theme.FONT_SM,
                wraplength=460,
                justify="center",
            ).pack(pady=(14, 0))

    def _identity_card(self, session) -> None:
        card = widgets.Card(
            self.container,
            title="Identity",
            subtitle="USB descriptor reported by the operating system.",
        )
        card.pack(fill="x", pady=(0, 14))
        grid = widgets.KeyValueGrid(card.body)
        grid.pack(fill="x")
        grid.add("Product", session.product)
        grid.add("Manufacturer", session.manufacturer or "Unknown")
        grid.add("Serial number", session.serial or "-", mono=True)
        grid.add(
            "Vendor / product",
            f"{session.vendor_id:04X}:{session.product_id:04X}",
            mono=True,
        )
        path = session.path
        if isinstance(path, bytes):
            path = path.decode("utf-8", "replace")
        grid.add("HID path", str(path or "-"), mono=True)

    def _firmware_card(self, session) -> None:
        card = widgets.Card(
            self.container,
            title="Firmware & protocol",
            subtitle="CTAP2 GetInfo response.",
        )
        card.pack(fill="x", pady=(0, 14))
        grid = widgets.KeyValueGrid(card.body)
        grid.pack(fill="x")
        grid.add("Firmware version", session.firmware_text)
        grid.add("Versions", ", ".join(session.versions) or "-", mono=True)
        grid.add("AAGUID", fmt_aaguid(session.aaguid), mono=True)
        grid.add("Transports", ", ".join(session.transports) or "-")
        grid.add("Extensions", ", ".join(session.extensions) or "-")
        grid.add("CTAP HID channel", f"0x{session.transport.cid:08X}" if session.transport else "-", mono=True)

    def _options_card(self, session) -> None:
        card = widgets.Card(
            self.container,
            title="Authenticator options",
            subtitle="Feature switches reported in GetInfo.",
        )
        card.pack(fill="x", pady=(0, 14))
        options = session.options
        if not options:
            tk.Label(
                card.body,
                text="The authenticator did not report any options.",
                bg=theme.CARD,
                fg=theme.MUTED,
                font=theme.FONT_SM,
                anchor="w",
            ).pack(fill="x")
            return
        grid = widgets.KeyValueGrid(card.body)
        grid.pack(fill="x")
        for key in sorted(options, key=lambda item: str(item)):
            value = options[key]
            if isinstance(value, bool):
                grid.add(str(key), _onoff(value), color=theme.SUCCESS if value else theme.MUTED)
            else:
                grid.add(str(key), str(value), mono=True)

    def _management_card(self, session) -> None:
        mgmt = session.mgmt
        card = widgets.Card(
            self.container,
            title="Hardware configuration",
            subtitle="Vendor management configuration (CTAPHID 0xC2).",
        )
        card.pack(fill="x", pady=(0, 14))
        if mgmt is None:
            tk.Label(
                card.body,
                text="This authenticator does not expose the management configuration command.",
                bg=theme.CARD,
                fg=theme.MUTED,
                font=theme.FONT_SM,
                anchor="w",
            ).pack(fill="x")
            return
        grid = widgets.KeyValueGrid(card.body)
        grid.pack(fill="x")
        grid.add("Serial", mgmt.serial_hex, mono=True)
        grid.add("Config version", mgmt.version_text)
        grid.add("Form factor", form_factor_name(mgmt.form_factor))
        grid.add(
            "USB capabilities",
            ", ".join(mgmt.capabilities) or f"0x{mgmt.usb_supported:04X}",
        )
        if mgmt.usb_enabled is not None:
            grid.add(
                "USB enabled",
                ", ".join(mgmt.enabled_capabilities) or "None",
            )
        if mgmt.flags is not None:
            grid.add(
                "Flags",
                f"0x{mgmt.flags:02X}" + ("  (eject supported)" if mgmt.eject_supported else ""),
                mono=True,
            )
        if mgmt.config_lock is not None:
            grid.add("Config lock", f"0x{mgmt.config_lock:02X}", mono=True)

    def _algorithms_card(self, session) -> None:
        card = widgets.Card(
            self.container,
            title="Algorithms",
            subtitle="COSE algorithms accepted for credential creation.",
        )
        card.pack(fill="x", pady=(0, 4))
        algorithms = session.algorithms
        if not algorithms:
            tk.Label(
                card.body,
                text="No algorithm list was reported.",
                bg=theme.CARD,
                fg=theme.MUTED,
                font=theme.FONT_SM,
                anchor="w",
            ).pack(fill="x")
            return
        names = [algorithm_name(item) for item in algorithms]
        widgets.chip_row(card.body, names).pack(fill="x")
