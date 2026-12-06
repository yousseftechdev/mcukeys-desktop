"""Appearance page: Material You theme, colour and contrast settings."""

from __future__ import annotations

import tkinter as tk

from ...settings import (
    CONTRASTS,
    DEFAULT_CONTRAST,
    DEFAULT_MODE,
    DEFAULT_SEED,
    MODES,
    Settings,
    normalize_hex,
)
from .. import theme, widgets
from .base import Page

PRESETS = [
    "#6750A4",  # Material purple
    "#0061A4",  # Ocean blue
    "#006A6A",  # Teal
    "#2E6B30",  # Forest green
    "#7D5260",  # Mauve
    "#8B5000",  # Brown
    "#8E4585",  # Rose
    "#B3261E",  # Crimson
]

MODE_LABELS = [("Light", "light"), ("Dark", "dark"), ("System", "system")]
CONTRAST_LABELS = [
    ("Standard", "standard"),
    ("Medium", "medium"),
    ("High", "high"),
]


class AppearancePage(Page):
    name = "appearance"
    title = "Appearance"
    subtitle = "Material You colour, contrast and theme mode"

    def render(self) -> None:
        self.clear()
        current = theme.CURRENT
        settings = self.app.settings

        hero = widgets.Card(self.container, padding=22)
        hero.pack(fill="x", pady=(0, 14))
        top = tk.Frame(hero.body, bg=theme.CARD)
        top.pack(fill="x")
        text = tk.Frame(top, bg=theme.CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(
            text,
            text="Material You",
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_HEADLINE,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            text,
            text=(
                "The interface is generated from a single seed colour. "
                "Roles, tonal surfaces and contrast adapt together."
            ),
            bg=theme.CARD,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
            justify="left",
            wraplength=620,
        ).pack(fill="x", pady=(4, 0))
        current_pill = widgets.Pill(
            top,
            f"{current.mode.title()} · {current.contrast.title()}",
            bg=theme.ACCENT_DIM,
            fg=theme.ON_ACCENT_DIM,
        )
        current_pill.pack(side="right", anchor="n", padx=(16, 0))

        self._swatch_strip(hero.body)

        # -- mode and contrast ---------------------------------------------
        behaviour = widgets.Card(
            self.container,
            title="Theme",
            subtitle="Choose how MCUKeys Desktop follows your desktop appearance.",
            padding=20,
        )
        behaviour.pack(fill="x", pady=(0, 14))

        self._row_label(behaviour.body, "Colour mode", "Light, dark or follow Windows.")
        widgets.Segmented(
            behaviour.body,
            MODE_LABELS,
            settings.mode,
            self._set_mode,
            bg=theme.CARD,
        ).pack(anchor="w", pady=(6, 14))

        self._row_label(
            behaviour.body,
            "Contrast",
            "Standard, medium or high emphasis for text and surfaces.",
        )
        widgets.Segmented(
            behaviour.body,
            CONTRAST_LABELS,
            settings.contrast,
            self._set_contrast,
            bg=theme.CARD,
        ).pack(anchor="w", pady=(6, 4))

        # -- seed colour ----------------------------------------------------
        colours = widgets.Card(
            self.container,
            title="Seed colour",
            subtitle=(
                "Material You derives every role from this colour. "
                "Pick a preset or enter a custom hex value."
            ),
            padding=20,
        )
        colours.pack(fill="x", pady=(0, 14))

        grid = tk.Frame(colours.body, bg=theme.CARD)
        grid.pack(fill="x", pady=(2, 12))
        selected = normalize_hex(settings.seed)
        for index, color in enumerate(PRESETS):
            swatch = widgets.Swatch(
                grid,
                color,
                selected=normalize_hex(color) == selected,
                command=lambda value=color: self._set_seed(value),
                bg=theme.CARD,
                size=36,
            )
            swatch.grid(row=index // 4, column=index % 4, padx=(0, 22), pady=(0, 4), sticky="w")

        custom = tk.Frame(colours.body, bg=theme.CARD)
        custom.pack(fill="x", pady=(2, 0))
        entry = tk.Entry(
            custom,
            bg=theme.FIELD,
            fg=theme.TEXT,
            insertbackground=theme.TEXT,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=theme.OUTLINE_VARIANT,
            highlightcolor=theme.ACCENT,
            font=theme.FONT_MONO,
            width=12,
        )
        entry.insert(0, selected)
        entry.pack(side="left", ipady=7, ipadx=6)
        widgets.button(
            custom,
            "Apply colour",
            lambda: self._apply_custom(entry),
            kind="tonal",
        ).pack(side="left", padx=(8, 0))
        self._custom_error = tk.Label(
            custom,
            text="",
            bg=theme.CARD,
            fg=theme.DANGER,
            font=theme.FONT_XS,
            anchor="w",
        )
        self._custom_error.pack(side="left", padx=(10, 0), fill="x", expand=True)
        entry.bind("<Return>", lambda _event: self._apply_custom(entry))

        widgets.button(
            custom,
            "Reset to defaults",
            self._reset,
            kind="text",
        ).pack(side="right")

        # -- preview --------------------------------------------------------
        preview = widgets.Card(
            self.container,
            title="Preview",
            subtitle="Live sample of the generated Material 3 roles.",
            padding=20,
        )
        preview.pack(fill="x")
        primary = widgets.button(preview.body, "Filled", None, kind="primary")
        primary.pack(side="left", padx=(0, 8))
        widgets.button(preview.body, "Tonal", None, kind="tonal").pack(side="left", padx=(0, 8))
        widgets.button(preview.body, "Outlined", None, kind="outlined").pack(
            side="left", padx=(0, 8)
        )
        widgets.button(preview.body, "Text", None, kind="text").pack(side="left")
        sample = tk.BooleanVar(value=True)
        widgets.Toggle(preview.body, sample, bg=theme.CARD).pack(side="right")
        chips = widgets.chip_row(
            preview.body,
            ["Primary", "Secondary", "Tertiary", "Error"],
            bg=theme.CARD,
        )
        chips.pack(side="right", padx=(0, 18))
        widgets.Pill(chips, "Tertiary", fg=theme.COLORS["on_tertiary_container"], bg=theme.COLORS["tertiary_container"]).pack(side="left", padx=(6, 0), pady=2)

    # -- helpers -----------------------------------------------------------
    def _swatch_strip(self, parent: tk.Misc) -> None:
        strip = tk.Frame(parent, bg=theme.CARD)
        strip.pack(fill="x", pady=(18, 0))
        roles = [
            ("Primary", "primary", "on_primary"),
            ("Secondary", "secondary", "on_secondary"),
            ("Tertiary", "tertiary", "on_tertiary"),
            ("Surface", "surface_container", "on_surface"),
            ("Error", "error", "on_error"),
        ]
        for index, (label, fill_role, on_role) in enumerate(roles):
            block = tk.Frame(
                strip,
                bg=theme.COLORS[fill_role],
                highlightthickness=0,
            )
            block.grid(row=0, column=index, sticky="nsew", padx=(0, 6))
            strip.columnconfigure(index, weight=1)
            tk.Label(
                block,
                text=fill_role.replace("_", " ").title(),
                bg=theme.COLORS[fill_role],
                fg=theme.COLORS[on_role],
                font=theme.FONT_XS_BOLD,
                anchor="w",
                padx=10,
                pady=8,
            ).pack(fill="x")
            tk.Label(
                block,
                text=label,
                bg=theme.COLORS[fill_role],
                fg=theme.COLORS[on_role],
                font=theme.FONT_XS,
                anchor="w",
                padx=10,
                pady=6,
            ).pack(fill="x")

    def _row_label(self, parent: tk.Misc, title: str, subtitle: str) -> None:
        tk.Label(
            parent,
            text=title,
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_BOLD,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            parent,
            text=subtitle,
            bg=theme.CARD,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
        ).pack(fill="x", pady=(1, 0))

    # -- commands ----------------------------------------------------------
    def _apply(self, **changes) -> None:
        settings = self.app.settings
        self.app.set_appearance(
            Settings(
                seed=changes.get("seed", settings.seed),
                mode=changes.get("mode", settings.mode),
                contrast=changes.get("contrast", settings.contrast),
            )
        )

    def _set_mode(self, mode: str) -> None:
        if mode in MODES:
            self._apply(mode=mode)

    def _set_contrast(self, contrast: str) -> None:
        if contrast in CONTRASTS:
            self._apply(contrast=contrast)

    def _set_seed(self, color: str) -> None:
        self._apply(seed=color)

    def _apply_custom(self, entry: tk.Entry) -> None:
        value = entry.get().strip()
        if normalize_hex(value, fallback="") == "":
            self._custom_error.configure(text="Use a hex colour such as #6750A4.")
            return
        self._apply(seed=value)

    def _reset(self) -> None:
        self.app.set_appearance(Settings(DEFAULT_SEED, DEFAULT_MODE, DEFAULT_CONTRAST))
