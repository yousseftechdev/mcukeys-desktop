"""Application entry point and main window."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tkinter as tk

from . import __app_name__, __version__
from .core.errors import CtapError, DeviceNotFound, DevicePermissionError
from .core.session import Session
from .core.transport import describe_device, enumerate_fido_devices, is_elevated
from .log import LogBus
from .settings import Settings, load_settings, save_settings
from .ui import dialogs, theme, widgets
from .ui.pages import (
    AboutPage,
    AppearancePage,
    ConfigurationPage,
    DevicePage,
    FirmwarePage,
    LogsPage,
    PasskeysPage,
    PinPage,
    SecurityPage,
)
from .ui.tasks import TaskRunner

NAV_ITEMS = [
    ("device", "Device"),
    ("passkeys", "Passkeys"),
    ("pin", "PIN"),
    ("configuration", "Configuration"),
    ("security", "Security"),
    ("firmware", "Firmware"),
    ("logs", "Logs"),
    ("appearance", "Appearance"),
    ("about", "About"),
]

PAGE_CLASSES = {
    "device": DevicePage,
    "passkeys": PasskeysPage,
    "pin": PinPage,
    "configuration": ConfigurationPage,
    "security": SecurityPage,
    "firmware": FirmwarePage,
    "logs": LogsPage,
    "appearance": AppearancePage,
    "about": AboutPage,
}

KEEPALIVE_TEXT = {
    1: "waiting for user presence",
    2: "waiting for user verification",
    3: "waiting for user presence",
}


def _enable_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MCUKeys.Desktop")
    except Exception:
        pass


def _relaunch_elevated(argv: list[str]) -> bool:
    """Ask Windows for an elevated copy of the application.  Returns True on success."""
    if os.name != "nt":
        return False
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return False
        if getattr(sys, "frozen", False):
            executable = sys.executable
            params = subprocess.list2cmdline([*argv[1:], "--elevated"])
            workdir = os.path.dirname(executable)
        else:
            executable = sys.executable
            pythonw = os.path.join(os.path.dirname(executable), "pythonw.exe")
            if os.path.exists(pythonw):
                executable = pythonw
            params = subprocess.list2cmdline(
                ["-m", "mcukeys", *argv[1:], "--elevated"]
            )
            workdir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        result = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", executable, params, workdir, 1
        )
        return int(result) > 32
    except Exception:
        return False


class MainWindow:
    def __init__(self, root: tk.Tk, settings: Settings | None = None) -> None:
        self.root = root
        self.settings = (settings or theme.CURRENT).normalized()
        self.elevated = is_elevated()
        self.log = LogBus()
        self.session = Session()
        self.tasks = TaskRunner(root, self.log)
        self.pages: dict[str, object] = {}
        self._current_key: str | None = None
        self._busy_depth = 0
        self._busy_text = ""
        self._connecting = False
        self._reconnect_attempts = 0
        self._reconnect_note = "Reconnect the key and press Scan."
        self._nav_buttons: dict[str, widgets.NavItem] = {}
        self._sidebar: tk.Frame | None = None
        self._main: tk.Frame | None = None
        self._icon = None
        self._pending_rebuild = False

        self._build_window()
        self._build_sidebar()
        self._build_main()
        self._build_pages()
        self.show_page("device")
        self._update_connection_ui()
        self.root.after(180, self._startup)

    # -- window ------------------------------------------------------------
    def _build_window(self) -> None:
        self.root.title(__app_name__)
        self.root.geometry("1180x780")
        self.root.minsize(1000, 660)
        self.root.configure(bg=theme.BG)
        self._refresh_icon()

    def _refresh_icon(self) -> None:
        try:
            icon = tk.PhotoImage(width=32, height=32)
            icon.put(theme.ACCENT, to=(0, 0, 32, 32))
            icon.put(theme.BG, to=(6, 6, 26, 26))
            icon.put(theme.ACCENT, to=(12, 12, 20, 20))
            self.root.iconphoto(True, icon)
            self._icon = icon
        except Exception:
            pass

    # -- sidebar -----------------------------------------------------------
    def _build_sidebar(self) -> None:
        sidebar = tk.Frame(self.root, bg=theme.SIDEBAR, width=236)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        self._sidebar = sidebar

        brand = tk.Frame(sidebar, bg=theme.SIDEBAR)
        brand.pack(fill="x", padx=20, pady=(22, 18))
        canvas = tk.Canvas(
            brand, width=34, height=34, bg=theme.SIDEBAR, highlightthickness=0, bd=0
        )
        canvas.pack(side="left")
        widgets.brand_mark(canvas, 34, theme.SIDEBAR)
        text = tk.Frame(brand, bg=theme.SIDEBAR)
        text.pack(side="left", padx=(11, 0))
        tk.Label(
            text,
            text="MCUKeys",
            bg=theme.SIDEBAR,
            fg=theme.TEXT,
            font=theme.FONT_MD_BOLD,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            text,
            text="Desktop",
            bg=theme.SIDEBAR,
            fg=theme.SUBTLE,
            font=theme.FONT_XS,
            anchor="w",
        ).pack(fill="x")

        card = widgets.Card(
            sidebar,
            bg=theme.CARD,
            canvas_bg=theme.SIDEBAR,
            padding=12,
        )
        card.pack(fill="x", padx=14, pady=(0, 18))
        inner = card.body
        self.device_dot = widgets.dot(inner, theme.SUBTLE, bg=theme.CARD)
        self.device_dot.pack(side="left", anchor="n", pady=(4, 0))
        info = tk.Frame(inner, bg=theme.CARD)
        info.pack(side="left", fill="x", expand=True, padx=(9, 0))
        self.device_name = tk.Label(
            info,
            text="No device",
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_SM_BOLD,
            anchor="w",
            justify="left",
            wraplength=140,
        )
        self.device_name.pack(fill="x")
        self.device_state = tk.Label(
            info,
            text="Waiting for a security key",
            bg=theme.CARD,
            fg=theme.SUBTLE,
            font=theme.FONT_XS,
            anchor="w",
            justify="left",
            wraplength=140,
        )
        self.device_state.pack(fill="x", pady=(2, 0))

        tk.Label(
            sidebar,
            text="MANAGE",
            bg=theme.SIDEBAR,
            fg=theme.SUBTLE,
            font=theme.FONT_XS_BOLD,
            anchor="w",
        ).pack(fill="x", padx=24, pady=(0, 6))

        nav = tk.Frame(sidebar, bg=theme.SIDEBAR)
        nav.pack(fill="x")
        for key, label in NAV_ITEMS:
            item = widgets.NavItem(
                nav,
                label,
                key,
                lambda key=key: self.show_page(key),
                bg=theme.SIDEBAR,
            )
            item.pack(fill="x", padx=12, pady=1)
            self._nav_buttons[key] = item

        bottom = tk.Frame(sidebar, bg=theme.SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=16, pady=14)
        self.admin_card = tk.Frame(bottom, bg=theme.SIDEBAR)
        self.admin_card.pack(fill="x", pady=(0, 8))
        self.admin_dot = widgets.dot(
            self.admin_card,
            theme.SUCCESS if self.elevated else theme.WARNING,
            size=8,
            bg=theme.SIDEBAR,
        )
        self.admin_dot.pack(side="left", pady=(2, 0))
        self.admin_label = tk.Label(
            self.admin_card,
            text="Administrator" if self.elevated else "Standard user",
            bg=theme.SIDEBAR,
            fg=theme.MUTED,
            font=theme.FONT_XS,
            anchor="w",
        )
        self.admin_label.pack(side="left", padx=(6, 0))
        if not self.elevated:
            widgets.button(
                bottom,
                "Restart as administrator",
                self._request_elevation,
                kind="tonal",
                padx=10,
                pady=6,
                font=theme.FONT_XS_BOLD,
                bg=theme.SIDEBAR,
            ).pack(fill="x", pady=(0, 8))
        tk.Label(
            bottom,
            text=f"Version {__version__}",
            bg=theme.SIDEBAR,
            fg=theme.SUBTLE,
            font=theme.FONT_XS,
            anchor="w",
        ).pack(fill="x")

    # -- main area ---------------------------------------------------------
    def _build_main(self) -> None:
        main = tk.Frame(self.root, bg=theme.BG)
        main.pack(side="left", fill="both", expand=True)
        self._main = main

        header = tk.Frame(main, bg=theme.BG, height=94)
        header.pack(fill="x")
        header.pack_propagate(False)
        header_inner = tk.Frame(header, bg=theme.BG)
        header_inner.pack(fill="both", expand=True, padx=28, pady=(18, 12))

        titles = tk.Frame(header_inner, bg=theme.BG)
        titles.pack(side="left", fill="both", expand=True)
        self.title_label = tk.Label(
            titles,
            text="Device",
            bg=theme.BG,
            fg=theme.TEXT,
            font=theme.FONT_DISPLAY,
            anchor="w",
        )
        self.title_label.pack(fill="x")
        self.subtitle_label = tk.Label(
            titles,
            text="",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
        )
        self.subtitle_label.pack(fill="x", pady=(2, 0))

        right = tk.Frame(header_inner, bg=theme.BG)
        right.pack(side="right", anchor="e")
        buttons = tk.Frame(right, bg=theme.BG)
        buttons.pack(side="right")
        self.action_button = widgets.button(
            buttons, "Scan", self.refresh, kind="primary"
        )
        self.action_button.pack(side="right")
        self.disconnect_button = widgets.button(
            buttons, "Disconnect", self.disconnect, kind="text"
        )
        widgets.IconButton(
            buttons,
            "brightness",
            self._toggle_mode,
            bg=theme.BG,
            tooltip="Switch light or dark appearance",
        ).pack(side="right", padx=(4, 10))

        self.busy_frame = tk.Frame(right, bg=theme.BG)
        self.spinner = widgets.Spinner(self.busy_frame, size=18, bg=theme.BG)
        self.spinner.pack(side="left")
        self.busy_label = tk.Label(
            self.busy_frame,
            text="",
            bg=theme.BG,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="e",
        )
        self.busy_label.pack(side="left", padx=(8, 14))

        tk.Frame(main, bg=theme.BORDER, height=1).pack(fill="x")

        if not self.elevated:
            self._build_banner(main)

        footer = tk.Frame(main, bg=theme.BG, height=32)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Frame(footer, bg=theme.BORDER, height=1).pack(fill="x")
        self.status_label = tk.Label(
            footer,
            text="Ready",
            bg=theme.BG,
            fg=theme.SUBTLE,
            font=theme.FONT_XS,
            anchor="w",
        )
        self.status_label.pack(side="left", padx=28, pady=(6, 0))
        self.counter_label = tk.Label(
            footer,
            text="",
            bg=theme.BG,
            fg=theme.SUBTLE,
            font=theme.FONT_XS,
            anchor="e",
        )
        self.counter_label.pack(side="right", padx=28, pady=(6, 0))

        self.content = tk.Frame(main, bg=theme.BG)
        self.content.pack(fill="both", expand=True)

    def _build_banner(self, parent: tk.Misc) -> None:
        banner = tk.Frame(parent, bg=theme.WARNING_DIM)
        banner.pack(fill="x")
        inner = tk.Frame(banner, bg=theme.WARNING_DIM)
        inner.pack(fill="x", padx=28, pady=8)
        tk.Label(
            inner,
            text="Windows hides the FIDO HID interface from standard processes. "
            "Restart MCUKeys Desktop as administrator to connect a security key.",
            bg=theme.WARNING_DIM,
            fg=theme.WARNING,
            font=theme.FONT_SM,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)
        widgets.button(
            inner,
            "Restart elevated",
            self._request_elevation,
            kind="secondary",
            padx=10,
            pady=4,
            font=theme.FONT_XS_BOLD,
        ).pack(side="right", padx=(12, 0))

    # -- pages -------------------------------------------------------------
    def _build_pages(self) -> None:
        for key, page_class in PAGE_CLASSES.items():
            page = page_class(self, self.content)
            page.build()
            self.pages[key] = page

    # -- appearance --------------------------------------------------------
    def set_appearance(self, settings: Settings) -> None:
        """Regenerate the Material 3 scheme and rebuild the window around it."""
        self.settings = theme.apply_settings(settings)
        save_settings(self.settings)
        theme.apply_theme(self.root)
        try:
            self.root.configure(bg=theme.BG)
        except tk.TclError:
            pass
        self._refresh_icon()
        if self._main is None:
            return
        if not self._pending_rebuild:
            self._pending_rebuild = True
            self.root.after_idle(self._rebuild_ui)

    def _toggle_mode(self) -> None:
        mode = "light" if theme.MODE == "dark" else "dark"
        self.set_appearance(
            Settings(
                seed=self.settings.seed,
                mode=mode,
                contrast=self.settings.contrast,
            )
        )

    def _rebuild_ui(self) -> None:
        self._pending_rebuild = False
        key = self._current_key or "device"
        try:
            status = self.status_label.cget("text")
        except tk.TclError:
            status = "Ready"
        for page in self.pages.values():
            try:
                page.on_hide()
            except Exception:
                pass
        self.pages.clear()
        self._nav_buttons.clear()
        for frame in (self._main, self._sidebar):
            if frame is not None:
                try:
                    frame.destroy()
                except tk.TclError:
                    pass
        self._main = None
        self._sidebar = None
        self._current_key = None
        self._build_sidebar()
        self._build_main()
        self._build_pages()
        self.show_page(key if key in self.pages else "device")
        self._update_connection_ui()
        self.status_label.configure(text=status)
        if self._busy_depth:
            self.busy_label.configure(text=self._busy_text)
            self.spinner.start()
            self.busy_frame.pack(side="right", padx=(0, 4))

    def show_page(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        current = self.pages.get(self._current_key) if self._current_key else None
        if current is not None and current is not page:
            current.frame.pack_forget()
            current.on_hide()
        page.frame.pack(fill="both", expand=True)
        self._current_key = key
        self.title_label.configure(text=page.title)
        self.subtitle_label.configure(text=page.subtitle)
        for nav_key, item in self._nav_buttons.items():
            item.set_active(nav_key == key)
        page.on_show()

    def invalidate_all(self) -> None:
        for page in self.pages.values():
            page.invalidate()
        current = self.pages.get(self._current_key) if self._current_key else None
        if current is not None:
            current.render()

    # -- background work ---------------------------------------------------
    def run(self, job, on_done=None, on_error=None, busy: str | None = None) -> None:
        if busy:
            self.begin_busy(busy)

        def done(value) -> None:
            if busy:
                self.end_busy()
            if on_done:
                on_done(value)

        def failed(exc: BaseException) -> None:
            if busy:
                self.end_busy()
            if on_error:
                on_error(exc)
            else:
                self.report_error(exc)

        self.tasks.submit(job, done, failed)

    def begin_busy(self, text: str) -> None:
        self._busy_depth += 1
        self._busy_text = text
        self.busy_label.configure(text=text)
        self.spinner.start()
        if not self.busy_frame.winfo_manager():
            self.busy_frame.pack(side="right", padx=(0, 4))

    def end_busy(self) -> None:
        self._busy_depth = max(0, self._busy_depth - 1)
        if self._busy_depth == 0:
            self.spinner.stop()
            self.busy_frame.pack_forget()

    def set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    def report_error(self, exc: BaseException) -> None:
        self.log.add("error", f"{type(exc).__name__}: {exc}")
        if isinstance(exc, DevicePermissionError):
            dialogs.alert(
                self.root,
                "Administrator required",
                "Windows blocked access to the FIDO HID interface. Close MCUKeys "
                "Desktop and run it as administrator.",
                kind="warning",
            )
            return
        if isinstance(exc, DeviceNotFound):
            dialogs.alert(
                self.root,
                "No security key found",
                "No compatible security key was detected. Check the USB connection "
                "and make sure the key exposes a FIDO HID interface.",
                kind="warning",
            )
            return
        if isinstance(exc, CtapError):
            dialogs.alert(
                self.root,
                exc.name.replace("_", " ").title(),
                str(exc),
                kind="error",
            )
            return
        dialogs.alert(self.root, "Operation failed", str(exc), kind="error")

    # -- connection --------------------------------------------------------
    def _startup(self) -> None:
        self.log.add("info", f"{__app_name__} {__version__} started")
        if not self.elevated:
            self.log.add(
                "warning",
                "Running without administrator rights; the FIDO HID interface may be hidden.",
            )
        self.connect(silent=True)

    def connect(self, *, silent: bool = False) -> None:
        if self._connecting:
            return
        self._connecting = True

        def job():
            devices = enumerate_fido_devices()
            if not devices:
                raise DeviceNotFound("no FIDO HID interface is present")
            descriptor = describe_device(devices[0])
            return Session().connect(
                descriptor,
                log=self.log.add,
                on_keepalive=self._on_keepalive,
            )

        def done(session: Session) -> None:
            self._connecting = False
            previous = self.session
            self.session = session
            if previous.connected:
                previous.disconnect()
            self._reconnect_attempts = 0
            self.log.add(
                "info",
                f"Connected to {session.product} "
                f"({session.serial or 'no serial'}, firmware {session.firmware_text})",
            )
            self._update_connection_ui()
            self.invalidate_all()
            self.set_status(f"Connected to {session.product}.")

        def failed(exc: BaseException) -> None:
            self._connecting = False
            self._update_connection_ui()
            if silent:
                self.log.add("warning", f"Device scan failed: {exc}")
                self.set_status("No security key detected. Press Scan to try again.")
            else:
                self.report_error(exc)

        self.run(job, done, failed, busy="Scanning for security keys…")

    def refresh(self) -> None:
        if not self.session.connected:
            self.connect()
            return
        session = self.session

        def job():
            session.refresh()
            return session

        def done(_result) -> None:
            self._update_connection_ui()
            self.invalidate_all()
            self.set_status("Device information refreshed.")

        self.run(job, done, self.report_error, busy="Refreshing device…")

    def disconnect(self) -> None:
        try:
            self.session.disconnect()
        finally:
            self._update_connection_ui()
            self.invalidate_all()
            self.set_status("Disconnected.")

    def after_reset(self) -> None:
        self.invalidate_all()
        self._reconnect_attempts = 0
        self._reconnect_note = "Factory reset complete. Reconnect the key and press Scan."
        self.root.after(2000, self._try_reconnect)

    def _try_reconnect(self) -> None:
        if self.session.connected:
            return
        if self._reconnect_attempts >= 6:
            self.set_status(self._reconnect_note)
            return
        self._reconnect_attempts += 1
        self.connect(silent=True)
        self.root.after(2500, self._try_reconnect)

    def _on_keepalive(self, status: int) -> None:
        text = KEEPALIVE_TEXT.get(status, f"status {status}")
        self.log.add("debug", f"Keepalive: {text}")
        self.session.keepalive_status = status

    def _update_connection_ui(self) -> None:
        connected = self.session.connected
        if connected:
            self.device_name.configure(text=self.session.product)
            self.device_state.configure(
                text=f"Connected · {self.session.serial or 'no serial'}"
            )
            self._paint_dot(self.device_dot, theme.SUCCESS)
            self.action_button.configure(text="Refresh")
            if not self.disconnect_button.winfo_manager():
                self.disconnect_button.pack(side="right", padx=(0, 6))
        else:
            self.device_name.configure(text="No device")
            self.device_state.configure(text="Waiting for a security key")
            self._paint_dot(self.device_dot, theme.SUBTLE)
            self.action_button.configure(text="Scan")
            if self.disconnect_button.winfo_manager():
                self.disconnect_button.pack_forget()

    @staticmethod
    def _paint_dot(canvas: tk.Canvas, color: str) -> None:
        widgets.paint_dot(canvas, color, 9, theme.CARD)

    # -- elevation ---------------------------------------------------------
    def _request_elevation(self) -> None:
        if self.elevated:
            return
        if _relaunch_elevated(list(sys.argv)):
            self.set_status("Restarting with administrator rights…")
            self.root.after(200, self.shutdown)
        else:
            dialogs.alert(
                self.root,
                "Could not restart",
                "Windows did not start the elevated copy. Right-click the application "
                "and choose “Run as administrator”.",
                kind="warning",
            )

    def shutdown(self) -> None:
        self.log.add("info", "Shutting down.")
        try:
            self.session.disconnect()
        except Exception:
            pass
        self.tasks.stop()
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    _enable_dpi_awareness()
    if os.name == "nt" and not is_elevated() and "--no-elevate" not in argv:
        if _relaunch_elevated(argv):
            return 0
    root = tk.Tk()
    settings = load_settings()
    theme.apply_settings(settings)
    theme.apply_theme(root)
    app = MainWindow(root, settings)
    root.protocol("WM_DELETE_WINDOW", app.shutdown)
    try:
        root.mainloop()
    finally:
        try:
            app.tasks.stop()
        except Exception:
            pass
    return 0
