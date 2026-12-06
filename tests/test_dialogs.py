"""Dialog construction tests.

These catch Tk option mistakes (for example passing ``ipady`` to an ``Entry``)
without needing to run the event loop.  Tk is skipped when no display exists.
"""

from __future__ import annotations

import tkinter as tk

import pytest

from mcukeys.ui import dialogs


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk is not available in this environment")
    window.withdraw()
    try:
        yield window
    finally:
        window.destroy()


def test_pin_dialogs_construct(root: tk.Tk) -> None:
    dialogs._PinDialog(root, "Enter PIN", "Enter the PIN.").destroy()
    dialogs._NewPinDialog(root, "Set PIN", "Choose a PIN.", 4, 63).destroy()
    dialogs._ChangePinDialog(root, "Change PIN", 4, 63).destroy()


def test_policy_and_length_dialogs_construct(root: tk.Tk) -> None:
    dialogs._MinLengthDialog(root, 4, 63).destroy()
    dialogs._PolicyDialog(root, "", False).destroy()


def test_confirm_and_alert_dialogs_construct(root: tk.Tk) -> None:
    dialogs._ConfirmDialog(
        root, "Confirm", "Are you sure?", "Confirm", danger=True, require_text=None
    ).destroy()
    dialogs._ConfirmDialog(
        root, "Reset", "Type RESET.", "Reset", danger=True, require_text="RESET"
    ).destroy()
    dialogs._AlertDialog(root, "Alert", "Something happened.", "info").destroy()
