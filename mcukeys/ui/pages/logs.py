"""Live application log page."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk

from .. import theme, widgets
from .base import Page

LEVELS = ["All", "debug", "info", "warning", "error", "tx"]


class LogsPage(Page):
    name = "logs"
    title = "Logs"
    subtitle = "Live CTAP traffic and application events"

    def build(self) -> None:
        self._last_seq = 0
        self._timer = None
        self._filter = tk.StringVar(value="All")
        self._level_colors = {
            "debug": theme.SUBTLE,
            "info": theme.TEXT,
            "warning": theme.WARNING,
            "error": theme.DANGER,
            "tx": theme.ACCENT,
        }

        toolbar = tk.Frame(self.container, bg=theme.BG)
        toolbar.pack(fill="x", pady=(0, 10))
        tk.Label(
            toolbar,
            text="Level",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.FONT_SM,
        ).pack(side="left", padx=(0, 8))
        self._combo = ttk.Combobox(
            toolbar,
            textvariable=self._filter,
            values=LEVELS,
            state="readonly",
            width=10,
            style="Dark.TCombobox",
            font=theme.FONT_SM,
        )
        self._combo.pack(side="left")
        self._combo.bind("<<ComboboxSelected>>", lambda _event: self._rebuild())

        widgets.button(toolbar, "Copy", self._copy, kind="ghost").pack(
            side="right", padx=(6, 0)
        )
        widgets.button(toolbar, "Save…", self._save, kind="ghost").pack(
            side="right", padx=(6, 0)
        )
        widgets.button(toolbar, "Clear", self._clear, kind="ghost").pack(side="right")

        frame = tk.Frame(
            self.container,
            bg=theme.CARD,
            highlightthickness=1,
            highlightbackground=theme.BORDER,
        )
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            frame,
            columns=("time", "level", "message"),
            show="headings",
            style="Dark.Treeview",
            height=26,
        )
        self.tree.heading("time", text="TIME")
        self.tree.heading("level", text="LEVEL")
        self.tree.heading("message", text="MESSAGE")
        self.tree.column("time", width=110, anchor="w", stretch=False)
        self.tree.column("level", width=80, anchor="w", stretch=False)
        self.tree.column("message", width=760, anchor="w")
        scroll = ttk.Scrollbar(
            frame,
            orient="vertical",
            command=self.tree.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        for level, color in self._level_colors.items():
            self.tree.tag_configure(level, foreground=color)
        self._rebuild()

    def render(self) -> None:
        # The log view owns its widgets and refreshes on a timer.
        pass

    # -- lifecycle ---------------------------------------------------------
    def on_show(self) -> None:
        super().on_show()
        self._rebuild()
        self._start()

    def on_hide(self) -> None:
        self._stop()

    def _start(self) -> None:
        if self._timer is None:
            self._tick()

    def _stop(self) -> None:
        if self._timer is not None:
            try:
                self.frame.after_cancel(self._timer)
            except Exception:
                pass
            self._timer = None

    def _tick(self) -> None:
        entries = self.app.log.since(self._last_seq)
        if entries:
            self._last_seq = entries[-1].seq
            self._insert(entries)
        try:
            self._timer = self.frame.after(400, self._tick)
        except tk.TclError:
            self._timer = None

    # -- rendering ---------------------------------------------------------
    def _selected_level(self) -> str | None:
        value = self._filter.get()
        return None if value == "All" else value

    def _insert(self, entries) -> None:
        level_filter = self._selected_level()
        at_bottom = True
        try:
            at_bottom = self.tree.yview()[1] > 0.97
        except tk.TclError:
            pass
        for entry in entries:
            if level_filter and entry.level != level_filter:
                continue
            tag = entry.level if entry.level in self._level_colors else "info"
            self.tree.insert(
                "",
                "end",
                values=(entry.time_text, entry.level.upper(), entry.message),
                tags=(tag,),
            )
        if at_bottom:
            children = self.tree.get_children()
            if children:
                self.tree.see(children[-1])

    def _rebuild(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        entries = self.app.log.snapshot()
        self._last_seq = entries[-1].seq if entries else 0
        self._insert(entries)

    def _clear(self) -> None:
        self.app.log.clear()
        self._last_seq = 0
        for item in self.tree.get_children():
            self.tree.delete(item)

    # -- export ------------------------------------------------------------
    def _save(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.frame,
            title="Save log",
            defaultextension=".log",
            filetypes=[("Log files", "*.log"), ("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        lines = [
            f"{entry.time_text}  {entry.level.upper():<8} {entry.message}"
            for entry in self.app.log.snapshot()
        ]
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
        except OSError as exc:
            self.app.report_error(exc)
            return
        self.app.set_status(f"Log saved to {path}")

    def _copy(self) -> None:
        selection = self.tree.selection()
        if selection:
            lines = []
            for iid in selection:
                values = self.tree.item(iid, "values")
                lines.append(f"{values[0]}  {values[1]:<8} {values[2]}")
        else:
            lines = [
                f"{entry.time_text}  {entry.level.upper():<8} {entry.message}"
                for entry in self.app.log.snapshot()
            ]
        self.frame.clipboard_clear()
        self.frame.clipboard_append("\n".join(lines))
        self.app.set_status("Log copied to the clipboard.")
