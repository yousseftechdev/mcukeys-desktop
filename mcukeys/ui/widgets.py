"""Material You widgets for the Tkinter UI.

The widgets here intentionally avoid new dependencies.  Rounded surfaces,
filled/tonal/outlined buttons, chips, switches, checkboxes and navigation items
are drawn by :mod:`mcukeys.ui.raster` -- which anti-aliases the Material 3
shapes into photo images -- and placed on ``tk.Canvas`` instances without
requiring a themed native widget set.

Surfaces are created once and then updated in place, so hover and pressed
feedback no longer clears and repaints the whole canvas.
"""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Callable, Iterable
from tkinter import font as tkfont
from tkinter import ttk

from . import raster, theme


def _widget_bg(widget: tk.Misc) -> str:
    for option in ("background", "bg"):
        try:
            value = widget.cget(option)
        except tk.TclError:
            continue
        if value:
            return str(value)
    return theme.SURFACE


def paint_icon(
    surface: raster.Raster,
    name: str,
    cx: float,
    cy: float,
    color: str,
    *,
    size: float = 20,
) -> None:
    """Paint one of the small outline icons used by the navigation and header."""
    half = size / 2
    left, top, right, bottom = cx - half, cy - half, cx + half, cy + half
    width = 1.6

    def line(x1: float, y1: float, x2: float, y2: float) -> None:
        surface.path([(x1, y1), (x2, y2)], width, color)

    def oval(x1: float, y1: float, x2: float, y2: float, fill: str = "") -> None:
        radius = min(x2 - x1, y2 - y1) / 2
        if fill:
            surface.circle((x1 + x2) / 2, (y1 + y2) / 2, radius, fill)
        else:
            surface.arc((x1 + x2) / 2, (y1 + y2) / 2, radius - width / 2, width, color, steps=36)

    def rect(x1: float, y1: float, x2: float, y2: float) -> None:
        surface.path([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], width, color, closed=True)

    def dot(x1: float, y1: float, x2: float, y2: float) -> None:
        surface.circle((x1 + x2) / 2, (y1 + y2) / 2, min(x2 - x1, y2 - y1) / 2, color)

    if name in ("device", "key"):
        rect(cx - 5, top + 1, cx + 5, bottom - 1)
        line(cx - 2, bottom - 4, cx + 2, bottom - 4)
    elif name == "passkeys":
        oval(cx - 8, cy - 5, cx - 1, cy + 2)
        line(cx - 1, cy - 1, cx + 8, cy - 1)
        line(cx + 5, cy - 1, cx + 5, cy + 2)
        line(cx + 2, cy - 1, cx + 2, cy + 1)
    elif name == "pin":
        rect(cx - 6, cy - 1, cx + 6, cy + 8)
        surface.arc(cx, cy - 3, 5 - width / 2, width, color, start=0, extent=180, steps=18)
        dot(cx - 1, cy + 2, cx + 1, cy + 4)
    elif name == "configuration":
        for y, knob in ((cy - 5, cx - 3), (cy, cx + 4), (cy + 5, cx - 1)):
            line(cx - 7, y, cx + 7, y)
            surface.circle(knob, y, 2, color)
    elif name == "security":
        surface.path(
            [
                (cx, top + 1),
                (right - 2, cy - 4),
                (cx + 5, cy + 3),
                (cx, bottom - 1),
                (cx - 5, cy + 3),
                (left + 2, cy - 4),
            ],
            width,
            color,
            closed=True,
        )
        line(cx - 3, cy, cx - 1, cy + 2)
        line(cx - 1, cy + 2, cx + 3, cy - 2)
    elif name in ("appearance", "palette"):
        oval(left + 1, top + 1, right - 1, bottom - 1)
        dot(cx - 4, cy - 4, cx - 2, cy - 2)
        dot(cx - 1, cy - 5, cx + 1, cy - 3)
        dot(cx + 2, cy - 2, cx + 4, cy)
        dot(cx - 4, cy + 2, cx - 2, cy + 4)
    elif name == "firmware":
        rect(cx - 6, cy - 2, cx + 6, cy + 7)
        line(cx, top, cx, cy + 1)
        line(cx, cy + 1, cx - 3, cy - 2)
        line(cx, cy + 1, cx + 3, cy - 2)
        for x in (cx - 3, cx, cx + 3):
            line(x, cy + 10, x, bottom - 1)
    elif name == "logs":
        for y in (cy - 5, cy, cy + 5):
            line(cx - 7, y, cx + 7, y)
            dot(cx - 7, y - 1, cx - 5, y + 1)
    elif name == "about":
        oval(left + 1, top + 1, right - 1, bottom - 1)
        line(cx, cy - 3, cx, cy + 4)
        dot(cx - 1, cy - 6, cx + 1, cy - 4)
    elif name == "brightness":
        oval(cx - 5, cy - 5, cx + 5, cy + 5)
        for angle in range(0, 360, 45):
            radians = math.radians(angle)
            line(
                cx + math.cos(radians) * 8,
                cy + math.sin(radians) * 8,
                cx + math.cos(radians) * 10,
                cy + math.sin(radians) * 10,
            )
    elif name == "check":
        line(cx - 5, cy, cx - 1, cy + 4)
        line(cx - 1, cy + 4, cx + 5, cy - 4)


