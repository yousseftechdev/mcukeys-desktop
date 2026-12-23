"""Firmware update page: download, verify and flash pico-fido firmware."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, ttk

from ...core import firmware
from ...core.firmware import TARGETS, TARGET_OPTIONS
from .. import dialogs, theme, widgets
from .base import Page

CHANNEL_OPTIONS = [("Stable", "stable"), ("Nightly", "nightly")]
SOURCE_OPTIONS = [("GitHub release", "release"), ("Local file", "local")]


class FirmwarePage(Page):
    name = "firmware"
    title = "Firmware"
    subtitle = "Download, verify and flash pico-fido firmware"

    def build(self) -> None:
        self.target_id = "rp2040"
        self.channel = "stable"
        self.source = "release"
        self.local_path = ""
        self.selected_drive = ""
        self.selected_port = ""

        self._releases: list[firmware.ReleaseInfo] | None = None
        self._release_error = ""
        self._prepared: firmware.FirmwareImage | None = None
        self._prepared_message = ""
        self._prepared_kind = "info"
        self._flash_message = ""
        self._flash_kind = "info"

        self._busy_job: str | None = None
        self._progress_value = 0.0
        self._progress_text = ""
        self._progress_lock = threading.Lock()
        self._poll_after: str | None = None
        self._detect_after: str | None = None

        self._drives: list[firmware.Uf2Drive] = []
        self._matched_drives: list[firmware.Uf2Drive] = []
        self._ports: list[firmware.SerialPortInfo] = []
        self._port_map: dict[str, firmware.SerialPortInfo] = {}
        self._detected_sig: tuple | None = None

        self.progress_bar: widgets.ProgressBar | None = None
        self.progress_label: tk.Label | None = None
        self._local_entry_var: tk.StringVar | None = None
        self._prepared_box: tk.Frame | None = None
        self._prepared_status_label: tk.Label | None = None
        self._source_status_label: tk.Label | None = None
        self._port_combo: ttk.Combobox | None = None
        self._drive_combo: ttk.Combobox | None = None

    # -- lifecycle ---------------------------------------------------------
    def on_show(self) -> None:
        self.render()
        self._dirty = False
        self.scroll.scroll_to_top()
        self._cancel_detect()
        self._schedule_detect()

    def on_hide(self) -> None:
        self._cancel_detect()

    # -- device detection --------------------------------------------------
    def _probe_devices(self):
        target = TARGETS[self.target_id]
        if target.kind == "rp":
            return firmware.find_uf2_drives(), []
        return [], firmware.list_serial_ports()

    def _signature(self, drives, ports) -> tuple:
        target = TARGETS[self.target_id]
        if target.kind == "rp":
            return (
                "rp",
                self.target_id,
                tuple((str(item.path), item.family_id, item.board_id, item.model) for item in drives),
            )
        return (
            "esp",
            self.target_id,
            tuple((item.device, item.vid, item.pid, item.description) for item in ports),
        )

    def _apply_devices(self, drives, ports) -> None:
        target = TARGETS[self.target_id]
        self._drives = list(drives)
        self._ports = list(ports)
        self._matched_drives = []
        self._port_map = {}
        if target.kind == "rp":
            self._matched_drives = [
                drive
                for drive in self._drives
                if firmware.drive_matches_target(drive, self.target_id)
            ]
            valid = {str(drive.path): drive for drive in self._matched_drives}
            if self.selected_drive not in valid:
                self.selected_drive = str(self._matched_drives[0].path) if self._matched_drives else ""
        else:
            self._port_map = {port.device: port for port in self._ports}
            if self.selected_port not in self._port_map:
                self.selected_port = self._ports[0].device if self._ports else ""

    def _schedule_detect(self) -> None:
        self._cancel_detect()
        try:
            self._detect_after = self.app.root.after(1500, self._detect_tick)
        except tk.TclError:
            self._detect_after = None

    def _cancel_detect(self) -> None:
        if self._detect_after is not None:
            try:
                self.app.root.after_cancel(self._detect_after)
            except (tk.TclError, ValueError):
                pass
            self._detect_after = None

    def _detect_tick(self) -> None:
        self._detect_after = None
        if getattr(self.app, "_current_key", None) != "firmware":
            return
        if self._busy_job is None:
            try:
                drives, ports = self._probe_devices()
                if self._signature(drives, ports) != self._detected_sig:
                    self.render()
            except Exception:
                pass
        self._schedule_detect()

    # -- rendering ---------------------------------------------------------
    def render(self) -> None:
        self.clear()
        self.progress_bar = None
        self.progress_label = None
        self._local_entry_var = None
        self._prepared_box = None
        self._prepared_status_label = None
        self._source_status_label = None
        self._port_combo = None
        self._drive_combo = None

        target = TARGETS[self.target_id]
        drives, ports = self._probe_devices()
        self._apply_devices(drives, ports)
        self._detected_sig = self._signature(drives, ports)

        self._render_hero()
        source_card = self._render_target_card(target)
        prepared_card = self._render_source_card(target)
        self._render_flash_card(target)
        if self._busy_job in ("releases", "prepare"):
            self._build_progress(source_card.body)
        if self._busy_job == "flash":
            self._build_progress(prepared_card.body)

    def _render_hero(self) -> None:
        session = self.app.session
        hero = widgets.Card(self.container, padding=22)
        hero.pack(fill="x", pady=(0, 14))
        top = tk.Frame(hero.body, bg=theme.CARD)
        top.pack(fill="x")
        text = tk.Frame(top, bg=theme.CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(
            text,
            text="Firmware update",
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_HEADLINE,
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            text,
            text=(
                "Install official pico-fido firmware using the built-in USB "
                "bootloaders. RP2040/RP2350 keys boot into a UF2 drive; "
                "ESP32-S2/S3 keys boot into a ROM serial downloader."
            ),
            bg=theme.CARD,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
            justify="left",
            wraplength=640,
        ).pack(fill="x", pady=(4, 0))
        if session.connected:
            widgets.Pill(
                top, f"FIDO {session.firmware_text}", bg=theme.ACCENT_DIM, fg=theme.ON_ACCENT_DIM
            ).pack(side="right", anchor="n", padx=(16, 0))
        else:
            widgets.Pill(top, "No FIDO device", bg=theme.PANEL, fg=theme.MUTED).pack(
                side="right", anchor="n", padx=(16, 0)
            )

        grid = widgets.KeyValueGrid(hero.body, bg=theme.CARD)
        grid.pack(fill="x", pady=(16, 0))
        if session.connected:
            serial = session.serial or "no serial"
            grid.add(
                "Connected key",
                f"{session.product} · serial {serial} · firmware {session.firmware_text}",
            )
        else:
            grid.add(
                "Connected key",
                "None — normal while the key is in bootloader mode.",
            )
        grid.add(
            "Auto reboot",
            "Not available over USB HID; enter BOOTSEL/download mode manually.",
            color=theme.WARNING,
        )
        grid.add(
            "Scope",
            "Official polhenarejos/pico-fido releases or a local firmware file. "
            "Backup and restore are not included in this version.",
        )

    def _render_target_card(self, target: firmware.FirmwareTarget) -> widgets.Card:
        card = widgets.Card(
            self.container,
            title="1 · Hardware target",
            subtitle="Choose the microcontroller inside your security key. The page refreshes bootloader detection automatically.",
            padding=20,
        )
        card.pack(fill="x", pady=(0, 14))

        busy = self._busy_job is not None
        segmented = widgets.Segmented(
            card.body, TARGET_OPTIONS, self.target_id, self._set_target, bg=theme.CARD
        )
        segmented.pack(anchor="w", pady=(0, 12))

        steps = tk.Frame(card.body, bg=theme.CARD)
        steps.pack(fill="x", pady=(0, 10))
        tk.Label(
            steps,
            text="Enter bootloader mode manually",
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_BOLD,
            anchor="w",
        ).pack(fill="x")
        for index, step in enumerate(target.boot_steps, start=1):
            tk.Label(
                steps,
                text=f"{index}. {step}",
                bg=theme.CARD,
                fg=theme.MUTED,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
            ).pack(fill="x", pady=(2, 0))

        if target.kind == "rp":
            self._render_rp_detection(card.body, target)
        else:
            self._render_esp_detection(card.body, target)
        return card

    def _render_rp_detection(self, parent: tk.Misc, target: firmware.FirmwareTarget) -> None:
        row = tk.Frame(parent, bg=theme.CARD)
        row.pack(fill="x", pady=(4, 0))
        info = tk.Frame(row, bg=theme.CARD)
        info.pack(side="left", fill="x", expand=True)
        if self._matched_drives:
            drive = next(
                (d for d in self._matched_drives if str(d.path) == self.selected_drive),
                self._matched_drives[0],
            )
            tk.Label(
                info,
                text=f"Bootloader drive ready: {drive.label} · {drive.description}",
                bg=theme.CARD,
                fg=theme.SUCCESS,
                font=theme.FONT_SM_BOLD,
                anchor="w",
                justify="left",
            ).pack(fill="x")
            if len(self._matched_drives) > 1:
                labels = {
                    f"{item.label} — {item.description}": str(item.path)
                    for item in self._matched_drives
                }
                selected = next(
                    (label for label, path in labels.items() if path == self.selected_drive),
                    next(iter(labels)),
                )
                var = tk.StringVar(value=selected)
                combo = ttk.Combobox(
                    info,
                    textvariable=var,
                    values=list(labels),
                    state="readonly",
                    style="Dark.TCombobox",
                )
                combo.pack(fill="x", pady=(6, 0))

                def picked(_event=None) -> None:
                    self.selected_drive = labels.get(var.get(), self.selected_drive)

                combo.bind("<<ComboboxSelected>>", picked)
                self._drive_combo = combo
        else:
            tk.Label(
                info,
                text=(
                    f"No {target.label} bootloader drive found. "
                    "Looking for a removable drive containing INFO_UF2.TXT."
                ),
                bg=theme.CARD,
                fg=theme.WARNING,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
                wraplength=640,
            ).pack(fill="x")
        widgets.button(row, "Refresh", self._refresh_clicked, kind="ghost", padx=10, pady=4).pack(
            side="right", anchor="n", padx=(12, 0)
        )

    def _render_esp_detection(self, parent: tk.Misc, target: firmware.FirmwareTarget) -> None:
        row = tk.Frame(parent, bg=theme.CARD)
        row.pack(fill="x", pady=(4, 0))
        ok, hint = firmware.flash_dependency_status()
        info = tk.Frame(row, bg=theme.CARD)
        info.pack(side="left", fill="x", expand=True)
        if not ok:
            tk.Label(
                info,
                text=hint,
                bg=theme.CARD,
                fg=theme.WARNING,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
                wraplength=640,
            ).pack(fill="x", pady=(0, 6))
        if self._ports:
            labels = {
                port.label: port.device
                for port in self._ports
            }
            selected = next(
                (label for label, device in labels.items() if device == self.selected_port),
                next(iter(labels)),
            )
            var = tk.StringVar(value=selected)
            port_row = tk.Frame(info, bg=theme.CARD)
            port_row.pack(fill="x")
            tk.Label(
                port_row,
                text="Serial port",
                bg=theme.CARD,
                fg=theme.TEXT,
                font=theme.FONT_SM_BOLD,
                anchor="w",
            ).pack(side="left", padx=(0, 10))
            combo = ttk.Combobox(
                port_row,
                textvariable=var,
                values=list(labels),
                state="readonly",
                style="Dark.TCombobox",
            )
            combo.pack(side="left", fill="x", expand=True)

            def picked(_event=None) -> None:
                self.selected_port = labels.get(var.get(), self.selected_port)

            combo.bind("<<ComboboxSelected>>", picked)
            self._port_combo = combo
            if not ok:
                tk.Label(
                    info,
                    text="Downloading and validating firmware still works without esptool; only flashing is disabled.",
                    bg=theme.CARD,
                    fg=theme.MUTED,
                    font=theme.FONT_XS,
                    anchor="w",
                    justify="left",
                ).pack(fill="x", pady=(4, 0))
        else:
            tk.Label(
                info,
                text=(
                    "No serial ports detected. Put the key into download mode "
                    "and refresh; the ROM loader normally appears as USB VID 303A."
                ),
                bg=theme.CARD,
                fg=theme.WARNING,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
                wraplength=640,
            ).pack(fill="x")
        widgets.button(row, "Refresh", self._refresh_clicked, kind="ghost", padx=10, pady=4).pack(
            side="right", anchor="n", padx=(12, 0)
        )

    def _render_source_card(self, target: firmware.FirmwareTarget) -> widgets.Card:
        card = widgets.Card(
            self.container,
            title="2 · Firmware source",
            subtitle="Pick the official GitHub release or validate a firmware file you already downloaded.",
            padding=20,
        )
        card.pack(fill="x", pady=(0, 14))
        busy = self._busy_job is not None

        widgets.Segmented(
            card.body, SOURCE_OPTIONS, self.source, self._set_source, bg=theme.CARD
        ).pack(anchor="w", pady=(0, 12))

        if self.source == "release":
            row = tk.Frame(card.body, bg=theme.CARD)
            row.pack(fill="x")
            tk.Label(
                row,
                text="Release channel",
                bg=theme.CARD,
                fg=theme.TEXT,
                font=theme.FONT_BOLD,
                anchor="w",
            ).pack(side="left", padx=(0, 12))
            channel = widgets.Segmented(
                row, CHANNEL_OPTIONS, self.channel, self._set_channel, bg=theme.CARD
            )
            channel.pack(side="left")
            tk.Label(
                card.body,
                text="Stable uses the newest tagged release; Nightly uses nightly-main.",
                bg=theme.CARD,
                fg=theme.MUTED,
                font=theme.FONT_XS,
                anchor="w",
            ).pack(fill="x", pady=(4, 10))

            status_text, status_color = self._release_status(target)
            status = tk.Label(
                card.body,
                text=status_text,
                bg=theme.CARD,
                fg=status_color,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
                wraplength=720,
            )
            status.pack(fill="x", pady=(0, 10))
            self._source_status_label = status

            buttons = tk.Frame(card.body, bg=theme.CARD)
            buttons.pack(fill="x")
            check = widgets.button(
                buttons, "Check releases", self._check_releases, kind="tonal"
            )
            check.pack(side="left")
            download = widgets.button(
                buttons, "Download & verify", self._download_and_verify, kind="primary"
            )
            download.pack(side="left", padx=(8, 0))
            if busy:
                check.configure(state="disabled")
                download.configure(state="disabled")
        else:
            row = tk.Frame(card.body, bg=theme.CARD)
            row.pack(fill="x")
            var = tk.StringVar(value=self.local_path)
            self._local_entry_var = var
            entry = tk.Entry(
                row,
                textvariable=var,
                bg=theme.FIELD,
                fg=theme.TEXT,
                insertbackground=theme.TEXT,
                relief="flat",
                bd=0,
                highlightthickness=1,
                highlightbackground=theme.OUTLINE_VARIANT,
                highlightcolor=theme.ACCENT,
                font=theme.FONT_SM,
            )
            entry.pack(side="left", fill="x", expand=True, ipady=7, ipadx=6)
            if busy:
                entry.configure(state="disabled")
            entry.bind("<KeyRelease>", lambda _event: self._local_path_changed(var.get()))
            entry.bind("<Return>", lambda _event: self._validate_local())
            browse = widgets.button(
                row,
                "Browse…",
                self._browse,
                kind="tonal",
                padx=12,
                pady=5,
            )
            browse.pack(side="left", padx=(8, 0))
            validate = widgets.button(
                row,
                "Validate file",
                self._validate_local,
                kind="primary",
                padx=12,
                pady=5,
            )
            validate.pack(side="left", padx=(8, 0))
            if busy:
                browse.configure(state="disabled")
                validate.configure(state="disabled")
            tk.Label(
                card.body,
                text=(
                    f"Expected file type for {target.label}: {target.extension}. "
                    "The file header, target family/chip and size are checked before flashing."
                ),
                bg=theme.CARD,
                fg=theme.MUTED,
                font=theme.FONT_XS,
                anchor="w",
                justify="left",
                wraplength=720,
            ).pack(fill="x", pady=(6, 0))

        if self._prepared is not None:
            box = tk.Frame(card.body, bg=theme.PANEL)
            box.pack(fill="x", pady=(14, 0))
            inner = tk.Frame(box, bg=theme.PANEL)
            inner.pack(fill="x", padx=12, pady=10)
            tk.Label(
                inner,
                text="Firmware ready",
                bg=theme.PANEL,
                fg=theme.SUCCESS,
                font=theme.FONT_XS_BOLD,
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                inner,
                text=firmware.describe_prepared(self._prepared),
                bg=theme.PANEL,
                fg=theme.TEXT,
                font=theme.FONT_BOLD,
                anchor="w",
                justify="left",
                wraplength=700,
            ).pack(fill="x", pady=(2, 0))
            tk.Label(
                inner,
                text=self._prepared.detail,
                bg=theme.PANEL,
                fg=theme.MUTED,
                font=theme.FONT_XS,
                anchor="w",
                justify="left",
                wraplength=700,
            ).pack(fill="x", pady=(2, 0))
            self._prepared_box = box

        if self._prepared_message:
            color = {
                "error": theme.DANGER,
                "warning": theme.WARNING,
                "success": theme.SUCCESS,
            }.get(self._prepared_kind, theme.MUTED)
            label = tk.Label(
                card.body,
                text=self._prepared_message,
                bg=theme.CARD,
                fg=color,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
                wraplength=720,
            )
            label.pack(fill="x", pady=(12, 0))
            self._prepared_status_label = label
        return card

    def _render_flash_card(self, target: firmware.FirmwareTarget) -> None:
        card = widgets.Card(
            self.container,
            title="3 · Flash",
            subtitle="Writing starts only after an explicit confirmation.",
            padding=20,
        )
        card.pack(fill="x")
        busy = self._busy_job is not None
        ok, _hint = firmware.flash_dependency_status()

        grid = widgets.KeyValueGrid(card.body, bg=theme.CARD)
        grid.pack(fill="x")
        grid.add("Target", target.label)
        if self._prepared is not None:
            grid.add("Firmware", firmware.describe_prepared(self._prepared))
        else:
            grid.add("Firmware", "No firmware prepared.", color=theme.MUTED)
        if target.kind == "rp":
            if self._matched_drives and self.selected_drive:
                grid.add(
                    "Bootloader",
                    f"UF2 drive {self.selected_drive}",
                    color=theme.SUCCESS,
                )
            else:
                grid.add(
                    "Bootloader",
                    "Waiting for a matching UF2 bootloader drive.",
                    color=theme.WARNING,
                )
        else:
            if self._selected_port_info() is not None:
                grid.add(
                    "Bootloader",
                    f"Serial port {self.selected_port}",
                    color=theme.SUCCESS,
                )
            else:
                grid.add(
                    "Bootloader",
                    "Waiting for a serial port.",
                    color=theme.WARNING,
                )

        tk.Label(
            card.body,
            text=(
                "Flashing replaces the firmware on the key. Do not unplug the key "
                "or close MCUKeys Desktop while the write is in progress."
            ),
            bg=theme.CARD,
            fg=theme.WARNING,
            font=theme.FONT_SM,
            anchor="w",
            justify="left",
            wraplength=720,
        ).pack(fill="x", pady=(12, 0))

        boot_ready = (
            bool(self._matched_drives and self.selected_drive)
            if target.kind == "rp"
            else (ok and self._selected_port_info() is not None)
        )
        can_flash = self._prepared is not None and not busy and boot_ready

        row = tk.Frame(card.body, bg=theme.CARD)
        row.pack(fill="x", pady=(14, 0))
        flash_button = widgets.button(row, "Flash firmware", self._flash, kind="primary")
        flash_button.pack(side="left")
        if not can_flash:
            flash_button.configure(state="disabled")
        widgets.button(row, "Scan for key", lambda: self.app.connect(), kind="tonal").pack(
            side="left", padx=(8, 0)
        )
        widgets.button(row, "Refresh status", self._refresh_clicked, kind="ghost").pack(
            side="left", padx=(8, 0)
        )

        if self._flash_message:
            color = {
                "error": theme.DANGER,
                "success": theme.SUCCESS,
                "warning": theme.WARNING,
            }.get(self._flash_kind, theme.MUTED)
            tk.Label(
                card.body,
                text=self._flash_message,
                bg=theme.CARD,
                fg=color,
                font=theme.FONT_SM,
                anchor="w",
                justify="left",
                wraplength=720,
            ).pack(fill="x", pady=(12, 0))

    def _build_progress(self, parent: tk.Misc) -> None:
        with self._progress_lock:
            value = self._progress_value
            text = self._progress_text
        if self._busy_job != "releases":
            bar = widgets.ProgressBar(parent, value=value, bg=theme.CARD)
            bar.pack(fill="x", pady=(14, 6))
            self.progress_bar = bar
        label = tk.Label(
            parent,
            text=text,
            bg=theme.CARD,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
            justify="left",
            wraplength=720,
        )
        label.pack(fill="x", pady=(8 if self._busy_job == "releases" else 0, 0))
        self.progress_label = label

    # -- helpers -----------------------------------------------------------
    def _selected_port_info(self) -> firmware.SerialPortInfo | None:
        if not self.selected_port:
            return None
        return self._port_map.get(self.selected_port)

    def _release_status(self, target: firmware.FirmwareTarget) -> tuple[str, str]:
        if self._busy_job == "releases":
            return "Checking GitHub releases…", theme.MUTED
        if self._releases is not None:
            try:
                release = firmware.select_release(self._releases, self.channel)
            except firmware.FirmwareError as exc:
                return str(exc), theme.WARNING
            asset = firmware.match_asset(release, target.id)
            if asset is None:
                return f"{release.tag} has no firmware file for {target.label}.", theme.WARNING
            return (
                f"{release.tag} · {release.name} — {asset.name} "
                f"({firmware.format_size(asset.size)})",
                theme.TEXT,
            )
        if self._release_error:
            return self._release_error, theme.DANGER
        return (
            "Releases not loaded yet. Press Check releases or Download & verify.",
            theme.MUTED,
        )

    # -- progress reporting ------------------------------------------------
    def _report_progress(self, value: float, text: str) -> None:
        with self._progress_lock:
            self._progress_value = max(0.0, min(1.0, float(value)))
            self._progress_text = str(text)

    def _schedule_progress_poll(self) -> None:
        self._stop_progress_poll()
        self._poll_progress()

    def _stop_progress_poll(self) -> None:
        if self._poll_after is not None:
            try:
                self.app.root.after_cancel(self._poll_after)
            except (tk.TclError, ValueError):
                pass
            self._poll_after = None

    def _poll_progress(self) -> None:
        self._poll_after = None
        if not self._busy_job:
            return
        with self._progress_lock:
            value = self._progress_value
            text = self._progress_text
        bar = self.progress_bar
        label = self.progress_label
        try:
            if bar is not None and bar.winfo_exists():
                bar.set(value)
            if label is not None and label.winfo_exists():
                label.configure(text=text)
        except tk.TclError:
            pass
        try:
            self._poll_after = self.app.root.after(100, self._poll_progress)
        except tk.TclError:
            self._poll_after = None

    # -- job plumbing ------------------------------------------------------
    def _start_job(self, kind: str, job, on_done, on_fail) -> None:
        if self._busy_job is not None:
            return
        self._busy_job = kind
        defaults = {
            "releases": "Checking GitHub releases…",
            "prepare": "Preparing firmware…",
            "flash": "Starting flash…",
        }
        self._report_progress(0.0, defaults.get(kind, "Working…"))
        self.render()
        self._schedule_progress_poll()

        def done(result) -> None:
            if self._busy_job != kind:
                return
            self._stop_progress_poll()
            self._busy_job = None
            try:
                on_done(result)
            except Exception as exc:  # noqa: BLE001 - shown in the page
                on_fail(exc)
            self.render()

        def failed(exc: BaseException) -> None:
            if self._busy_job != kind:
                return
            self._stop_progress_poll()
            self._busy_job = None
            on_fail(exc)
            self.render()

        self.app.tasks.submit(job, done, failed)

    # -- actions -----------------------------------------------------------
    def _refresh_clicked(self) -> None:
        self.render()

    def _set_target(self, target_id: str) -> None:
        if target_id not in TARGETS or self._busy_job is not None:
            return
        if target_id == self.target_id:
            return
        self.target_id = target_id
        self._prepared = None
        self._prepared_message = ""
        self._prepared_kind = "info"
        self._flash_message = ""
        self.selected_drive = ""
        self.selected_port = ""
        self.render()

    def _set_channel(self, channel: str) -> None:
        if self._busy_job is not None or channel == self.channel:
            return
        self.channel = channel
        self._prepared = None
        self._prepared_message = ""
        self._prepared_kind = "info"
        self._release_error = ""
        self.render()

    def _set_source(self, source: str) -> None:
        if self._busy_job is not None or source == self.source:
            return
        self.source = source
        self._prepared = None
        self._prepared_message = ""
        self._prepared_kind = "info"
        self.render()

    def _local_path_changed(self, value: str) -> None:
        self.local_path = value.strip()
        if self._prepared is not None or self._prepared_message:
            self._prepared = None
            self._prepared_message = ""
            if self._prepared_box is not None:
                try:
                    self._prepared_box.destroy()
                except tk.TclError:
                    pass
                self._prepared_box = None
            if self._prepared_status_label is not None:
                try:
                    self._prepared_status_label.configure(text="")
                except tk.TclError:
                    pass

    def _browse(self) -> None:
        if self._busy_job is not None:
            return
        target = TARGETS[self.target_id]
        path = filedialog.askopenfilename(
            parent=self.app.root,
            title=f"Select {target.label} firmware",
            filetypes=[
                (f"{target.label} firmware (*{target.extension})", f"*{target.extension}"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        self.local_path = path
        self._prepared = None
        self._prepared_message = ""
        self._prepared_kind = "info"
        self.render()

    def _validate_local(self) -> None:
        if self._busy_job is not None:
            return
        path = (
            self._local_entry_var.get().strip()
            if self._local_entry_var is not None
            else self.local_path.strip()
        )
        self.local_path = path
        if not path:
            self._prepared = None
            self._prepared_message = "Choose a firmware file first."
            self._prepared_kind = "warning"
            self.render()
            return
        target_id = self.target_id

        def job():
            self._report_progress(0.4, "Validating firmware file…")
            image = firmware.validate_firmware(path, target_id)
            self._report_progress(1.0, "File validated.")
            return image

        def done(image: firmware.FirmwareImage) -> None:
            self._prepared = image
            self._prepared_message = ""
            self._prepared_kind = "info"
            self.app.log.add(
                "info",
                f"Firmware file validated: {image.name} for {TARGETS[target_id].label}, "
                f"SHA-256 {image.sha256[:16]}…",
            )

        def failed(exc: BaseException) -> None:
            self._prepared = None
            self._prepared_message = str(exc)
            self._prepared_kind = "error"
            self.app.log.add("warning", f"Firmware validation failed: {exc}")

        self._start_job("prepare", job, done, failed)

    def _check_releases(self) -> None:
        if self._busy_job is not None:
            return

        def job():
            self._report_progress(0.5, "Checking GitHub releases…")
            releases = firmware.fetch_releases()
            self._report_progress(1.0, "Release list updated.")
            return releases

        def done(releases: list[firmware.ReleaseInfo]) -> None:
            self._releases = releases
            self._release_error = ""
            self.app.log.add("info", f"Loaded {len(releases)} pico-fido releases from GitHub.")

        def failed(exc: BaseException) -> None:
            self._release_error = str(exc)
            self.app.log.add("warning", f"Could not load releases: {exc}")

        self._start_job("releases", job, done, failed)

    def _download_and_verify(self) -> None:
        if self._busy_job is not None:
            return
        target_id = self.target_id
        target = TARGETS[target_id]
        channel = self.channel

        def job():
            releases = self._releases
            if releases is None:
                self._report_progress(0.02, "Fetching pico-fido releases from GitHub…")
                releases = firmware.fetch_releases()
            release = firmware.select_release(releases, channel)
            asset = firmware.match_asset(release, target_id)
            if asset is None:
                raise firmware.FirmwareError(
                    f"{release.tag} does not provide a firmware file for {target.label}."
                )
            self._report_progress(0.06, f"Downloading {asset.name}…")

            def on_bytes(done_bytes: int, total: int) -> None:
                fraction = (done_bytes / total) if total else 0.0
                self._report_progress(
                    0.06 + 0.84 * fraction,
                    f"Downloading {asset.name}… {int(fraction * 100)}%",
                )

            path = firmware.download_asset(
                asset,
                firmware.default_cache_dir(),
                expected_sha256=asset.sha256 or None,
                progress=on_bytes,
            )
            self._report_progress(0.93, "Validating firmware file…")
            image = firmware.validate_firmware(
                path, target_id, expected_sha256=asset.sha256 or None
            )
            image = firmware.with_version(image, release.tag)
            self._report_progress(1.0, "Firmware ready.")
            return releases, release, asset, image

        def done(result) -> None:
            releases, release, asset, image = result
            self._releases = releases
            self._release_error = ""
            self._prepared = image
            self._prepared_message = ""
            self._prepared_kind = "info"
            self.app.log.add(
                "info",
                f"Firmware ready: {asset.name} from {release.tag} "
                f"(SHA-256 {image.sha256[:16]}…).",
            )

        def failed(exc: BaseException) -> None:
            self._prepared = None
            self._prepared_message = str(exc)
            self._prepared_kind = "error"
            message = str(exc)
            if "release" in message.lower() or "github" in message.lower():
                self._release_error = message
            self.app.log.add("warning", f"Firmware download failed: {exc}")

        self._start_job("prepare", job, done, failed)

    def _flash(self) -> None:
        if self._busy_job is not None or self._prepared is None:
            return
        target = TARGETS[self.target_id]
        image = self._prepared
        if image.target_id != target.id:
            self._prepared = None
            self._prepared_message = "The target changed; prepare the firmware again."
            self._prepared_kind = "warning"
            self.render()
            return

        if target.kind == "rp":
            drives = [
                drive
                for drive in firmware.find_uf2_drives()
                if firmware.drive_matches_target(drive, self.target_id)
            ]
            drive = next((d for d in drives if str(d.path) == self.selected_drive), None)
            if drive is None and drives:
                drive = drives[0]
            if drive is None:
                dialogs.alert(
                    self.app.root,
                    "Bootloader drive not found",
                    f"Put {target.label} into BOOTSEL mode first. A matching drive "
                    "containing INFO_UF2.TXT must be connected before flashing.",
                    kind="warning",
                )
                self.render()
                return
            self.selected_drive = str(drive.path)
            destination = str(drive.path)
            message = (
                f"Write {image.name} to the UF2 bootloader drive {drive.label}?\n\n"
                f"Target: {target.label}\n\n"
                "Do not unplug the key or close MCUKeys Desktop while the "
                "firmware is being written."
            )
        else:
            ok, hint = firmware.flash_dependency_status()
            if not ok:
                dialogs.alert(self.app.root, "ESP flashing needs esptool", hint, kind="warning")
                return
            port = self.selected_port
            if not port:
                dialogs.alert(
                    self.app.root,
                    "Serial port not found",
                    f"Put {target.label} into download mode first. A serial port "
                    "must be available before flashing.",
                    kind="warning",
                )
                self.render()
                return
            destination = port
            message = (
                f"Flash {image.name} to {target.label} at address 0x0 on {port}?\n\n"
                "Do not unplug the key or close MCUKeys Desktop while the "
                "firmware is being written."
            )

        confirmed = dialogs.confirm(
            self.app.root,
            "Flash firmware",
            message,
            confirm_label="Flash firmware",
            danger=True,
            require_text="FLASH",
        )
        if not confirmed:
            return

        if self.app.session.connected:
            try:
                self.app.session.disconnect()
            except Exception:
                pass
            self.app._update_connection_ui()
            self.app.log.add("info", "Released the FIDO HID interface before flashing.")

        target_id = self.target_id
        if target.kind == "rp":

            def job():
                total = image.size or 1

                def on_bytes(done_bytes: int, _total: int) -> None:
                    fraction = min(1.0, done_bytes / total)
                    self._report_progress(
                        0.92 * fraction, f"Writing firmware… {int(fraction * 100)}%"
                    )

                firmware.flash_uf2(image.path, destination, progress=on_bytes)
                self._report_progress(0.95, "Waiting for the key to restart…")
                firmware.wait_for_uf2_drive_removal(destination, timeout=20.0)
                self._report_progress(1.0, "Flash complete.")
                return (
                    "Firmware written. Waiting for the key to reconnect — unplug "
                    "and replug it if it does not restart automatically."
                )

        else:

            def job():
                def on_stage(value: float, text: str) -> None:
                    self._report_progress(value, text)

                firmware.flash_esptool(
                    image.path, destination, target_id, progress=on_stage
                )
                return "Firmware flashed. The key will restart and reconnect automatically."

        def done(message_text: str) -> None:
            self._flash_message = message_text
            self._flash_kind = "success"
            self.app.log.add("info", "Firmware flashing completed.")
            self.app.set_status("Firmware flashed. Waiting for the key to reconnect…")
            root = self.app.root
            root.after(
                80,
                lambda: dialogs.alert(root, "Firmware flashed", message_text, kind="success"),
            )
            self.app._reconnect_attempts = 0
            self.app._reconnect_note = "Firmware flashed. Reconnect the key and press Scan."
            root.after(2500, self.app._try_reconnect)

        def failed(exc: BaseException) -> None:
            self._flash_message = f"Flashing failed: {exc}"
            self._flash_kind = "error"
            self.app.log.add("error", f"Firmware flashing failed: {exc}")
            root = self.app.root
            root.after(
                80,
                lambda: dialogs.alert(
                    root,
                    "Firmware flash failed",
                    f"{exc}\n\nRe-enter bootloader mode and try again, or use a "
                    "different USB cable or port.",
                    kind="error",
                ),
            )

        self._start_job("flash", job, done, failed)
