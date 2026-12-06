"""Base class for pages shown in the main content area."""

from __future__ import annotations

import tkinter as tk

from .. import theme
from ..widgets import ScrollFrame


class Page:
    name = "page"
    title = "Page"
    subtitle = ""

    def __init__(self, app, parent: tk.Misc) -> None:
        self.app = app
        self.frame = tk.Frame(parent, bg=theme.BG)
        self.scroll = ScrollFrame(self.frame, bg=theme.BG)
        self.scroll.pack(fill="both", expand=True)
        self.container = tk.Frame(self.scroll.inner, bg=theme.BG)
        self.container.pack(fill="both", expand=True, padx=28, pady=20)
        self._dirty = True

    # -- lifecycle ---------------------------------------------------------
    def build(self) -> None:
        """Build static widgets.  Called once after construction."""

    def render(self) -> None:
        """Rebuild the page content from the current session state."""

    def on_show(self) -> None:
        if self._dirty:
            self.render()
            self._dirty = False
        self.scroll.scroll_to_top()

    def on_hide(self) -> None:
        pass

    def invalidate(self) -> None:
        self._dirty = True

    # -- helpers -----------------------------------------------------------
    def clear(self) -> None:
        for child in self.container.winfo_children():
            child.destroy()

    def empty_state(
        self,
        title: str,
        message: str,
        *,
        action_text: str | None = None,
        action=None,
    ) -> tk.Frame:
        frame = tk.Frame(self.container, bg=theme.BG)
        frame.pack(fill="both", expand=True, pady=60)
        tk.Label(
            frame,
            text=title,
            bg=theme.BG,
            fg=theme.TEXT,
            font=theme.FONT_LG,
        ).pack(pady=(0, 8))
        tk.Label(
            frame,
            text=message,
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.FONT,
            justify="center",
            wraplength=460,
        ).pack()
        if action_text and action:
            from ..widgets import button

            button(frame, action_text, action, kind="primary").pack(pady=(18, 0))
        return frame