class Tooltip:
    """A tiny delayed tooltip for icon-only controls."""

    def __init__(self, widget: tk.Misc, text: str, *, delay: int = 450) -> None:
        self.widget = widget
        self.text = text
        self.delay = delay
        self._job = None
        self._window = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None) -> None:
        self._cancel()
        self._job = self.widget.after(self.delay, self._show)

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except Exception:
                pass
            self._job = None

    def _show(self) -> None:
        if self._window is not None or not self.widget.winfo_exists():
            return
        try:
            x = self.widget.winfo_rootx() + self.widget.winfo_width() // 2
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            window = tk.Toplevel(self.widget)
            window.wm_overrideredirect(True)
            window.configure(bg=theme.OUTLINE_VARIANT)
            label = tk.Label(
                window,
                text=self.text,
                bg=theme.PANEL,
                fg=theme.TEXT,
                font=theme.FONT_XS,
                padx=8,
                pady=4,
            )
            label.pack(padx=1, pady=1)
            window.geometry(f"+{x}+{y}")
            window.lift()
            self._window = window
        except tk.TclError:
            self._window = None

    def _hide(self, _event=None) -> None:
        self._cancel()
        if self._window is not None:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None


class _SurfaceCanvas(tk.Canvas):
    """Canvas that owns one cached background image plus foreground items.

    Tk cannot anti-alias canvas primitives, so every surface is rendered by
    :mod:`mcukeys.ui.raster` into a photo image.  The image item is reused and
    only its picture changes, which keeps state changes from flashing.
    """

    def _init_surface(self, background: str) -> None:
        self.surface_bg = background
        self._surface_item: int | None = None
        self._surface_image: tk.PhotoImage | None = None

    def _set_surface(
        self,
        width: int,
        height: int,
        key: tuple,
        paint: Callable[[raster.Raster], None],
    ) -> None:
        if width <= 1 or height <= 1:
            return
        if self._surface_item is None:
            self._surface_item = self.create_image(0, 0, anchor="nw", tags=("surface",))
        image = raster.compose(key, width, height, self.surface_bg, paint)
        if image is not self._surface_image:
            self.itemconfigure(self._surface_item, image=image)
            self._surface_image = image
        self.tag_lower(self._surface_item)


class RoundedFrame(tk.Canvas):
    """A canvas-backed frame with a Material 3 rounded surface."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        fill: str | None = None,
        bg: str | None = None,
        radius: int = theme.SHAPE_LG,
        padding: int = 0,
        outline: str | None = None,
        autosize_width: bool = False,
    ) -> None:
        fill = fill or theme.CARD
        canvas_bg = bg or _widget_bg(parent)
        super().__init__(parent, bg=canvas_bg, highlightthickness=0, bd=0, height=1)
        self.fill = fill
        self.surface_bg = canvas_bg
        self.radius = radius
        self.padding = padding
        self.outline = outline
        self.autosize_width = autosize_width
        self.inner = tk.Frame(self, bg=fill)
        self._surface_item: int | None = None
        self._surface_image: tk.PhotoImage | None = None
        self._window = self.create_window(padding, padding, anchor="nw", window=self.inner)
        self.bind("<Configure>", self._on_configure)
        self.inner.bind("<Configure>", self._on_inner)
        # Content is usually packed after construction, so the embedded frame
        # never sees a size change that would trigger <Configure>.  Sync the
        # canvas height once the caller has finished building the card.
        self.after_idle(self._sync_height)
        self.after(40, self._sync_height)

    def _on_inner(self, _event: tk.Event | None) -> None:
        self._sync_height()

    def _sync_height(self) -> None:
        if not self.winfo_exists():
            return
        width = self.inner.winfo_reqwidth() + 2 * self.padding
        height = self.inner.winfo_reqheight() + 2 * self.padding
        try:
            current_height = int(self.cget("height"))
            current_width = int(self.cget("width"))
        except (tk.TclError, ValueError):
            current_height, current_width = 0, 0
        if height > 1 and height != current_height:
            super().configure(height=height)
        if self.autosize_width and width != current_width:
            super().configure(width=width)

    def _on_configure(self, event: tk.Event) -> None:
        self._draw(event.width, event.height)
        self.itemconfigure(self._window, width=max(1, event.width - 2 * self.padding))

    def _draw(self, width: int, height: int) -> None:
        if width <= 1 or height <= 1:
            return
        inset = 1 if self.outline else 0
        image = raster.rounded(
            width,
            height,
            self.radius,
            self.fill,
            self.surface_bg,
            outline=self.outline,
            inset=inset,
        )
        if self._surface_item is None:
            self._surface_item = self.create_image(0, 0, anchor="nw", tags=("surface",))
        if image is not self._surface_image:
            self.itemconfigure(self._surface_item, image=image)
            self._surface_image = image
        self.tag_lower(self._surface_item)


class Card(RoundedFrame):
    """A tonal Material 3 card with an optional title and subtitle."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str | None = None,
        subtitle: str | None = None,
        *,
        padding: int = 20,
        bg: str | None = None,
        canvas_bg: str | None = None,
    ) -> None:
        bg = bg or theme.CARD
        super().__init__(
            parent,
            fill=bg,
            bg=canvas_bg,
            radius=theme.SHAPE_LG,
            padding=padding,
        )
        self.padding = padding
        self.bg = bg
        self.body = tk.Frame(self.inner, bg=bg)
        if title:
            header = tk.Frame(self.inner, bg=bg)
            header.pack(fill="x", pady=(0, 10))
            tk.Label(
                header,
                text=title,
                bg=bg,
                fg=theme.TEXT,
                font=theme.FONT_TITLE,
                anchor="w",
                justify="left",
            ).pack(fill="x")
            if subtitle:
                tk.Label(
                    header,
                    text=subtitle,
                    bg=bg,
                    fg=theme.MUTED,
                    font=theme.FONT_SM,
                    anchor="w",
                    justify="left",
                    wraplength=760,
                ).pack(fill="x", pady=(3, 0))
            self.body.pack(fill="both", expand=True)
        else:
            self.body.pack(fill="both", expand=True)


