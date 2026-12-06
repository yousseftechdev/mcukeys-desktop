"""Reusable Tk widgets styled for the MCUKeys dark theme."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from . import theme


class Card(tk.Frame):
    """A bordered panel with an optional title and subtitle."""

    def __init__(
        self,
        parent: tk.Misc,
        title: str | None = None,
        subtitle: str | None = None,
        *,
        padding: int = 18,
        bg: str = theme.CARD,
    ) -> None:
        super().__init__(
            parent,
            bg=bg,
            bd=0,
            highlightthickness=1,
            highlightbackground=theme.BORDER,
            highlightcolor=theme.BORDER,
        )
        self.padding = padding
        self.bg = bg
        self.body = tk.Frame(self, bg=bg)
        if title:
            header = tk.Frame(self, bg=bg)
            header.pack(fill="x", padx=padding, pady=(padding - 3, 0))
            tk.Label(
                header,
                text=title,
                bg=bg,
                fg=theme.TEXT,
                font=theme.FONT_MD_BOLD,
                anchor="w",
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
                    wraplength=720,
                ).pack(fill="x", pady=(3, 0))
            self.body.pack(fill="both", expand=True, padx=padding, pady=(12, padding))
        else:
            self.body.pack(fill="both", expand=True, padx=padding, pady=padding)


_BUTTON_COLORS = {
    "primary": (theme.ACCENT, theme.ACCENT_HOVER, theme.ACCENT_PRESSED, "#FFFFFF"),
    "secondary": (theme.CARD_HOVER, theme.BORDER_LIGHT, theme.BORDER, theme.TEXT),
    "ghost": (theme.CARD, theme.CARD_HOVER, theme.BORDER, theme.MUTED),
    "danger": (theme.DANGER_DIM, "#4A2329", "#2F161A", theme.DANGER),
    "success": (theme.SUCCESS_DIM, "#1D4A3A", "#122E24", theme.SUCCESS),
}


def button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None] | None = None,
    *,
    kind: str = "secondary",
    padx: int = 14,
    pady: int = 7,
    font: tuple = theme.FONT_SM_BOLD,
    width: int | None = None,
) -> tk.Button:
    bg, hover, pressed, fg = _BUTTON_COLORS.get(kind, _BUTTON_COLORS["secondary"])
    widget = tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        activebackground=pressed,
        activeforeground=fg,
        disabledforeground=theme.SUBTLE,
        relief="flat",
        bd=0,
        highlightthickness=0,
        takefocus=0,
        cursor="hand2",
        font=font,
        padx=padx,
        pady=pady,
        width=width,
    )

    def on_enter(_event: tk.Event) -> None:
        if str(widget["state"]) != tk.DISABLED:
            widget.configure(bg=hover)

    def on_leave(_event: tk.Event) -> None:
        if str(widget["state"]) != tk.DISABLED:
            widget.configure(bg=bg)

    widget.bind("<Enter>", on_enter)
    widget.bind("<Leave>", on_leave)
    return widget


class Pill(tk.Label):
    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        *,
        fg: str = theme.ACCENT,
        bg: str = theme.ACCENT_DIM,
        font: tuple = theme.FONT_XS_BOLD,
    ) -> None:
        super().__init__(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=font,
            padx=8,
            pady=3,
            bd=0,
        )


def divider(parent: tk.Misc, *, pady: int = 10, bg: str = theme.BORDER) -> tk.Frame:
    line = tk.Frame(parent, bg=bg, height=1)
    line.pack(fill="x", pady=pady)
    return line


class KeyValueGrid(tk.Frame):
    """A simple two-column label/value list."""

    def __init__(self, parent: tk.Misc, *, bg: str = theme.CARD, value_wrap: int = 560) -> None:
        super().__init__(parent, bg=bg)
        self.columnconfigure(1, weight=1)
        self.bg = bg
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
        ).grid(row=self._row, column=0, sticky="nw", padx=(0, 22), pady=4)
        value_label = tk.Label(
            self,
            text=value,
            bg=self.bg,
            fg=color or theme.TEXT,
            font=theme.FONT_MONO if mono else theme.FONT,
            anchor="nw",
            justify="left",
            wraplength=self.value_wrap,
        )
        value_label.grid(row=self._row, column=1, sticky="nw", pady=4)
        self._row += 1
        return value_label


class Toggle(tk.Canvas):
    """A small animated on/off switch."""

    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.BooleanVar,
        command: Callable[[bool], None] | None = None,
        *,
        width: int = 46,
        height: int = 26,
        bg: str = theme.CARD,
    ) -> None:
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.variable = variable
        self.command = command
        self._w = width
        self._h = height
        self._enabled = True
        self._trace = variable.trace_add("write", lambda *_: self._draw())
        self.bind("<Button-1>", self._on_click)
        self.bind("<Enter>", lambda _e: self._draw(hover=True))
        self.bind("<Leave>", lambda _e: self._draw(hover=False))
        self._draw()

    def _on_click(self, _event: tk.Event) -> None:
        if not self._enabled:
            return
        self.variable.set(not bool(self.variable.get()))
        if self.command:
            self.command(bool(self.variable.get()))

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def _draw(self, hover: bool = False) -> None:
        self.delete("all")
        on = bool(self.variable.get())
        track = theme.ACCENT if on else (theme.BORDER_LIGHT if hover else theme.BORDER)
        if not self._enabled:
            track = theme.BORDER
        radius = self._h / 2
        self.create_oval(0, 0, self._h, self._h, fill=track, outline=track)
        self.create_oval(self._w - self._h, 0, self._w, self._h, fill=track, outline=track)
        self.create_rectangle(radius, 0, self._w - radius, self._h, fill=track, outline=track)
        knob_r = radius - 4
        cx = (self._w - radius) if on else radius
        knob_color = "#FFFFFF" if self._enabled else theme.SUBTLE
        self.create_oval(
            cx - knob_r,
            radius - knob_r,
            cx + knob_r,
            radius + knob_r,
            fill=knob_color,
            outline=knob_color,
        )

    def destroy(self) -> None:
        try:
            self.variable.trace_remove("write", self._trace)
        except Exception:
            pass
        super().destroy()


class ScrollFrame(tk.Frame):
    """A vertically scrollable container."""

    def __init__(self, parent: tk.Misc, *, bg: str = theme.BG) -> None:
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(
            self,
            orient="vertical",
            command=self.canvas.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.inner = tk.Frame(self.canvas, bg=bg)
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

    def __init__(self, parent: tk.Misc, *, size: int = 18, bg: str = theme.BG) -> None:
        super().__init__(
            parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0
        )
        self._size = size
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
        self.delete("all")
        pad = 3
        self.create_arc(
            pad,
            pad,
            self._size - pad,
            self._size - pad,
            start=self._angle,
            extent=270,
            style="arc",
            outline=theme.ACCENT,
            width=2,
        )
        self._angle = (self._angle + 30) % 360
        self._job = self.after(60, self._tick)


def chip_row(parent: tk.Misc, items: list[str], *, bg: str = theme.CARD) -> tk.Frame:
    """A horizontal row of small pills."""
    row = tk.Frame(parent, bg=bg)
    for text in items:
        Pill(row, text).pack(side="left", padx=(0, 6), pady=2)
    return row


def dot(parent: tk.Misc, color: str, size: int = 9, bg: str = theme.SIDEBAR) -> tk.Canvas:
    canvas = tk.Canvas(
        parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0
    )
    canvas.create_oval(0, 0, size, size, fill=color, outline=color)
    return canvas


def spacer(parent: tk.Misc, height: int = 10, bg: str = theme.BG) -> tk.Frame:
    frame = tk.Frame(parent, bg=bg, height=height)
    frame.pack(fill="x")
    return frame
