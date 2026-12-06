"""Material You (Material Design 3) theme for the Tkinter UI.

The module implements a small, dependency-free colour engine:

* sRGB ⇄ CIELAB conversion and perceptually even tonal palettes
* Material 3 colour roles for light and dark schemes
* three contrast levels (standard, medium, high)
* dynamic schemes generated from a single seed colour

``apply_settings`` refreshes the module-level role aliases used by the widgets
and pages.  ``apply_theme`` configures the ttk styles and picks the best
available fonts for the current Windows installation.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from ..settings import Settings

# ---------------------------------------------------------------------------
# Colour utilities
# ---------------------------------------------------------------------------

_D65_X = 0.95047
_D65_Z = 1.08883


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    text = value.lstrip("#")
    if len(text) == 3:
        text = "".join(char * 2 for char in text)
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def rgb_to_hex(rgb: tuple[float, float, float] | tuple[int, int, int]) -> str:
    channels = []
    for channel in rgb:
        value = channel * 255 if isinstance(channel, float) and channel <= 1.0 else channel
        channels.append(max(0, min(255, int(round(value)))))
    return "#{:02X}{:02X}{:02X}".format(*channels)


def _srgb_to_linear(channel: float) -> float:
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(channel: float) -> float:
    return 12.92 * channel if channel <= 0.0031308 else 1.055 * channel ** (1 / 2.4) - 0.055


def rgb_to_lab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    red, green, blue = (_srgb_to_linear(channel) for channel in rgb)
    x = 0.4124564 * red + 0.3575761 * green + 0.1804375 * blue
    y = 0.2126729 * red + 0.7151522 * green + 0.0721750 * blue
    z = 0.0193339 * red + 0.1191920 * green + 0.9503041 * blue
    xr, yr, zr = x / _D65_X, y, z / _D65_Z

    def pivot(value: float) -> float:
        return value ** (1 / 3) if value > 216 / 24389 else (841 / 108) * value + 4 / 29

    fx, fy, fz = pivot(xr), pivot(yr), pivot(zr)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def _lab_to_linear_rgb(lab: tuple[float, float, float]) -> tuple[float, float, float]:
    lightness, a, b = lab
    fy = (lightness + 16) / 116
    fx = fy + a / 500
    fz = fy - b / 200

    def pivot(value: float) -> float:
        return value ** 3 if value ** 3 > 216 / 24389 else (value - 4 / 29) * 108 / 841

    x = pivot(fx) * _D65_X
    y = pivot(fy)
    z = pivot(fz) * _D65_Z
    red = 3.2404542 * x - 1.5371385 * y - 0.4985314 * z
    green = -0.9692660 * x + 1.8760108 * y + 0.0415560 * z
    blue = 0.0556434 * x - 0.2040259 * y + 1.0572252 * z
    return red, green, blue


def lab_to_rgb(lab: tuple[float, float, float]) -> tuple[float, float, float]:
    return tuple(
        _linear_to_srgb(max(0.0, min(1.0, channel)))
        for channel in _lab_to_linear_rgb(lab)
    )


def lab_to_lch(lab: tuple[float, float, float]) -> tuple[float, float, float]:
    lightness, a, b = lab
    chroma = math.hypot(a, b)
    hue = math.degrees(math.atan2(b, a)) % 360
    return lightness, chroma, hue


def lch_to_lab(lightness: float, chroma: float, hue: float) -> tuple[float, float, float]:
    angle = math.radians(hue)
    return lightness, chroma * math.cos(angle), chroma * math.sin(angle)


def _in_gamut(lab: tuple[float, float, float], tolerance: float = 0.0015) -> bool:
    return all(-tolerance <= channel <= 1 + tolerance for channel in _lab_to_linear_rgb(lab))


def tone_color(hue: float, chroma: float, tone: float) -> str:
    """Return the sRGB colour for *tone* (L*) at the requested hue/chroma."""
    tone = max(0.0, min(100.0, float(tone)))
    if chroma <= 0 or tone <= 0 or tone >= 100:
        return rgb_to_hex(lab_to_rgb((tone, 0.0, 0.0)))
    low, high = 0.0, chroma
    best = 0.0
    for _ in range(22):
        middle = (low + high) / 2
        if _in_gamut(lch_to_lab(tone, middle, hue)):
            best = middle
            low = middle
        else:
            high = middle
    return rgb_to_hex(lab_to_rgb(lch_to_lab(tone, best, hue)))


def blend(first: str, second: str, amount: float) -> str:
    """Mix two colours in sRGB space (``amount`` = share of *second*)."""
    amount = max(0.0, min(1.0, amount))
    left = hex_to_rgb(first)
    right = hex_to_rgb(second)
    return rgb_to_hex(tuple(a + (b - a) * amount for a, b in zip(left, right)))


def _relative_luminance(color: str) -> float:
    red, green, blue = (_srgb_to_linear(channel / 255) for channel in hex_to_rgb(color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first: str, second: str) -> float:
    lighter = max(_relative_luminance(first), _relative_luminance(second))
    darker = min(_relative_luminance(first), _relative_luminance(second))
    return (lighter + 0.05) / (darker + 0.05)


def on_color(color: str) -> str:
    """Pick black or white for the best WCAG contrast on *color*."""
    return "#000000" if contrast_ratio(color, "#000000") >= contrast_ratio(color, "#FFFFFF") else "#FFFFFF"


# ---------------------------------------------------------------------------
# Material 3 scheme construction
# ---------------------------------------------------------------------------

_LIGHT_TONES = {
    "primary": ("primary", 40),
    "on_primary": ("primary", 100),
    "primary_container": ("primary", 90),
    "on_primary_container": ("primary", 10),
    "inverse_primary": ("primary", 80),
    "secondary": ("secondary", 40),
    "on_secondary": ("secondary", 100),
    "secondary_container": ("secondary", 90),
    "on_secondary_container": ("secondary", 10),
    "tertiary": ("tertiary", 40),
    "on_tertiary": ("tertiary", 100),
    "tertiary_container": ("tertiary", 90),
    "on_tertiary_container": ("tertiary", 10),
    "error": ("error", 40),
    "on_error": ("error", 100),
    "error_container": ("error", 90),
    "on_error_container": ("error", 10),
    "surface": ("neutral", 98),
    "on_surface": ("neutral", 10),
    "surface_variant": ("neutral_variant", 90),
    "on_surface_variant": ("neutral_variant", 30),
    "surface_container_lowest": ("neutral", 100),
    "surface_container_low": ("neutral", 96),
    "surface_container": ("neutral", 94),
    "surface_container_high": ("neutral", 92),
    "surface_container_highest": ("neutral", 90),
    "outline": ("neutral_variant", 50),
    "outline_variant": ("neutral_variant", 80),
    "inverse_surface": ("neutral", 20),
    "inverse_on_surface": ("neutral", 95),
    "surface_dim": ("neutral", 87),
    "surface_bright": ("neutral", 98),
    "scrim": ("neutral", 0),
}

_DARK_TONES = {
    "primary": ("primary", 80),
    "on_primary": ("primary", 20),
    "primary_container": ("primary", 30),
    "on_primary_container": ("primary", 90),
    "inverse_primary": ("primary", 40),
    "secondary": ("secondary", 80),
    "on_secondary": ("secondary", 20),
    "secondary_container": ("secondary", 30),
    "on_secondary_container": ("secondary", 90),
    "tertiary": ("tertiary", 80),
    "on_tertiary": ("tertiary", 20),
    "tertiary_container": ("tertiary", 30),
    "on_tertiary_container": ("tertiary", 90),
    "error": ("error", 80),
    "on_error": ("error", 20),
    "error_container": ("error", 30),
    "on_error_container": ("error", 90),
    "surface": ("neutral", 6),
    "on_surface": ("neutral", 90),
    "surface_variant": ("neutral_variant", 30),
    "on_surface_variant": ("neutral_variant", 80),
    "surface_container_lowest": ("neutral", 4),
    "surface_container_low": ("neutral", 10),
    "surface_container": ("neutral", 12),
    "surface_container_high": ("neutral", 17),
    "surface_container_highest": ("neutral", 22),
    "outline": ("neutral_variant", 60),
    "outline_variant": ("neutral_variant", 30),
    "inverse_surface": ("neutral", 90),
    "inverse_on_surface": ("neutral", 20),
    "surface_dim": ("neutral", 6),
    "surface_bright": ("neutral", 24),
    "scrim": ("neutral", 0),
}


def _shift_tone(role: str, tone: int, mode: str, contrast: str) -> int:
    if contrast == "standard":
        return tone
    step = 1 if contrast == "medium" else 2
    delta = 0
    if mode == "light":
        if role in ("primary", "secondary", "tertiary", "error"):
            delta = -10 * step
        elif role == "on_surface":
            delta = -5 * step
        elif role == "on_surface_variant":
            delta = -10 * step
        elif role in ("outline", "outline_variant"):
            delta = -10 * step
        elif role == "surface":
            delta = 1 * step
        elif role in (
            "surface_container_low",
            "surface_container",
            "surface_container_high",
            "surface_container_highest",
        ):
            delta = 1 * step
        elif role.startswith("on_") and role.endswith("_container"):
            delta = -3 * step
    else:
        if role in ("primary", "secondary", "tertiary", "error"):
            delta = 5 * step
        elif role == "on_surface":
            delta = 5 * step
        elif role == "on_surface_variant":
            delta = 5 * step
        elif role == "outline":
            delta = 10 * step
        elif role == "outline_variant":
            delta = -5 * step
        elif role == "surface":
            delta = -2 * step
        elif role in (
            "surface_container_low",
            "surface_container",
            "surface_container_high",
            "surface_container_highest",
        ):
            delta = -2 * step
        elif role.startswith("on_") and role.endswith("_container"):
            delta = 3 * step
    return max(0, min(100, tone + delta))


def resolve_mode(settings: Settings) -> str:
    if settings.mode != "system":
        return settings.mode
    if os.name != "nt":
        return "dark"
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _kind = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return "light" if int(value) else "dark"
    except Exception:
        return "dark"


def build_scheme(settings: Settings) -> dict[str, str]:
    """Generate the Material 3 colour roles for *settings*."""
    normalized = settings.normalized()
    mode = resolve_mode(normalized)
    seed = hex_to_rgb(normalized.seed)
    seed_rgb = tuple(channel / 255 for channel in seed)
    _lightness, seed_chroma, seed_hue = lab_to_lch(rgb_to_lab(seed_rgb))

    chroma = {
        "primary": max(0.0, min(56.0, seed_chroma)),
        "secondary": max(0.0, min(18.0, seed_chroma * 0.38)),
        "tertiary": max(0.0, min(30.0, seed_chroma * 0.65)),
        "neutral": 4.0,
        "neutral_variant": 8.0,
        "error": 50.0,
    }
    hues = {
        "primary": seed_hue,
        "secondary": seed_hue,
        "tertiary": (seed_hue + 60.0) % 360,
        "neutral": seed_hue,
        "neutral_variant": seed_hue,
        "error": 25.0,
    }

    tones = _LIGHT_TONES if mode == "light" else _DARK_TONES
    colors: dict[str, str] = {}
    for role, (palette, tone) in tones.items():
        adjusted = _shift_tone(role, tone, mode, normalized.contrast)
        colors[role] = tone_color(hues[palette], chroma[palette], adjusted)

    success_hue, success_chroma = 145.0, 42.0
    warning_hue, warning_chroma = 75.0, 62.0
    if mode == "light":
        colors["success"] = tone_color(success_hue, success_chroma, 35)
        colors["success_container"] = tone_color(success_hue, success_chroma, 90)
        colors["warning"] = tone_color(warning_hue, warning_chroma, 32)
        colors["warning_container"] = tone_color(warning_hue, warning_chroma, 90)
    else:
        colors["success"] = tone_color(success_hue, success_chroma, 80)
        colors["success_container"] = tone_color(success_hue, success_chroma, 30)
        colors["warning"] = tone_color(warning_hue, warning_chroma, 85)
        colors["warning_container"] = tone_color(warning_hue, warning_chroma, 30)
    colors["on_success"] = on_color(colors["success"])
    colors["on_success_container"] = on_color(colors["success_container"])
    colors["on_warning"] = on_color(colors["warning"])
    colors["on_warning_container"] = on_color(colors["warning_container"])
    return colors


# ---------------------------------------------------------------------------
# Current palette (module-level aliases are refreshed by apply_settings)
# ---------------------------------------------------------------------------

CURRENT: Settings = Settings()
MODE = "dark"
COLORS: dict[str, str] = {}

# These names are used throughout the UI.  They are deliberately kept stable
# while their values follow the generated Material 3 scheme.
BG = "#141218"
SURFACE = BG
SURFACE_DIM = BG
SURFACE_BRIGHT = BG
SIDEBAR = "#211F26"
PANEL = "#2B2930"
CARD = "#1D1B20"
CARD_HOVER = "#2B2930"
DIALOG = "#2B2930"
FIELD = "#36343B"
BORDER = "#49454F"
BORDER_LIGHT = "#79747E"
TEXT = "#E6E0E9"
MUTED = "#CAC4D0"
SUBTLE = "#938F99"
ACCENT = "#D0BCFF"
ON_ACCENT = "#381E72"
ACCENT_HOVER = "#C5B0F4"
ACCENT_PRESSED = "#B9A5EC"
ACCENT_DIM = "#4F378B"
ON_ACCENT_DIM = "#EADDFF"
SUCCESS = "#7EDBA4"
SUCCESS_DIM = "#1B3A28"
WARNING = "#F5C76A"
WARNING_DIM = "#3B2F14"
DANGER = "#F2B8B5"
DANGER_HOVER = "#F7C6C3"
DANGER_DIM = "#8C1D18"
ON_DANGER = "#601410"
ON_DANGER_DIM = "#F9DEDC"
ON_SUCCESS = "#00391D"
ON_SUCCESS_DIM = "#C8F5D8"
ON_WARNING = "#3B2F00"
ON_WARNING_DIM = "#FBEFC9"
OUTLINE = BORDER_LIGHT
OUTLINE_VARIANT = BORDER

# Shape and spacing tokens (dp / px in Tk).
SHAPE_NONE = 0
SHAPE_XS = 4
SHAPE_SM = 8
SHAPE_MD = 12
SHAPE_LG = 16
SHAPE_XL = 28
SHAPE_FULL = 999

SPACE_1 = 4
SPACE_2 = 8
SPACE_3 = 12
SPACE_4 = 16
SPACE_5 = 20
SPACE_6 = 24
SPACE_8 = 32

# Typography tokens.  apply_theme replaces the family and sizes with fonts that
# exist on the current system; the defaults keep headless imports usable.
FONT_FAMILY = "Segoe UI"
MONO_FAMILY = "Consolas"

FONT_DISPLAY = (FONT_FAMILY, 24, "bold")
FONT_HEADLINE = (FONT_FAMILY, 18, "bold")
FONT_TITLE = (FONT_FAMILY, 12, "bold")
FONT_TITLE_SM = (FONT_FAMILY, 11, "bold")
FONT_BODY_LG = (FONT_FAMILY, 11)
FONT_BODY = (FONT_FAMILY, 10)
FONT_LABEL = (FONT_FAMILY, 10, "bold")
FONT_LABEL_SM = (FONT_FAMILY, 8, "bold")

# Backwards-compatible aliases used by the existing pages.
FONT = FONT_BODY
FONT_SM = (FONT_FAMILY, 9)
FONT_XS = (FONT_FAMILY, 8)
FONT_MD = FONT_BODY_LG
FONT_MD_BOLD = FONT_TITLE
FONT_LG = (FONT_FAMILY, 15, "bold")
FONT_XL = (FONT_FAMILY, 20, "bold")
FONT_BOLD = FONT_LABEL
FONT_SM_BOLD = (FONT_FAMILY, 9, "bold")
FONT_XS_BOLD = FONT_LABEL_SM
FONT_MONO = (MONO_FAMILY, 9)
FONT_MONO_SM = (MONO_FAMILY, 8)


def apply_settings(settings: Settings | None = None) -> Settings:
    """Generate and install a Material 3 scheme, returning the normalised settings."""
    global CURRENT, MODE, COLORS
    global BG, SURFACE, SURFACE_DIM, SURFACE_BRIGHT, SIDEBAR, PANEL, CARD
    global CARD_HOVER, DIALOG, FIELD, BORDER, BORDER_LIGHT, TEXT, MUTED, SUBTLE
    global ACCENT, ON_ACCENT, ACCENT_HOVER, ACCENT_PRESSED, ACCENT_DIM, ON_ACCENT_DIM
    global SUCCESS, SUCCESS_DIM, ON_SUCCESS, ON_SUCCESS_DIM
    global WARNING, WARNING_DIM, ON_WARNING, ON_WARNING_DIM
    global DANGER, DANGER_HOVER, DANGER_DIM, ON_DANGER, ON_DANGER_DIM
    global OUTLINE, OUTLINE_VARIANT

    CURRENT = (settings or Settings()).normalized()
    MODE = resolve_mode(CURRENT)
    COLORS = build_scheme(CURRENT)

    SURFACE = COLORS["surface"]
    BG = SURFACE
    SURFACE_DIM = COLORS["surface_dim"]
    SURFACE_BRIGHT = COLORS["surface_bright"]
    SIDEBAR = COLORS["surface_container"]
    PANEL = COLORS["surface_container_high"]
    CARD = COLORS["surface_container_low"]
    CARD_HOVER = COLORS["surface_container_high"]
    DIALOG = COLORS["surface_container_high"]
    FIELD = COLORS["surface_container_highest"]
    BORDER = COLORS["outline_variant"]
    BORDER_LIGHT = COLORS["outline"]
    TEXT = COLORS["on_surface"]
    MUTED = COLORS["on_surface_variant"]
    SUBTLE = COLORS["outline"]

    ACCENT = COLORS["primary"]
    ON_ACCENT = COLORS["on_primary"]
    ACCENT_HOVER = blend(ACCENT, ON_ACCENT, 0.08)
    ACCENT_PRESSED = blend(ACCENT, ON_ACCENT, 0.12)
    ACCENT_DIM = COLORS["secondary_container"]
    ON_ACCENT_DIM = COLORS["on_secondary_container"]

    SUCCESS = COLORS["success"]
    SUCCESS_DIM = COLORS["success_container"]
    ON_SUCCESS = COLORS["on_success"]
    ON_SUCCESS_DIM = COLORS["on_success_container"]
    WARNING = COLORS["warning"]
    WARNING_DIM = COLORS["warning_container"]
    ON_WARNING = COLORS["on_warning"]
    ON_WARNING_DIM = COLORS["on_warning_container"]
    DANGER = COLORS["error"]
    DANGER_HOVER = blend(DANGER, COLORS["on_error"], 0.08)
    DANGER_DIM = COLORS["error_container"]
    ON_DANGER = COLORS["on_error"]
    ON_DANGER_DIM = COLORS["on_error_container"]

    OUTLINE = COLORS["outline"]
    OUTLINE_VARIANT = COLORS["outline_variant"]
    return CURRENT


def _pick_family(root: tk.Misc, candidates: tuple[str, ...], fallback: str) -> str:
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        return fallback
    for candidate in candidates:
        if candidate in available:
            return candidate
    return fallback


def _configure_fonts(root: tk.Misc) -> None:
    global FONT_FAMILY, MONO_FAMILY
    global FONT_DISPLAY, FONT_HEADLINE, FONT_TITLE, FONT_TITLE_SM
    global FONT_BODY_LG, FONT_BODY, FONT_LABEL, FONT_LABEL_SM
    global FONT, FONT_SM, FONT_XS, FONT_MD, FONT_MD_BOLD, FONT_LG
    global FONT_XL, FONT_BOLD, FONT_SM_BOLD, FONT_XS_BOLD
    global FONT_MONO, FONT_MONO_SM

    FONT_FAMILY = _pick_family(
        root,
        ("Roboto", "Segoe UI Variable Text", "Segoe UI", "Helvetica"),
        "Segoe UI",
    )
    MONO_FAMILY = _pick_family(
        root,
        ("Cascadia Mono", "Cascadia Code", "Consolas", "Courier New"),
        "Consolas",
    )
    FONT_DISPLAY = (FONT_FAMILY, 24, "bold")
    FONT_HEADLINE = (FONT_FAMILY, 18, "bold")
    FONT_TITLE = (FONT_FAMILY, 12, "bold")
    FONT_TITLE_SM = (FONT_FAMILY, 11, "bold")
    FONT_BODY_LG = (FONT_FAMILY, 11)
    FONT_BODY = (FONT_FAMILY, 10)
    FONT_LABEL = (FONT_FAMILY, 10, "bold")
    FONT_LABEL_SM = (FONT_FAMILY, 8, "bold")

    FONT = FONT_BODY
    FONT_SM = (FONT_FAMILY, 9)
    FONT_XS = (FONT_FAMILY, 8)
    FONT_MD = FONT_BODY_LG
    FONT_MD_BOLD = FONT_TITLE
    FONT_LG = (FONT_FAMILY, 15, "bold")
    FONT_XL = (FONT_FAMILY, 20, "bold")
    FONT_BOLD = FONT_LABEL
    FONT_SM_BOLD = (FONT_FAMILY, 9, "bold")
    FONT_XS_BOLD = FONT_LABEL_SM
    FONT_MONO = (MONO_FAMILY, 9)
    FONT_MONO_SM = (MONO_FAMILY, 8)


def apply_theme(root: tk.Misc) -> None:
    """Configure ttk styles and fonts for the current scheme."""
    _configure_fonts(root)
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
        rowheight=40,
        font=FONT_BODY,
    )
    style.map(
        "Dark.Treeview",
        background=[("selected", ACCENT_DIM)],
        foreground=[("selected", ON_ACCENT_DIM)],
    )
    style.configure(
        "Dark.Treeview.Heading",
        background=CARD,
        foreground=MUTED,
        relief="flat",
        borderwidth=0,
        font=FONT_XS_BOLD,
        padding=(12, 10),
    )
    style.map("Dark.Treeview.Heading", background=[("active", CARD)])
    style.layout("Dark.Treeview", [("Dark.Treeview.treearea", {"sticky": "nswe"})])

    style.configure(
        "Dark.Vertical.TScrollbar",
        background=OUTLINE_VARIANT,
        troughcolor=SURFACE,
        bordercolor=SURFACE,
        arrowcolor=MUTED,
        relief="flat",
        borderwidth=0,
        width=10,
    )
    style.map(
        "Dark.Vertical.TScrollbar",
        background=[("active", BORDER_LIGHT), ("pressed", BORDER_LIGHT)],
    )
    style.layout(
        "Dark.Vertical.TScrollbar",
        [
            (
                "Vertical.Scrollbar.trough",
                {
                    "sticky": "ns",
                    "children": [
                        (
                            "Vertical.Scrollbar.thumb",
                            {"expand": "1", "sticky": "nswe"},
                        )
                    ],
                },
            )
        ],
    )
    style.configure(
        "Dark.Horizontal.TScrollbar",
        background=OUTLINE_VARIANT,
        troughcolor=SURFACE,
        bordercolor=SURFACE,
        arrowcolor=MUTED,
        relief="flat",
        borderwidth=0,
    )
    style.layout(
        "Dark.Horizontal.TScrollbar",
        [
            (
                "Horizontal.Scrollbar.trough",
                {
                    "sticky": "ew",
                    "children": [
                        (
                            "Horizontal.Scrollbar.thumb",
                            {"expand": "1", "sticky": "nswe"},
                        )
                    ],
                },
            )
        ],
    )
    style.configure(
        "Dark.TCombobox",
        fieldbackground=FIELD,
        background=FIELD,
        foreground=TEXT,
        arrowcolor=MUTED,
        bordercolor=OUTLINE_VARIANT,
        lightcolor=OUTLINE_VARIANT,
        darkcolor=OUTLINE_VARIANT,
        insertcolor=TEXT,
        padding=8,
    )
    style.map(
        "Dark.TCombobox",
        fieldbackground=[("readonly", FIELD)],
        foreground=[("readonly", TEXT)],
        background=[("active", CARD_HOVER)],
        bordercolor=[("focus", ACCENT)],
    )
    for option, value in (
        ("*TCombobox*Listbox.background", PANEL),
        ("*TCombobox*Listbox.foreground", TEXT),
        ("*TCombobox*Listbox.selectBackground", ACCENT_DIM),
        ("*TCombobox*Listbox.selectForeground", ON_ACCENT_DIM),
        ("*TCombobox*Listbox.font", FONT_BODY),
    ):
        try:
            root.option_add(option, value)
        except tk.TclError:
            pass


# Initialise the aliases so importing the module always yields a valid scheme.
apply_settings(Settings())