_BUTTON_KINDS = {
    "primary": "filled",
    "filled": "filled",
    "secondary": "tonal",
    "tonal": "tonal",
    "ghost": "text",
    "text": "text",
    "outlined": "outlined",
    "danger": "danger",
    "danger-tonal": "danger-tonal",
    "success": "success",
}


class MaterialButton(_SurfaceCanvas):
    """A rounded Material 3 button with filled, tonal, outlined and text variants."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None] | None = None,
        *,
        kind: str = "tonal",
        padx: int = 14,
        pady: int = 7,
        font: tuple | None = None,
        width: int | None = None,
        bg: str | None = None,
    ) -> None:
        self._text = text
        self._command = command
        self._kind = _BUTTON_KINDS.get(kind, "tonal")
        self._padx = max(12, int(padx))
        self._font_spec = font or theme.FONT_SM_BOLD
        self._enabled = True
        self._hover = False
        self._pressed = False
        self._auto_width = width is None
        self._height = 32 if pady <= 4 else 40
        self._parent_bg = bg or _widget_bg(parent)
        self._label_item: int | None = None
        self._ready = False
        super().__init__(
            parent,
            width=width or 100,
            height=self._height,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self._init_surface(self._parent_bg)
        self._ready = True
        self._fit()
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Return>", lambda _event: self.invoke())
        self.bind("<space>", lambda _event: self.invoke())
        self.bind("<Configure>", lambda _event: self._draw())
        self._draw()

    # -- public API --------------------------------------------------------
    def invoke(self) -> None:
        if self._enabled and self._command is not None:
            self._command()

    def configure(self, **kwargs):  # type: ignore[override]
        if not getattr(self, "_ready", False):
            return super().configure(**kwargs)
        redraw = False
        if "text" in kwargs:
            self._text = str(kwargs.pop("text"))
            redraw = True
        if "state" in kwargs:
            state = str(kwargs.pop("state"))
            self._enabled = state not in ("disabled", str(tk.DISABLED))
            try:
                self.configure(cursor="hand2" if self._enabled else "arrow")
                super().configure(takefocus=1 if self._enabled else 0)
            except tk.TclError:
                pass
            redraw = True
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if "font" in kwargs:
            self._font_spec = kwargs.pop("font")
            redraw = True
        if "width" in kwargs:
            self._auto_width = False
            super().configure(width=kwargs.pop("width"))
            redraw = True
        if "height" in kwargs:
            self._height = int(kwargs.pop("height"))
            super().configure(height=self._height)
            redraw = True
        if "bg" in kwargs or "background" in kwargs:
            self._parent_bg = str(kwargs.pop("bg", kwargs.pop("background", self._parent_bg)))
            self.surface_bg = self._parent_bg
            super().configure(bg=self._parent_bg)
            redraw = True
        if kwargs:
            super().configure(**kwargs)
        if redraw:
            if self._auto_width:
                self._fit()
            self._draw()
        return None

    config = configure

    def cget(self, key: str):  # type: ignore[override]
        if key == "text":
            return self._text
        if key == "state":
            return tk.NORMAL if self._enabled else tk.DISABLED
        return super().cget(key)

    # -- drawing -----------------------------------------------------------
    def _fit(self) -> None:
        try:
            measure = tkfont.Font(font=self._font_spec).measure(self._text)
        except tk.TclError:
            measure = len(self._text) * 8
        super().configure(width=max(64, measure + 2 * self._padx))

    def _colors(self) -> tuple[str | None, str, str | None]:
        kind = self._kind
        if kind == "filled":
            return theme.ACCENT, theme.ON_ACCENT, None
        if kind == "tonal":
            return theme.ACCENT_DIM, theme.ON_ACCENT_DIM, None
        if kind == "outlined":
            return None, theme.ACCENT, theme.OUTLINE
        if kind == "danger":
            return theme.DANGER, theme.ON_DANGER, None
        if kind == "danger-tonal":
            return theme.DANGER_DIM, theme.ON_DANGER_DIM, None
        if kind == "success":
            return theme.SUCCESS_DIM, theme.SUCCESS, None
        return None, theme.ACCENT, None

    def _draw(self) -> None:
        if not getattr(self, "_ready", False):
            return
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            width = int(self.cget("width"))
        if height <= 1:
            height = self._height
        if width <= 1 or height <= 1:
            return

        fill, foreground, border = self._colors()
        if not self._enabled:
            foreground = theme.blend(theme.SURFACE, theme.TEXT, 0.38)
            fill = None
            border = None

        radius = height / 2
        base = fill if fill is not None else self._parent_bg
        if self._enabled and self._pressed:
            state = theme.blend(base, foreground, 0.12)
        elif self._enabled and self._hover:
            state = theme.blend(base, foreground, 0.08)
        else:
            state = base

        highlighted = self._enabled and (self._hover or self._pressed)
        key = (
            "button",
            width,
            height,
            fill,
            border,
            state,
            self._parent_bg,
            highlighted,
        )

        def paint(surface: raster.Raster) -> None:
            if border is not None and self._enabled:
                surface.rounded_rect(0, 0, width, height, radius, border)
                surface.rounded_rect(
                    1, 1, width - 1, height - 1, max(0.5, radius - 1), state
                )
            elif fill is not None or highlighted:
                surface.rounded_rect(0, 0, width, height, radius, state)

        self._set_surface(width, height, key, paint)

        if self._label_item is None:
            self._label_item = self.create_text(
                width / 2,
                height / 2,
                text=self._text,
                fill=foreground,
                font=self._font_spec,
                anchor="center",
            )
        else:
            self.coords(self._label_item, width / 2, height / 2)
            self.itemconfigure(
                self._label_item,
                text=self._text,
                fill=foreground,
                font=self._font_spec,
            )

    # -- events ------------------------------------------------------------
    def _on_enter(self, _event: tk.Event) -> None:
        if self._enabled:
            self._hover = True
            self._draw()

    def _on_leave(self, _event: tk.Event) -> None:
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event: tk.Event) -> None:
        if not self._enabled:
            return
        self._pressed = True
        self.focus_set()
        self._draw()

    def _on_release(self, event: tk.Event) -> None:
        if not self._enabled:
            return
        inside = 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if was_pressed and inside:
            self.invoke()

def button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None] | None = None,
    *,
    kind: str = "secondary",
    padx: int = 14,
    pady: int = 7,
    font: tuple | None = None,
    width: int | None = None,
    bg: str | None = None,
) -> MaterialButton:
    return MaterialButton(
        parent,
        text,
        command,
        kind=kind,
        padx=padx,
        pady=pady,
        font=font,
        width=width,
        bg=bg,
    )


class Pill(_SurfaceCanvas):
    """A Material 3 assist/filter chip."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        *,
        fg: str | None = None,
        bg: str | None = None,
        font: tuple | None = None,
    ) -> None:
        self._text = text
        self._fg = fg or theme.ON_ACCENT_DIM
        self._bg = bg or theme.ACCENT_DIM
        font = font or theme.FONT_XS_BOLD
        self._font = font
        try:
            text_width = tkfont.Font(font=font).measure(text)
        except tk.TclError:
            text_width = len(text) * 7
        width = max(36, text_width + 18)
        height = 24
        self._width = width
        self._height = height
        self._label_item: int | None = None
        self._parent_bg = _widget_bg(parent)
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0,
        )
        self._init_surface(self._parent_bg)
        self.bind("<Configure>", lambda _event: self._draw())
        self._draw()

    def _draw(self) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            width = self._width
        if height <= 1:
            height = self._height
        key = ("pill", width, height, self._bg, self._parent_bg)
        self._set_surface(
            width,
            height,
            key,
            lambda surface: surface.rounded_rect(0, 0, width, height, 8, self._bg),
        )
        if self._label_item is None:
            self._label_item = self.create_text(
                width / 2,
                height / 2,
                text=self._text,
                fill=self._fg,
                font=self._font,
                anchor="center",
            )
        else:
            self.coords(self._label_item, width / 2, height / 2)


