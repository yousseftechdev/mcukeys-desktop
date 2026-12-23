"""Development aid: switch theme modes and rebuild every page."""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import tkinter as tk  # noqa: E402

from mcukeys.app import MainWindow  # noqa: E402
from mcukeys.settings import Settings  # noqa: E402
from mcukeys.ui import theme  # noqa: E402

PAGES = [
    "device",
    "passkeys",
    "pin",
    "configuration",
    "security",
    "firmware",
    "logs",
    "appearance",
    "about",
]


def main() -> int:
    root = tk.Tk()
    theme.apply_theme(root)
    window = MainWindow(root, Settings(seed="#6750A4", mode="dark"))
    root.update()

    steps = [
        ("light", "standard", "#0061A4"),
        ("dark", "high", "#2E6B30"),
        ("system", "medium", "#006A6A"),
        ("light", "standard", "#6750A4"),
    ]
    index = 0

    def step() -> None:
        nonlocal index
        if index >= len(steps):
            window.shutdown()
            return
        mode, contrast, seed = steps[index]
        index += 1
        window.set_appearance(Settings(seed=seed, mode=mode, contrast=contrast))
        root.update_idletasks()
        root.update()
        for key in PAGES:
            window.show_page(key)
            root.update_idletasks()
            root.update()
        print(f"applied mode={mode} contrast={contrast} seed={seed} resolved={theme.MODE}")
        root.after(120, step)

    root.after(120, step)
    root.mainloop()
    print("theme switch smoke finished")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
