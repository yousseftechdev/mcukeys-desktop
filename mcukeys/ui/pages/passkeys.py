"""Resident passkey browser page."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ...core.errors import CtapError
from ...core.pin import CTAP_PERMISSION_CM
from .. import dialogs, gate, theme, widgets
from .base import Page


class PasskeysPage(Page):
    name = "passkeys"
    title = "Passkeys"
    subtitle = "Resident credentials stored on the security key"

    def build(self) -> None:
        self.loaded = False
        self.meta: dict = {}
        self.rps: list = []
        self.selected_hash: bytes | None = None
        self.credentials: list = []
        self._cred_map: dict[str, object] = {}
        self._rendering = False
        self.cred_tree: ttk.Treeview | None = None
        self.rp_tree: ttk.Treeview | None = None
        self.delete_button: tk.Button | None = None

    # -- rendering ---------------------------------------------------------
    def render(self) -> None:
        self.clear()
        self._rendering = True
        try:
            session = self.app.session
            if not session.connected:
                self.empty_state(
                    "Not connected",
                    "Connect a security key to browse the passkeys stored on it.",
                    action_text="Scan for devices",
                    action=lambda: self.app.connect(),
                )
                return
            if not session.pin_set:
                self.empty_state(
                    "A PIN is required",
                    "Resident passkeys are protected by the FIDO2 PIN. Set a PIN before "
                    "managing passkeys.",
                    action_text="Go to PIN settings",
                    action=lambda: self.app.show_page("pin"),
                )
                return
            self._summary_card(session)
            if not self.loaded:
                self._intro_card()
                return
            if not self.rps:
                self._empty_passkeys_card()
                return
            self._list_card(session)
        finally:
            self._rendering = False

    def _summary_card(self, session) -> None:
        card = widgets.Card(self.container, padding=16)
        card.pack(fill="x", pady=(0, 14))
        row = tk.Frame(card.body, bg=theme.CARD)
        row.pack(fill="x")
        left = tk.Frame(row, bg=theme.CARD)
        left.pack(side="left", fill="x", expand=True)
        existing = self.meta.get("existing")
        remaining = self.meta.get("remaining")
        text = "Passkeys have not been loaded yet."
        if self.loaded:
            text = f"{len(self.rps)} relying part{'y' if len(self.rps) == 1 else 'ies'}"
            if existing is not None:
                text += f"  ·  {existing} credential{'s' if existing != 1 else ''} stored"
            if remaining is not None:
                text += f"  ·  {remaining} slot{'s' if remaining != 1 else ''} free"
        tk.Label(
            left,
            text=text,
            bg=theme.CARD,
            fg=theme.TEXT,
            font=theme.FONT_MD,
            anchor="w",
        ).pack(fill="x")
        token_state = "PIN token active" if session.token else "Locked"
        tk.Label(
            left,
            text=f"{token_state}  ·  PIN {'set' if session.pin_set else 'not set'}",
            bg=theme.CARD,
            fg=theme.MUTED,
            font=theme.FONT_SM,
            anchor="w",
        ).pack(fill="x", pady=(3, 0))

        actions = tk.Frame(row, bg=theme.CARD)
        actions.pack(side="right")
        widgets.button(
            actions,
            "Refresh",
            self._load,
            kind="secondary",
        ).pack(side="left", padx=(0, 6))
        if session.token:
            widgets.button(actions, "Lock", self._lock, kind="ghost").pack(side="left")

    def _intro_card(self) -> None:
        card = widgets.Card(
            self.container,
            title="Read resident passkeys",
            subtitle="Enter the FIDO2 PIN to enumerate the relying parties and credentials "
            "stored on the authenticator. The PIN is only used locally to obtain a "
            "PIN token; it is never written to disk.",
        )
        card.pack(fill="x")
        widgets.button(
            card.body, "Unlock passkeys", self._load, kind="primary"
        ).pack(anchor="w", pady=(10, 0))

    def _empty_passkeys_card(self) -> None:
        card = widgets.Card(
            self.container,
            title="No passkeys stored",
            subtitle="This security key does not contain any discoverable credentials.",
        )
        card.pack(fill="x")
        row = tk.Frame(card.body, bg=theme.CARD)
        row.pack(fill="x", pady=(8, 0))
        widgets.button(row, "Refresh", self._load, kind="secondary").pack(side="left")

    def _list_card(self, session) -> None:
        card = widgets.Card(
            self.container,
            title="Stored passkeys",
            subtitle="Select a relying party to see its accounts.",
        )
        card.pack(fill="x")
        split = tk.Frame(card.body, bg=theme.CARD)
        split.pack(fill="both", expand=True)
        split.columnconfigure(0, weight=1, uniform="pane")
        split.columnconfigure(1, weight=2, uniform="pane")

        left = tk.Frame(split, bg=theme.CARD)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        tk.Label(
            left,
            text="RELYING PARTIES",
            bg=theme.CARD,
            fg=theme.SUBTLE,
            font=theme.FONT_XS_BOLD,
            anchor="w",
        ).pack(fill="x", pady=(0, 6))
        self.rp_tree = ttk.Treeview(
            left,
            show="tree",
            style="Dark.Treeview",
            height=12,
            selectmode="browse",
        )
        self.rp_tree.column("#0", width=230, anchor="w")
        self.rp_tree.pack(fill="both", expand=True)
        self.rp_tree.bind("<<TreeviewSelect>>", self._on_rp_select)

        selected = None
        for rp in self.rps:
            iid = rp.rp_id_hash.hex()
            self.rp_tree.insert("", "end", iid=iid, text=rp.rp_id or "(unknown)")
            if rp.rp_id_hash == self.selected_hash:
                selected = iid
        if selected:
            self.rp_tree.selection_set(selected)
            self.rp_tree.see(selected)

        right = tk.Frame(split, bg=theme.CARD)
        right.grid(row=0, column=1, sticky="nsew")
        header = tk.Frame(right, bg=theme.CARD)
        header.pack(fill="x", pady=(0, 6))
        tk.Label(
            header,
            text="ACCOUNTS",
            bg=theme.CARD,
            fg=theme.SUBTLE,
            font=theme.FONT_XS_BOLD,
            anchor="w",
        ).pack(side="left")
        self.delete_button = widgets.button(
            header,
            "Delete selected",
            self._delete_selected,
            kind="danger",
            padx=10,
            pady=4,
            font=theme.FONT_XS_BOLD,
        )
        self.delete_button.pack(side="right")
        self.delete_button.configure(state=tk.DISABLED)

        columns = ("account", "user", "protection")
        self.cred_tree = ttk.Treeview(
            right,
            columns=columns,
            show="headings",
            style="Dark.Treeview",
            height=12,
            selectmode="browse",
        )
        self.cred_tree.heading("account", text="ACCOUNT")
        self.cred_tree.heading("user", text="USER NAME")
        self.cred_tree.heading("protection", text="PROTECTION")
        self.cred_tree.column("account", width=170, anchor="w")
        self.cred_tree.column("user", width=150, anchor="w")
        self.cred_tree.column("protection", width=120, anchor="w")
        self.cred_tree.pack(fill="both", expand=True)
        self.cred_tree.bind("<<TreeviewSelect>>", self._on_cred_select)
        self._render_credentials()

    def _render_credentials(self) -> None:
        if self.cred_tree is None:
            return
        for item in self.cred_tree.get_children():
            self.cred_tree.delete(item)
        self._cred_map.clear()
        for index, credential in enumerate(self.credentials):
            iid = f"cred-{index}"
            self.cred_tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    credential.label,
                    credential.user_name or "-",
                    credential.cred_protect_label,
                ),
            )
            self._cred_map[iid] = credential
        if self.delete_button is not None:
            self.delete_button.configure(state=tk.DISABLED)

    # -- data loading ------------------------------------------------------
    def _load(self) -> None:
        session = self.app.session
        if not session.connected or not session.pin_set:
            return

        def fetch():
            current = self.app.session
            token = current.token
            meta = current.credentials_metadata(token)
            rps = current.list_relying_parties(token)
            selected = self.selected_hash
            if selected is None and rps:
                selected = rps[0].rp_id_hash
            credentials = (
                current.list_credentials(token, selected) if selected is not None else []
            )
            return meta, rps, selected, credentials

        def after_token() -> None:
            self.app.run(
                fetch,
                self._apply_load,
                on_error=self._fetch_error,
                busy="Reading passkeys…",
            )

        gate.ensure_token(
            self.app,
            CTAP_PERMISSION_CM,
            self.frame,
            after_token,
            reason="Unlock the passkeys stored on this security key.",
        )

    def _apply_load(self, result) -> None:
        self.meta, self.rps, self.selected_hash, self.credentials = result
        self.loaded = True
        self.render()

    def _fetch_error(self, exc: BaseException) -> None:
        if isinstance(exc, CtapError) and exc.code in (0x31, 0x33, 0x35, 0x36):
            self.app.session.clear_token()
        self.app.report_error(exc)

    def _lock(self) -> None:
        self.app.session.clear_token()
        self.loaded = False
        self.meta = {}
        self.rps = []
        self.credentials = []
        self.selected_hash = None
        self.app.set_status("PIN token cleared.")
        self.render()

    # -- selection ---------------------------------------------------------
    def _on_rp_select(self, _event) -> None:
        if self._rendering or self.rp_tree is None:
            return
        selection = self.rp_tree.selection()
        if not selection:
            return
        try:
            rp_hash = bytes.fromhex(selection[0])
        except ValueError:
            return
        if rp_hash == self.selected_hash:
            return
        self.selected_hash = rp_hash
        self.credentials = []
        self.render()
        if self.rp_tree is not None:
            self.rp_tree.selection_set(rp_hash.hex())

        def job():
            return self.app.session.list_credentials(self.app.session.token, rp_hash)

        def done(credentials) -> None:
            if self.selected_hash != rp_hash:
                return
            self.credentials = credentials
            self._render_credentials()

        self.app.run(
            job,
            done,
            on_error=self._fetch_error,
            busy="Reading credentials…",
        )

    def _on_cred_select(self, _event) -> None:
        if self._rendering or self.cred_tree is None or self.delete_button is None:
            return
        state = tk.NORMAL if self.cred_tree.selection() else tk.DISABLED
        self.delete_button.configure(state=state)

    def _delete_selected(self) -> None:
        if self.cred_tree is None:
            return
        selection = self.cred_tree.selection()
        if not selection:
            return
        credential = self._cred_map.get(selection[0])
        if credential is None:
            return
        rp_id = "(unknown)"
        for rp in self.rps:
            if rp.rp_id_hash == self.selected_hash:
                rp_id = rp.rp_id
                break
        if not dialogs.confirm(
            self.frame,
            "Delete passkey",
            f"Delete the passkey for “{credential.label}” on “{rp_id}”? "
            "The account will no longer be able to sign in with this security key.",
            confirm_label="Delete passkey",
        ):
            return

        rp_hash = self.selected_hash
        credential_id = credential.credential_id

        def job():
            current = self.app.session
            current.delete_credential(current.token, credential_id)
            return current.list_credentials(current.token, rp_hash)

        def done(credentials) -> None:
            self.credentials = credentials
            self.app.set_status("Passkey deleted.")
            self._load()

        self.app.run(job, done, on_error=self._fetch_error, busy="Deleting passkey…")