class ProgressBar(_SurfaceCanvas):
    """A slim Material 3 linear progress indicator with a determinate value."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        value: float = 0.0,
        height: int = 8,
        bg: str | None = None,
    ) -> None:
        parent_bg = bg or _widget_bg(parent)
        super().__init__(
            parent,
            width=220,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
        )
        self._init_surface(parent_bg)
        self._value = max(0.0, min(1.0, float(value)))
        self._height = height
        self.bind("<Configure>", lambda _event: self._draw())
        self._draw()

    def set(self, value: float) -> None:
        value = max(0.0, min(1.0, float(value)))
        if abs(value - self._value) < 0.002 and value not in (0.0, 1.0):
            return
        self._value = value
        self._draw()

    @property
    def value(self) -> float:
        return self._value

    def _draw(self) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            width = 220
        if height <= 1:
            height = self._height
        value = self._value
        fill = max(0.0, (width - 2) * value)
        if value > 0:
            fill = max(float(height), fill)
        fill = min(float(width), fill)
        key = (
            "progress",
            width,
            height,
            round(value, 4),
            theme.PANEL,
            theme.ACCENT,
            self.surface_bg,
        )

        def paint(surface: raster.Raster) -> None:
            surface.rounded_rect(0, 0, width, height, height / 2, theme.PANEL)
            if fill > 0:
                surface.rounded_rect(0, 0, fill, height, height / 2, theme.ACCENT)

        self._set_surface(width, height, key, paint)


def divider(parent: tk.Misc, *, pady: int = 10, bg: str | None = None) -> tk.Frame:
    line = tk.Frame(parent, bg=bg or theme.BORDER, height=1)
    line.pack(fill="x", pady=pady)
    return line


class KeyValueGrid(tk.Frame):
    """A simple two-column label/value list."""

    def __init__(self, parent: tk.Misc, *, bg: str | None = None, value_wrap: int = 560) -> None:
        super().__init__(parent, bg=bg or theme.CARD)
        self.columnconfigure(1, weight=1)
        self.bg = bg or theme.CARD
        self.value_wrap = value_wrap
        self._row = 0

    def add(self, key: str, value: str, *, mono: bool = False, color: str | None = None) -> tk.Label:
        tk.Label(
            self,
            text=key,
            bg=self.bg,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="nw",
            justify="left",
        ).grid(row=self._row, column=0, sticky="nw", padx=(0, 24), pady=5)
        value_label = tk.Label(
            self,
            text=value,
            bg=self.bg,
            fg=color or theme.TEXT,
            font=theme.FONT_MONO if mono else theme.FONT_BODY,
            anchor="nw",
            justify="left",
            wraplength=self.value_wrap,
        )
        value_label.grid(row=self._row, column=1, sticky="nw", pady=5)
        self._row += 1
        return value_label


class Toggle(_SurfaceCanvas):
    """A Material 3 switch."""

    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.BooleanVar,
        command: Callable[[bool], None] | None = None,
        *,
        width: int = 52,
        height: int = 32,
        bg: str | None = None,
    ) -> None:
        parent_bg = bg or _widget_bg(parent)
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=1,
        )
        self._init_surface(parent_bg)
        self.variable = variable
        self.command = command
        self._width = width
        self._height = height
        self._enabled = True
        self._hover = False
        self._trace = variable.trace_add("write", lambda *_: self._draw())
        self.bind("<Button-1>", self._on_click)
        self.bind("<Return>", self._on_click)
        self.bind("<space>", self._on_click)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Configure>", lambda _event: self._draw())
        self._draw()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._draw()

    def _on_click(self, _event: tk.Event) -> None:
        if not self._enabled:
            return
        self.focus_set()
        self.variable.set(not bool(self.variable.get()))
        if self.command:
            self.command(bool(self.variable.get()))

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        super().configure(takefocus=1 if enabled else 0)
        self._draw()

    def _draw(self) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            width = self._width
        if height <= 1:
            height = self._height
        on = bool(self.variable.get())
        radius = height / 2
        if not self._enabled:
            track = theme.blend(theme.SURFACE, theme.TEXT, 0.12)
            knob_color = theme.blend(theme.SURFACE, theme.TEXT, 0.38)
        elif on:
            track = theme.ACCENT_HOVER if self._hover else theme.ACCENT
            knob_color = theme.ON_ACCENT
        else:
            track = theme.PANEL
            knob_color = theme.OUTLINE
        knob_radius = radius - 6 if on else radius - 8
        center_x = width - radius if on else radius
        key = ("toggle", width, height, track, knob_color, on, knob_radius, self.surface_bg)

        def paint(surface: raster.Raster) -> None:
            surface.rounded_rect(0, 0, width, height, radius, track)
            if not on:
                surface.rounded_rect(1, 1, width - 1, height - 1, radius - 1, theme.SURFACE)
                surface.rounded_rect(2, 2, width - 2, height - 2, radius - 2, track)
            surface.circle(center_x, radius, knob_radius, knob_color)

        self._set_surface(width, height, key, paint)

    def destroy(self) -> None:
        try:
            self.variable.trace_remove("write", self._trace)
        except Exception:
            pass
        super().destroy()


class Checkbox(_SurfaceCanvas):
    """A Material 3 checkbox with a label."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        variable: tk.BooleanVar,
        *,
        command: Callable[[bool], None] | None = None,
        bg: str | None = None,
        font: tuple | None = None,
    ) -> None:
        self.variable = variable
        self.text = text
        self.font = font or theme.FONT_SM
        self.command = command
        self._enabled = True
        self._hover = False
        self._parent_bg = bg or _widget_bg(parent)
        try:
            text_width = tkfont.Font(font=font).measure(text)
        except tk.TclError:
            text_width = len(text) * 7
        self._canvas_width = text_width + 34
        self._label_item: int | None = None
        super().__init__(
            parent,
            width=self._canvas_width,
            height=30,
            bg=self._parent_bg,
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self._init_surface(self._parent_bg)
        self._trace = variable.trace_add("write", lambda *_: self._draw())
        self.bind("<Button-1>", self._on_click)
        self.bind("<Return>", self._on_click)
        self.bind("<space>", self._on_click)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Configure>", lambda _event: self._draw())
        self._draw()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._draw()

    def _on_click(self, _event: tk.Event) -> None:
        if not self._enabled:
            return
        self.focus_set()
        self.variable.set(not bool(self.variable.get()))
        if self.command:
            self.command(bool(self.variable.get()))

    def _draw(self) -> None:
        checked = bool(self.variable.get())
        box_x, box_y, box_size = 2, 7, 16
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            width = self._canvas_width
        if height <= 1:
            height = 30
        border = theme.OUTLINE if self._hover else theme.BORDER_LIGHT
        key = ("checkbox", width, height, checked, border, self._parent_bg)

        def paint(surface: raster.Raster) -> None:
            if checked:
                surface.rounded_rect(
                    box_x, box_y, box_x + box_size, box_y + box_size, 4, theme.ACCENT
                )
                surface.path(
                    [
                        (box_x + 4, box_y + 8),
                        (box_x + 7, box_y + 11),
                        (box_x + 12, box_y + 5),
                    ],
                    2,
                    theme.ON_ACCENT,
                )
            else:
                surface.rounded_rect(
                    box_x, box_y, box_x + box_size, box_y + box_size, 4, border
                )
                surface.rounded_rect(
                    box_x + 1,
                    box_y + 1,
                    box_x + box_size - 1,
                    box_y + box_size - 1,
                    3,
                    self._parent_bg,
                )

        self._set_surface(width, height, key, paint)
        color = theme.TEXT if self._enabled else theme.MUTED
        if self._label_item is None:
            self._label_item = self.create_text(
                28, 15, text=self.text, fill=color, font=self.font, anchor="w"
            )
        else:
            self.itemconfigure(self._label_item, text=self.text, fill=color, font=self.font)

    def destroy(self) -> None:
        try:
            self.variable.trace_remove("write", self._trace)
        except Exception:
            pass
        super().destroy()


class Segmented(_SurfaceCanvas):
    """A connected Material 3 segmented button group.

    The group is painted as a single surface -- a rounded container with the
    selected and hovered segments inside it -- so no nested frame can show its
    square corners through the rounded ends.
    """

    _PADDING = 3
    _SEGMENT_HEIGHT = 32

    def __init__(
        self,
        parent: tk.Misc,
        options: Iterable[tuple[str, str]],
        value: str,
        command: Callable[[str], None],
        *,
        bg: str | None = None,
    ) -> None:
        parent_bg = bg or _widget_bg(parent)
        entries = [(str(label), str(option)) for label, option in options]
        font = theme.FONT_SM_BOLD
        try:
            metrics: tkfont.Font | None = tkfont.Font(font=font)
        except tk.TclError:
            metrics = None
        widths = [
            max(56, (metrics.measure(label) if metrics else len(label) * 8) + 28)
            for label, _option in entries
        ]
        self._segments = entries
        self._command = command
        self._value = value
        self._font = font
        self._widths = widths
        self._hover_index = -1
        width = sum(widths) + 2 * self._PADDING
        height = self._SEGMENT_HEIGHT + 2 * self._PADDING
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._init_surface(parent_bg)
        self._labels: list[int] = []
        left = self._PADDING
        for label, _option in entries:
            self._labels.append(
                self.create_text(
                    left + widths[len(self._labels)] / 2,
                    height / 2,
                    text=label,
                    fill=theme.ACCENT,
                    font=font,
                    anchor="center",
                )
            )
            left += widths[len(self._labels) - 1]
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda _event: self._set_hover(-1))
        self.bind("<Button-1>", self._on_click)
        self._draw()

    def _selected_index(self) -> int:
        for index, (_label, option) in enumerate(self._segments):
            if option == self._value:
                return index
        return -1

    def _index_at(self, x: int) -> int:
        left = self._PADDING
        for index, width in enumerate(self._widths):
            if x < left + width:
                return index
            left += width
        return len(self._widths) - 1

    def _set_hover(self, index: int) -> None:
        if index != self._hover_index:
            self._hover_index = index
            self._draw()

    def _on_motion(self, event: tk.Event) -> None:
        self._set_hover(self._index_at(event.x))

    def _on_click(self, event: tk.Event) -> None:
        index = self._index_at(event.x)
        if 0 <= index < len(self._segments):
            self._command(self._segments[index][1])

    def _draw(self) -> None:
        width = sum(self._widths) + 2 * self._PADDING
        height = self._SEGMENT_HEIGHT + 2 * self._PADDING
        selected = self._selected_index()
        hovered = self._hover_index if self._hover_index != selected else -1
        hover_color = theme.blend(theme.PANEL, theme.TEXT, 0.06)
        key = (
            "segmented",
            width,
            height,
            self._value,
            hovered,
            tuple(self._widths),
            theme.PANEL,
            theme.ACCENT_DIM,
            hover_color,
            self.surface_bg,
        )

        def paint(surface: raster.Raster) -> None:
            surface.rounded_rect(0, 0, width, height, height / 2, theme.PANEL)
            left = self._PADDING
            for index, span in enumerate(self._widths):
                if index == selected:
                    fill = theme.ACCENT_DIM
                elif index == hovered:
                    fill = hover_color
                else:
                    fill = None
                if fill is not None:
                    surface.rounded_rect(
                        left + 1,
                        self._PADDING,
                        left + span - 1,
                        height - self._PADDING,
                        (height - 2 * self._PADDING) / 2,
                        fill,
                    )
                left += span

        self._set_surface(width, height, key, paint)
        for index, item in enumerate(self._labels):
            self.itemconfigure(
                item,
                text=self._segments[index][0],
                fill=theme.ON_ACCENT_DIM if index == selected else theme.ACCENT,
                font=self._font,
            )


