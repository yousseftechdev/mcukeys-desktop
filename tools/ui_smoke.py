"""Open the real window, visit every page and exit.  Development aid only."""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import tkinter as tk  # noqa: E402

from mcukeys.app import MainWindow  # noqa: E402
from mcukeys.ui import theme  # noqa: E402

PAGES = [
    "device",
    "passkeys",
    "pin",
    "configuration",
    "security",
    "logs",
    "appearance",
    "about",
]


def main() -> int:
    root = tk.Tk()
    theme.apply_theme(root)
    window = MainWindow(root)

    def visit(index: int) -> None:
        if index >= len(PAGES):
            return
        window.show_page(PAGES[index])
        print(
            f"page={PAGES[index]:<14} connected={window.session.connected} "
            f"pin={window.session.pin_set}"
        )
        root.after(700, lambda: visit(index + 1))

    root.after(900, lambda: visit(0))
    root.after(900 + 700 * len(PAGES) + 600, window.shutdown)
    root.mainloop()
    print(
        f"ui smoke finished; connected={window.session.connected} "
        f"device={window.session.product!r}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
