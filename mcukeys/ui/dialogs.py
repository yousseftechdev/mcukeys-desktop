"""Modal dialogs used by the application."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from . import theme, widgets


class Modal(tk.Toplevel):
    def __init__(self, parent: tk.Misc, title: str, *, width: int = 460) -> None:
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.configure(bg=theme.BG)
        self.resizable(False, False)
        self.transient(parent)
        self.result = None
        self._parent = parent
        self._width = width
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _event: self.cancel())

        self.content = tk.Frame(self, bg=theme.BG)
        self.content.pack(fill="both", expand=True, padx=22, pady=(18, 6))
        self.button_row = tk.Frame(self, bg=theme.BG)
        self.button_row.pack(fill="x", padx=22, pady=(8, 18))

    def add_button(
        self,
        text: str,
        command: Callable[[], None],
        *,
        kind: str = "secondary",
        side: str = "right",
    ) -> tk.Button:
        btn = widgets.button(self.button_row, text, command, kind=kind)
        btn.pack(side=side, padx=(6, 0))
        return btn

    def cancel(self) -> None:
        self.result = None
        self.destroy()

    def finish(self, result) -> None:
        self.result = result
        self.destroy()

    def show(self):
        self.update_idletasks()
        width = max(self._width, self.winfo_reqwidth())
        height = self.winfo_reqheight()
        self.geometry(f"{width}x{height}")
        self.update_idletasks()
        try:
            px = self._parent.winfo_rootx()
            py = self._parent.winfo_rooty()
            pw = self._parent.winfo_width()
            ph = self._parent.winfo_height()
            x = px + max(0, (pw - self.winfo_width()) // 2)
            y = py + max(0, (ph - self.winfo_height()) // 3)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass
        self.deiconify()
        self.lift()
        self.focus_force()
        self.grab_set()
        self.wait_window()
        return self.result


def _heading(parent: tk.Misc, title: str, message: str) -> None:
    tk.Label(
        parent,
        text=title,
        bg=theme.BG,
        fg=theme.TEXT,
        font=theme.FONT_LG,
        anchor="w",
        justify="left",
        wraplength=400,
    ).pack(fill="x")
    if message:
        tk.Label(
            parent,
            text=message,
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
            justify="left",
            wraplength=400,
        ).pack(fill="x", pady=(6, 0))


def _entry(parent: tk.Misc, *, show: str = "") -> tk.Entry:
    entry = tk.Entry(
        parent,
        bg=theme.PANEL,
        fg=theme.TEXT,
        insertbackground=theme.TEXT,
        disabledbackground=theme.CARD,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=theme.BORDER,
        highlightcolor=theme.ACCENT,
        font=theme.FONT_MD,
        show=show,
    )
    return entry


def _field_label(parent: tk.Misc, text: str) -> None:
    tk.Label(
        parent, text=text, bg=theme.BG, fg=theme.MUTED, font=theme.FONT_SM, anchor="w"
    ).pack(fill="x", pady=(12, 4))


class _PinDialog(Modal):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        *,
        confirm_label: str = "Continue",
    ) -> None:
        super().__init__(parent, title)
        _heading(self.content, title, message)
        _field_label(self.content, "PIN")
        self.pin = _entry(self.content, show="•")
        self.pin.pack(fill="x", ipady=6)
        self.error = tk.Label(
            self.content, text="", bg=theme.BG, fg=theme.DANGER, font=theme.FONT_SM, anchor="w"
        )
        self.error.pack(fill="x", pady=(6, 0))
        self.pin.bind("<Return>", lambda _event: self._submit())
        self.add_button(confirm_label, self._submit, kind="primary")
        self.add_button("Cancel", self.cancel)
        self.after(50, self.pin.focus_set)

    def _submit(self) -> None:
        value = self.pin.get()
        if not value:
            self.error.configure(text="Enter your PIN.")
            return
        self.finish(value)


def ask_pin(
    parent: tk.Misc,
    title: str = "Enter PIN",
    message: str = "Enter the FIDO2 PIN for this security key.",
    *,
    confirm_label: str = "Unlock",
) -> str | None:
    return _PinDialog(parent, title, message, confirm_label=confirm_label).show()


class _NewPinDialog(Modal):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        min_len: int,
        max_len: int,
        *,
        confirm_label: str = "Save PIN",
    ) -> None:
        super().__init__(parent, title)
        self.min_len = min_len
        self.max_len = max_len
        _heading(self.content, title, message)
        _field_label(self.content, "New PIN")
        self.new_pin = _entry(self.content, show="•")
        self.new_pin.pack(fill="x", ipady=6)
        _field_label(self.content, "Confirm new PIN")
        self.confirm_pin = _entry(self.content, show="•")
        self.confirm_pin.pack(fill="x", ipady=6)
        self.hint = tk.Label(
            self.content,
            text=f"{min_len}-{max_len} characters.",
            bg=theme.BG,
            fg=theme.SUBTLE,
            font=theme.FONT_XS,
            anchor="w",
        )
        self.hint.pack(fill="x", pady=(6, 0))
        self.error = tk.Label(
            self.content, text="", bg=theme.BG, fg=theme.DANGER, font=theme.FONT_SM, anchor="w"
        )
        self.error.pack(fill="x", pady=(2, 0))
        self.confirm_pin.bind("<Return>", lambda _event: self._submit())
        self.add_button(confirm_label, self._submit, kind="primary")
        self.add_button("Cancel", self.cancel)
        self.after(50, self.new_pin.focus_set)

    def _submit(self) -> None:
        value = self.new_pin.get()
        if len(value) < self.min_len:
            self.error.configure(text=f"PIN must be at least {self.min_len} characters.")
            return
        if len(value) > self.max_len:
            self.error.configure(text=f"PIN must be at most {self.max_len} characters.")
            return
        if value != self.confirm_pin.get():
            self.error.configure(text="The PINs do not match.")
            return
        self.finish(value)


def ask_new_pin(
    parent: tk.Misc,
    title: str = "Set a PIN",
    message: str = "Choose a PIN to protect passkeys and device settings.",
    min_len: int = 4,
    max_len: int = 63,
) -> str | None:
    return _NewPinDialog(parent, title, message, min_len, max_len).show()


class _ChangePinDialog(Modal):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        min_len: int,
        max_len: int,
    ) -> None:
        super().__init__(parent, title)
        self.min_len = min_len
        self.max_len = max_len
        _heading(
            self.content,
            title,
            "Enter the current PIN, then choose a new PIN.",
        )
        _field_label(self.content, "Current PIN")
        self.current = _entry(self.content, show="•")
        self.current.pack(fill="x", ipady=6)
        _field_label(self.content, "New PIN")
        self.new_pin = _entry(self.content, show="•")
        self.new_pin.pack(fill="x", ipady=6)
        _field_label(self.content, "Confirm new PIN")
        self.confirm_pin = _entry(self.content, show="•")
        self.confirm_pin.pack(fill="x", ipady=6)
        self.error = tk.Label(
            self.content, text="", bg=theme.BG, fg=theme.DANGER, font=theme.FONT_SM, anchor="w"
        )
        self.error.pack(fill="x", pady=(6, 0))
        self.confirm_pin.bind("<Return>", lambda _event: self._submit())
        self.add_button("Change PIN", self._submit, kind="primary")
        self.add_button("Cancel", self.cancel)
        self.after(50, self.current.focus_set)

    def _submit(self) -> None:
        current = self.current.get()
        value = self.new_pin.get()
        if not current:
            self.error.configure(text="Enter the current PIN.")
            return
        if len(value) < self.min_len:
            self.error.configure(text=f"PIN must be at least {self.min_len} characters.")
            return
        if len(value) > self.max_len:
            self.error.configure(text=f"PIN must be at most {self.max_len} characters.")
            return
        if value != self.confirm_pin.get():
            self.error.configure(text="The PINs do not match.")
            return
        self.finish((current, value))


def ask_change_pin(
    parent: tk.Misc,
    title: str = "Change PIN",
    min_len: int = 4,
    max_len: int = 63,
) -> tuple[str, str] | None:
    return _ChangePinDialog(parent, title, min_len, max_len).show()


class _MinLengthDialog(Modal):
    def __init__(self, parent: tk.Misc, current: int, max_len: int) -> None:
        super().__init__(parent, "Minimum PIN length")
        _heading(
            self.content,
            "Minimum PIN length",
            "Set the shortest PIN the authenticator will accept. "
            "The minimum can only be increased.",
        )
        _field_label(self.content, f"Minimum length (current: {current})")
        row = tk.Frame(self.content, bg=theme.BG)
        row.pack(fill="x")
        self.value = tk.StringVar(value=str(current))
        entry = _entry(row)
        entry.configure(textvariable=self.value, width=8, justify="center")
        entry.pack(side="left", ipady=6)
        tk.Label(
            row, text="characters", bg=theme.BG, fg=theme.MUTED, font=theme.FONT_SM
        ).pack(side="left", padx=(8, 0))
        self.force = tk.BooleanVar(value=False)
        check = tk.Checkbutton(
            self.content,
            text="Require a PIN change before the next use",
            variable=self.force,
            bg=theme.BG,
            fg=theme.TEXT,
            activebackground=theme.BG,
            activeforeground=theme.TEXT,
            selectcolor=theme.PANEL,
            font=theme.FONT_SM,
            anchor="w",
        )
        check.pack(fill="x", pady=(12, 0))
        self.error = tk.Label(
            self.content, text="", bg=theme.BG, fg=theme.DANGER, font=theme.FONT_SM, anchor="w"
        )
        self.error.pack(fill="x", pady=(6, 0))
        self.add_button("Update", self._submit, kind="primary")
        self.add_button("Cancel", self.cancel)
        self._max = max_len

    def _submit(self) -> None:
        try:
            value = int(self.value.get())
        except ValueError:
            self.error.configure(text="Enter a number.")
            return
        if value < 4 or value > self._max:
            self.error.configure(text=f"Choose a value between 4 and {self._max}.")
            return
        self.finish((value, bool(self.force.get())))


def ask_min_length(parent: tk.Misc, current: int, max_len: int = 63) -> tuple[int, bool] | None:
    return _MinLengthDialog(parent, current, max_len).show()


class _PolicyDialog(Modal):
    def __init__(self, parent: tk.Misc, url: str, has_policy: bool) -> None:
        super().__init__(parent, "PIN complexity policy")
        _heading(
            self.content,
            "PIN complexity policy",
            "Require specific character classes in the FIDO2 PIN. "
            "The authenticator stores the policy; the exact current bitmask is not "
            "reported by the firmware.",
        )
        if has_policy:
            tk.Label(
                self.content,
                text="A custom policy is currently configured. The options below "
                "replace it when you save.",
                bg=theme.ACCENT_DIM,
                fg=theme.ACCENT,
                font=theme.FONT_XS,
                anchor="w",
                justify="left",
                wraplength=400,
                padx=10,
                pady=8,
            ).pack(fill="x", pady=(12, 0))
        self.vars = {
            "Uppercase (A-Z)": tk.BooleanVar(value=True),
            "Lowercase (a-z)": tk.BooleanVar(value=True),
            "Digits (0-9)": tk.BooleanVar(value=True),
            "Symbols": tk.BooleanVar(value=False),
        }
        box = tk.Frame(self.content, bg=theme.BG)
        box.pack(fill="x", pady=(12, 0))
        for label, var in self.vars.items():
            tk.Checkbutton(
                box,
                text=label,
                variable=var,
                bg=theme.BG,
                fg=theme.TEXT,
                activebackground=theme.BG,
                activeforeground=theme.TEXT,
                selectcolor=theme.PANEL,
                font=theme.FONT_SM,
                anchor="w",
            ).pack(fill="x", pady=1)
        _field_label(self.content, "Policy URL (optional)")
        self.url = _entry(self.content)
        self.url.insert(0, url)
        self.url.pack(fill="x", ipady=6)
        self.add_button("Save policy", self._submit, kind="primary")
        self.add_button("Cancel", self.cancel)

    def _submit(self) -> None:
        policy = 0
        for bit, var in zip((0x01, 0x02, 0x04, 0x08), self.vars.values()):
            if var.get():
                policy |= bit
        self.finish((policy, self.url.get().strip()))


def ask_policy(parent: tk.Misc, url: str = "", has_policy: bool = False):
    return _PolicyDialog(parent, url, has_policy).show()


class _ConfirmDialog(Modal):
    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        confirm_label: str,
        *,
        danger: bool,
        require_text: str | None,
    ) -> None:
        super().__init__(parent, title)
        _heading(self.content, title, message)
        self.require_text = require_text
        self.entry = None
        if require_text:
            _field_label(self.content, f'Type "{require_text}" to confirm')
            self.entry = _entry(self.content)
            self.entry.pack(fill="x", ipady=6)
        self.error = tk.Label(
            self.content, text="", bg=theme.BG, fg=theme.DANGER, font=theme.FONT_SM, anchor="w"
        )
        self.error.pack(fill="x", pady=(6, 0))
        self.add_button(
            confirm_label, self._submit, kind="danger" if danger else "primary"
        )
        self.add_button("Cancel", self.cancel)
        if self.entry:
            self.entry.bind("<Return>", lambda _event: self._submit())
            self.after(50, self.entry.focus_set)

    def _submit(self) -> None:
        if self.require_text:
            assert self.entry is not None
            if self.entry.get().strip() != self.require_text:
                self.error.configure(text=f'Type "{self.require_text}" exactly.')
                return
        self.finish(True)


def confirm(
    parent: tk.Misc,
    title: str,
    message: str,
    *,
    confirm_label: str = "Confirm",
    danger: bool = True,
    require_text: str | None = None,
) -> bool:
    result = _ConfirmDialog(
        parent,
        title,
        message,
        confirm_label,
        danger=danger,
        require_text=require_text,
    ).show()
    return bool(result)


class _AlertDialog(Modal):
    def __init__(self, parent: tk.Misc, title: str, message: str, kind: str) -> None:
        super().__init__(parent, title)
        color = {
            "error": theme.DANGER,
            "warning": theme.WARNING,
            "success": theme.SUCCESS,
        }.get(kind, theme.ACCENT)
        tk.Frame(self.content, bg=color, height=3).pack(fill="x", pady=(0, 14))
        _heading(self.content, title, message)
        self.add_button("OK", lambda: self.finish(True), kind="primary")


def alert(parent: tk.Misc, title: str, message: str, *, kind: str = "info") -> None:
    _AlertDialog(parent, title, message, kind).show()
