"""Development aid: capture screenshots of pages in light and dark mode."""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import tkinter as tk  # noqa: E402

from PIL import ImageGrab  # noqa: E402

from mcukeys.app import MainWindow, _enable_dpi_awareness  # noqa: E402
from mcukeys.settings import Settings  # noqa: E402
from mcukeys.ui import theme  # noqa: E402

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots").resolve()
OUT.mkdir(parents=True, exist_ok=True)


def main() -> int:
    _enable_dpi_awareness()
    root = tk.Tk()
    theme.apply_theme(root)
    window = MainWindow(root, Settings(seed="#6750A4", mode="dark"))
    root.geometry("1180x780+40+40")
    root.lift()
    root.update()
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass

    plan = [
        ("dark", "standard", "device"),
        ("dark", "standard", "appearance"),
        ("light", "standard", "device"),
        ("light", "standard", "appearance"),
        ("light", "standard", "passkeys"),
        ("light", "standard", "configuration"),
        ("high", "high", "appearance"),
    ]
    index = 0

    def capture() -> None:
        nonlocal index
        if index >= len(plan):
            window.shutdown()
            return
        mode, contrast, page = plan[index]
        index += 1
        window.set_appearance(
            Settings(seed="#6750A4", mode=mode, contrast=contrast)
        )
        window.show_page(page)
        root.update_idletasks()
        root.update()
        root.after(450, lambda: grab(mode, contrast, page))

    def grab(mode: str, contrast: str, page: str) -> None:
        root.update_idletasks()
        x = root.winfo_rootx()
        y = root.winfo_rooty()
        width = root.winfo_width()
        height = root.winfo_height()
        image = ImageGrab.grab(bbox=(x, y, x + width, y + height))
        target = OUT / f"{mode}-{contrast}-{page}.png"
        image.save(target)
        print(f"saved {target} ({width}x{height})")
        root.after(120, capture)

    root.after(900, capture)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
