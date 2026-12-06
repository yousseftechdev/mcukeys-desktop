"""Visual theme for the Tkinter UI."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

BG = "#0E0F12"
SIDEBAR = "#131418"
PANEL = "#181A1F"
CARD = "#1D1F25"
CARD_HOVER = "#23262E"
BORDER = "#2A2D35"
BORDER_LIGHT = "#343843"
TEXT = "#ECEEF2"
MUTED = "#9AA0AB"
SUBTLE = "#6C7380"
ACCENT = "#6C8CFF"
ACCENT_HOVER = "#809BFF"
ACCENT_PRESSED = "#5A79E6"
ACCENT_DIM = "#252E4A"
SUCCESS = "#3DDC97"
SUCCESS_DIM = "#173A2D"
WARNING = "#FFB454"
WARNING_DIM = "#3A2C17"
DANGER = "#FF5C6C"
DANGER_HOVER = "#FF7482"
DANGER_DIM = "#3A1C21"

FONT_FAMILY = "Segoe UI"
MONO_FAMILY = "Consolas"

FONT = (FONT_FAMILY, 10)
FONT_SM = (FONT_FAMILY, 9)
FONT_XS = (FONT_FAMILY, 8)
FONT_MD = (FONT_FAMILY, 11)
FONT_MD_BOLD = (FONT_FAMILY, 11, "bold")
FONT_LG = (FONT_FAMILY, 14, "bold")
FONT_XL = (FONT_FAMILY, 20, "bold")
FONT_BOLD = (FONT_FAMILY, 10, "bold")
FONT_SM_BOLD = (FONT_FAMILY, 9, "bold")
FONT_XS_BOLD = (FONT_FAMILY, 8, "bold")
FONT_MONO = (MONO_FAMILY, 9)
FONT_MONO_SM = (MONO_FAMILY, 8)


def apply_theme(root: tk.Misc) -> None:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(
        "Dark.Treeview",
        background=CARD,
        fieldbackground=CARD,
        foreground=TEXT,
        borderwidth=0,
        relief="flat",
        rowheight=34,
        font=FONT,
    )
    style.map(
        "Dark.Treeview",
        background=[("selected", ACCENT_DIM)],
        foreground=[("selected", TEXT)],
    )
    style.configure(
        "Dark.Treeview.Heading",
        background=PANEL,
        foreground=MUTED,
        relief="flat",
        borderwidth=0,
        font=FONT_XS_BOLD,
        padding=(10, 8),
    )
    style.map("Dark.Treeview.Heading", background=[("active", PANEL)])
    style.layout("Dark.Treeview", [("Dark.Treeview.treearea", {"sticky": "nswe"})])

    style.configure(
        "Dark.Vertical.TScrollbar",
        background=BORDER,
        troughcolor=BG,
        bordercolor=BG,
        arrowcolor=MUTED,
        relief="flat",
        borderwidth=0,
        width=10,
    )
    style.map(
        "Dark.Vertical.TScrollbar",
        background=[("active", BORDER_LIGHT), ("pressed", BORDER_LIGHT)],
    )
    style.configure(
        "Dark.Horizontal.TScrollbar",
        background=BORDER,
        troughcolor=BG,
        bordercolor=BG,
        arrowcolor=MUTED,
        relief="flat",
        borderwidth=0,
    )
    style.configure(
        "Dark.TCombobox",
        fieldbackground=PANEL,
        background=PANEL,
        foreground=TEXT,
        arrowcolor=MUTED,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        insertcolor=TEXT,
        padding=6,
    )
    style.map(
        "Dark.TCombobox",
        fieldbackground=[("readonly", PANEL)],
        foreground=[("readonly", TEXT)],
        background=[("active", CARD_HOVER)],
    )