class Swatch(tk.Frame):
    """A selectable seed-colour swatch."""

    def __init__(
        self,
        parent: tk.Misc,
        color: str,
        *,
        selected: bool = False,
        command: Callable[[], None] | None = None,
        bg: str | None = None,
        size: int = 40,
    ) -> None:
        parent_bg = bg or _widget_bg(parent)
        super().__init__(parent, bg=parent_bg)
        self.color = color
        self.selected = selected
        self.command = command
        self._size = size
        self._parent_bg = parent_bg
        self.canvas = tk.Canvas(
            self,
            width=size + 8,
            height=size + 8,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._invoke)
        self.canvas.bind("<Return>", self._invoke)
        self.canvas.bind("<space>", self._invoke)
        self._draw()

    def _invoke(self, _event=None) -> None:
        if self.command is not None:
            self.command()

    def _draw(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        size = self._size + 8
        ring: str | None = theme.ACCENT if self.selected else None
        ring_width = 3.0 if self.selected else 0.0
        check = theme.on_color(self.color) if self.selected else None
        key = (
            "swatch",
            size,
            self.color,
            self._parent_bg,
            ring,
            ring_width,
            bool(self.selected),
        )

        def paint(surface: raster.Raster) -> None:
            if ring is not None:
                surface.arc(
                    size / 2,
                    size / 2,
                    size / 2 - ring_width / 2,
                    ring_width,
                    ring,
                    steps=48,
                )
            surface.circle(size / 2, size / 2, size / 2 - 6, self.color)
            surface.arc(
                size / 2,
                size / 2,
                size / 2 - 6,
                1,
                theme.OUTLINE_VARIANT,
                steps=48,
            )
            if check is not None:
                surface.path(
                    [
                        (size / 2 - 5, size / 2),
                        (size / 2 - 1, size / 2 + 4),
                        (size / 2 + 5, size / 2 - 5),
                    ],
                    2,
                    check,
                )

        image = raster.compose(key, size, size, self._parent_bg, paint)
        canvas.create_image(0, 0, anchor="nw", image=image)
        self._image = image


class NavItem(_SurfaceCanvas):
    """A Material 3 navigation-drawer destination."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        icon: str,
        command: Callable[[], None],
        *,
        bg: str | None = None,
        height: int = 46,
    ) -> None:
        parent_bg = bg or _widget_bg(parent)
        super().__init__(
            parent,
            width=200,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self._init_surface(parent_bg)
        self.text = text
        self.icon = icon
        self.command = command
        self._height = height
        self._active = False
        self._hover = False
        self._label_item: int | None = None
        self.bind("<Button-1>", self._on_click)
        self.bind("<Return>", self._on_click)
        self.bind("<space>", self._on_click)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Configure>", lambda _event: self._draw())
        self._draw()

    def set_active(self, active: bool) -> None:
        self._active = active
        self._draw()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._draw()

    def _on_click(self, _event: tk.Event) -> None:
        self.command()

    def _draw(self) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            width = int(self.cget("width"))
        if height <= 1:
            height = self._height
        radius = 23
        surface_color: str | None = None
        if self._active:
            surface_color = theme.ACCENT_DIM
            color = theme.ON_ACCENT_DIM
        elif self._hover:
            surface_color = theme.blend(self.surface_bg, theme.TEXT, 0.06)
            color = theme.TEXT
        else:
            color = theme.MUTED
        key = (
            "nav",
            width,
            height,
            surface_color,
            self._active,
            self.icon,
            color,
            self.surface_bg,
        )

        def paint(surface: raster.Raster) -> None:
            if surface_color is not None:
                surface.rounded_rect(0, 1, width, height - 1, radius, surface_color)
            paint_icon(surface, self.icon, 26, height / 2, color, size=20)

        self._set_surface(width, height, key, paint)
        if self._label_item is None:
            self._label_item = self.create_text(
                48,
                height / 2,
                text=self.text,
                fill=color,
                font=theme.FONT_SM_BOLD,
                anchor="w",
            )
        else:
            self.coords(self._label_item, 48, height / 2)
            self.itemconfigure(self._label_item, fill=color)


class IconButton(_SurfaceCanvas):
    """A circular Material 3 icon button."""

    def __init__(
        self,
        parent: tk.Misc,
        icon: str,
        command: Callable[[], None],
        *,
        size: int = 40,
        bg: str | None = None,
        tooltip: str | None = None,
    ) -> None:
        parent_bg = bg or _widget_bg(parent)
        super().__init__(
            parent,
            width=size,
            height=size,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )
        self._init_surface(parent_bg)
        self.icon = icon
        self.command = command
        self._size = size
        self._hover = False
        self.bind("<Button-1>", self._on_click)
        self.bind("<Return>", self._on_click)
        self.bind("<space>", self._on_click)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Configure>", lambda _event: self._draw())
        if tooltip:
            Tooltip(self, tooltip)
        self._draw()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._draw()

    def _on_click(self, _event: tk.Event) -> None:
        self.command()

    def _draw(self) -> None:
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1:
            width = self._size
        if height <= 1:
            height = self._size
        radius = min(width, height) / 2
        halo = (
            theme.blend(self.surface_bg, theme.TEXT, 0.08) if self._hover else None
        )
        color = theme.TEXT if self._hover else theme.MUTED
        key = (
            "icon-button",
            width,
            height,
            halo,
            self.icon,
            color,
            self.surface_bg,
        )

        def paint(surface: raster.Raster) -> None:
            if halo is not None:
                surface.rounded_rect(2, 2, width - 2, height - 2, radius - 2, halo)
            paint_icon(surface, self.icon, width / 2, height / 2, color, size=20)

        self._set_surface(width, height, key, paint)


class ScrollFrame(tk.Frame):
    """A vertically scrollable container."""

    def __init__(self, parent: tk.Misc, *, bg: str | None = None) -> None:
        surface = bg or theme.BG
        super().__init__(parent, bg=surface)
        self.canvas = tk.Canvas(self, bg=surface, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(
            self,
            orient="vertical",
            command=self.canvas.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.inner = tk.Frame(self.canvas, bg=surface)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_wheel)
        self.canvas.bind("<Leave>", self._unbind_wheel)

    def _on_scroll(self, first: str, last: str) -> None:
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.scrollbar.pack_forget()
        else:
            self.scrollbar.pack(side="right", fill="y")
        self.scrollbar.set(first, last)

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)

    def _bind_wheel(self, _event: tk.Event) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _unbind_wheel(self, _event: tk.Event) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _on_wheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-event.delta / 120), "units")

    def scroll_to_top(self) -> None:
        self.canvas.yview_moveto(0.0)


class Spinner(tk.Canvas):
    """A small rotating arc used to indicate background work."""

    def __init__(self, parent: tk.Misc, *, size: int = 18, bg: str | None = None) -> None:
        surface = bg or theme.BG
        super().__init__(
            parent, width=size, height=size, bg=surface, highlightthickness=0, bd=0
        )
        self._size = size
        self._bg = surface
        self._angle = 0
        self._running = False
        self._job = None

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._tick()

    def stop(self) -> None:
        self._running = False
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        self.delete("all")

    def _tick(self) -> None:
        if not self._running:
            return
        pad = 3
        size = self._size
        angle = self._angle
        image = raster.compose(
            ("spinner", size, angle, theme.ACCENT, self._bg),
            size,
            size,
            self._bg,
            lambda surface: surface.arc(
                size / 2,
                size / 2,
                size / 2 - pad,
                2,
                theme.ACCENT,
                start=angle,
                extent=270,
                steps=18,
            ),
        )
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=image)
        self._angle = (self._angle + 30) % 360
        self._job = self.after(60, self._tick)


def chip_row(parent: tk.Misc, items: list[str], *, bg: str | None = None) -> tk.Frame:
    """A horizontal row of small chips."""
    row = tk.Frame(parent, bg=bg or theme.CARD)
    for text in items:
        Pill(row, text).pack(side="left", padx=(0, 6), pady=2)
    return row


def paint_dot(canvas: tk.Canvas, color: str, size: int = 9, bg: str | None = None) -> None:
    """Paint a small Material status dot with smooth edges."""
    background = bg or _widget_bg(canvas)
    image = raster.compose(
        ("dot", size, color, background),
        size,
        size,
        background,
        lambda surface: surface.circle(size / 2, size / 2, size / 2, color),
    )
    canvas.delete("all")
    canvas.create_image(0, 0, anchor="nw", image=image)
    canvas._dot_image = image  # type: ignore[attr-defined]


def dot(parent: tk.Misc, color: str, size: int = 9, bg: str | None = None) -> tk.Canvas:
    canvas = tk.Canvas(
        parent, width=size, height=size, bg=bg or theme.SIDEBAR, highlightthickness=0, bd=0
    )
    paint_dot(canvas, color, size, bg)
    return canvas


def brand_mark(canvas: tk.Canvas, size: int = 34, bg: str | None = None) -> None:
    """Paint the application mark (three concentric circles) on *canvas*."""
    background = bg or _widget_bg(canvas)

    def paint(surface: raster.Raster) -> None:
        surface.circle(size / 2, size / 2, size / 2 - 1, theme.ACCENT_DIM)
        surface.circle(size / 2, size / 2, size / 2 - 9, theme.ACCENT)
        surface.circle(size / 2, size / 2, size / 2 - 14, theme.ON_ACCENT)

    image = raster.compose(
        ("brand", size, theme.ACCENT_DIM, theme.ACCENT, theme.ON_ACCENT, background),
        size,
        size,
        background,
        paint,
    )
    canvas.delete("all")
    canvas.create_image(0, 0, anchor="nw", image=image)
    canvas._brand_image = image  # type: ignore[attr-defined]


def spacer(parent: tk.Misc, height: int = 10, bg: str | None = None) -> tk.Frame:
    frame = tk.Frame(parent, bg=bg or theme.BG, height=height)
    frame.pack(fill="x")
    return frame
