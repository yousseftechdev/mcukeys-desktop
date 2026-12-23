"""About page."""

from __future__ import annotations

import platform
import sys
import tkinter as tk

from ... import __app_name__, __version__
from ...core import firmware
from .. import theme, widgets
from .base import Page


class AboutPage(Page):
    name = "about"
    title = "About"
    subtitle = "Application information and protocol support"

    def build(self) -> None:
        pass

    def render(self) -> None:
        self.clear()
        hero = widgets.Card(self.container, padding=22)
        hero.pack(fill="x", pady=(0, 14))
        tk.Label(
            hero.body,
            text=__app_name__,
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_XL,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            hero.body,
            text=f"Version {__version__}",
            bg=theme.CARD,
            fg=theme.ACCENT,
            font=theme.FONT_SM_BOLD,
            anchor="w",
        ).pack(fill="x", pady=(2, 10))
        tk.Label(
            hero.body,
            text="A small, native-feeling desktop manager for pico-fido security keys. "
            "It talks CTAP2 over the native USB HID interface — no serial port, no "
            "browser, no extra services.",
            bg=theme.CARD,
            fg=theme.MUTED,
            font=theme.FONT,
            anchor="w",
            justify="left",
            wraplength=760,
        ).pack(fill="x")

        features = widgets.Card(
            self.container,
            title="What it can do",
            subtitle="Implemented against the pico-fido CTAP2 firmware.",
        )
        features.pack(fill="x", pady=(0, 14))
        for text in (
            "Inspect device identity, firmware version, AAGUID and authenticator options.",
            "Set and change the FIDO2 PIN, and monitor retry counters.",
            "Browse resident relying parties and credentials, then delete individual passkeys.",
            "Toggle always-UV, enterprise attestation and credential storage behaviour.",
            "Configure minimum PIN length and PIN complexity policy.",
            "Read the vendor management configuration, including USB capabilities and form factor.",
            "Update firmware from official pico-fido releases or a local file.",
            "Factory reset the authenticator when a PIN is lost or the key is being retired.",
        ):
            tk.Label(
                features.body,
                text="•  " + text,
                bg=theme.CARD,
                fg=theme.MUTED,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
                wraplength=760,
            ).pack(fill="x", pady=2)

        protocol = widgets.Card(
            self.container,
            title="Protocol & compatibility",
            subtitle="Targets pico-fido 8.x and other CTAP2.1 authenticators.",
        )
        protocol.pack(fill="x", pady=(0, 14))
        grid = widgets.KeyValueGrid(protocol.body)
        grid.pack(fill="x")
        grid.add("Transport", "CTAPHID over USB HID (usage page 0xF1D0)")
        grid.add("Commands", "GetInfo, clientPIN, credential management, authenticator config")
        grid.add("PIN protocol", "v1 (P-256 ECDH, AES-256-CBC, HMAC-SHA256)")
        grid.add("Vendor extensions", "pico-fido authenticatorConfig vendor commands")
        grid.add("Cryptography", "Pure-Python AES and P-256 — no OpenSSL dependency")
        grid.add("Runtime", f"Python {platform.python_version()} on {platform.system()}")

        environment = widgets.Card(
            self.container,
            title="Environment",
            subtitle="Useful when reporting a problem.",
        )
        environment.pack(fill="x", pady=(0, 14))
        env_grid = widgets.KeyValueGrid(environment.body)
        env_grid.pack(fill="x")
        env_grid.add("Executable", sys.executable, mono=True)
        env_grid.add("Platform", platform.platform(), mono=True)
        env_grid.add("Elevated", "Yes" if self.app.elevated else "No")
        esp_ok, _esp_hint = firmware.flash_dependency_status()
        env_grid.add(
            "ESP flashing",
            "Ready (esptool and pyserial installed)"
            if esp_ok
            else "Optional esptool/pyserial packages not installed",
            color=theme.SUCCESS if esp_ok else theme.MUTED,
        )

        footer = widgets.Card(self.container, padding=16)
        footer.pack(fill="x")
        tk.Label(
            footer.body,
            text="MIT licensed. Not affiliated with the pico-fido or PicoKeys projects. "
            "Always keep an independent backup of your accounts: a security key is a "
            "single point of failure.",
            bg=theme.CARD,
            fg=theme.SUBTLE,
            font=theme.FONT_XS,
            anchor="w",
            justify="left",
            wraplength=760,
        ).pack(fill="x")
