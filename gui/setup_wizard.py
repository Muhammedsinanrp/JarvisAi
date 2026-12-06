"""gui/setup_wizard.py — Unified cross-platform Setup & Installation Wizard overlay.

Inspects OS tools/permissions (Windows, macOS, Linux), Python runtime,
requirements.txt packages, Playwright browsers, optional local AI models
(Wake Word, faster-whisper, piper-tts), and Gemini/local-engine settings.
Every probe and pip/download runs on a daemon thread and reports back via Qt
signals so the HUD never freezes.
"""
from __future__ import annotations

import threading
from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core import setup_model
from gui.overlays import _HudOverlay, _framed
from gui.style import btn_css, hud_font, mono_font, px_font, scroll_css
from gui.theme import C

_STATUS_BADGES = {
    "ok": ("✓ READY", C.GREEN),
    "warn": ("! CHECK", C.AMB),
    "missing": ("✕ MISSING", C.RED),
    "info": ("ℹ NOTE", C.PRI),
}

_TAB_META = (
    ("system", "1. SYSTEM & OS"),
    ("packages", "2. PACKAGES"),
    ("models", "3. LOCAL AI"),
    ("config", "4. API KEY & LAUNCH"),
)


@_framed
class SetupWizardOverlay(_HudOverlay):
    """Cross-platform setup & installation wizard inside the HUD."""

    done = pyqtSignal(str, str)          # (gemini_api_key, os_key) on first-run complete
    closed = pyqtSignal()                # emitted when dismissed from SETUP drawer
    open_providers = pyqtSignal()        # request to switch to ENGINE & PROVIDERS

    _snapshot_sig = pyqtSignal(object)
    _log_sig = pyqtSignal(str)
    _action_done_sig = pyqtSignal(str, bool, str)

    _OW = 740

    def __init__(self, parent=None, first_run: bool = False):
        super().__init__(parent)
        self._first_run = first_run
        self._busy = False
        self._snapshot: Optional[setup_model.SetupSnapshot] = None

        saved = setup_model.load_setup_config()
        detected_os = setup_model.current_os_key()
        self._sel_os = str(saved.get("os_system") or detected_os).lower()
        if self._sel_os not in ("windows", "mac", "linux"):
            self._sel_os = detected_os
        self._saved_key = str(saved.get("gemini_api_key") or "").strip()

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(self._OW)
        self.setStyleSheet(f"""
            SetupWizardOverlay {{
                background: {C.BG};
                border: 1px solid {C.BORDER_B};
                border-radius: 0px;
            }}
        """)

        self._snapshot_sig.connect(self._on_snapshot)
        self._log_sig.connect(self._append_log)
        self._action_done_sig.connect(self._on_action_done)

        self._tab_btns: dict[str, QPushButton] = {}
        self._os_btns: dict[str, QPushButton] = {}
        self._action_btns: list[QPushButton] = []

        self._build_ui(detected_os)
        self._select_tab("config" if first_run and not self._saved_key else "system")
        self._refresh_async()

    # ── UI Construction ──────────────────────────────────────────────────────

    def _build_ui(self, detected_os: str) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        title = QLabel(
            "◈  FIRST-RUN SYSTEM WIZARD" if self._first_run
            else "◈  CROSS-PLATFORM SETUP WIZARD"
        )
        title.setFont(hud_font(12, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()

        self._summary_lbl = QLabel("Scanning environment…")
        self._summary_lbl.setFont(mono_font(8))
        self._summary_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        hdr.addWidget(self._summary_lbl)

        self._refresh_btn = QPushButton("↻ REFRESH")
        self._refresh_btn.setFixedHeight(26)
        self._refresh_btn.setFont(px_font(10, QFont.Weight.Bold, spacing=0.8))
        self._refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_btn.setStyleSheet(btn_css("dim", align="center"))
        self._refresh_btn.clicked.connect(self._refresh_async)
        hdr.addWidget(self._refresh_btn)

        if not self._first_run:
            close_btn = QPushButton("✕")
            close_btn.setFixedSize(26, 26)
            close_btn.setFont(hud_font(9, QFont.Weight.Bold))
            close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            close_btn.setStyleSheet(btn_css("dim", align="center"))
            close_btn.clicked.connect(self._do_close)
            hdr.addWidget(close_btn)
        root.addLayout(hdr)

        # Step tabs
        tab_row = QHBoxLayout()
        tab_row.setSpacing(6)
        for key, label in _TAB_META:
            b = QPushButton(label)
            b.setFixedHeight(30)
            b.setFont(px_font(10, QFont.Weight.Bold, spacing=0.9))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._select_tab(k))
            self._tab_btns[key] = b
            tab_row.addWidget(b)
        root.addLayout(tab_row)

        # Pages
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background: transparent;")
        self._category_boxes: dict[str, QVBoxLayout] = {}
        for cat in ("system", "packages", "models"):
            page, box = self._make_scroll_page()
            self._category_boxes[cat] = box
            self._stack.addWidget(page)

        self._stack.addWidget(self._build_config_page(detected_os))
        root.addWidget(self._stack, 1)

        # Progress + live install log
        self._progress = QProgressBar()
        self._progress.setFixedHeight(6)
        self._progress.setRange(0, 0)
        self._progress.setTextVisible(False)
        self._progress.setStyleSheet(f"""
            QProgressBar {{ background: {C.BAR_BG}; border: 1px solid {C.BORDER}; border-radius: 0px; }}
            QProgressBar::chunk {{ background: {C.PRI}; }}
        """)
        self._progress.hide()
        root.addWidget(self._progress)

        log_hdr = QHBoxLayout()
        log_lbl = QLabel("INSTALLER LOG")
        log_lbl.setFont(px_font(9, QFont.Weight.Bold, spacing=1.0))
        log_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        log_hdr.addWidget(log_lbl)
        log_hdr.addStretch()
        self._status_lbl = QLabel("")
        self._status_lbl.setFont(mono_font(8))
        self._status_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        log_hdr.addWidget(self._status_lbl)
        root.addLayout(log_hdr)

        self._log_box = QTextEdit()
        self._log_box.setReadOnly(True)
        self._log_box.setFixedHeight(86)
        self._log_box.setFont(mono_font(8))
        self._log_box.setStyleSheet(f"""
            QTextEdit {{
                background: {C.PANEL}; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 2px; padding: 4px 6px;
            }}
            {scroll_css()}
        """)
        root.addWidget(self._log_box)

    def _make_scroll_page(self) -> tuple[QScrollArea, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumHeight(250)
        scroll.setStyleSheet(f"QScrollArea {{ background: transparent; }} {scroll_css()}")

        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(2, 4, 6, 4)
        lay.setSpacing(6)
        lay.addStretch()
        scroll.setWidget(inner)
        return scroll, lay

    def _build_config_page(self, detected_os: str) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(4, 6, 4, 6)
        lay.setSpacing(10)

        def _lbl(txt: str, size: int = 8, color: str = C.TEXT_DIM, bold: bool = False) -> QLabel:
            w = QLabel(txt)
            w.setFont(hud_font(size, QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            w.setWordWrap(True)
            return w

        lay.addWidget(_lbl("GEMINI API KEY", 8, C.TEXT_DIM, bold=True))
        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        self._key_input = QLineEdit(self._saved_key)
        self._key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_input.setPlaceholderText("AIza… (optional if using local models)")
        self._key_input.setFont(mono_font(9))
        self._key_input.setFixedHeight(32)
        self._key_input.setStyleSheet(f"""
            QLineEdit {{
                background: {C.PANEL}; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 2px; padding: 4px 8px;
            }}
            QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
        """)
        key_row.addWidget(self._key_input, 1)

        self._eye_btn = QPushButton("SHOW")
        self._eye_btn.setFixedSize(64, 32)
        self._eye_btn.setFont(px_font(10, QFont.Weight.Bold))
        self._eye_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._eye_btn.setStyleSheet(btn_css("dim", align="center"))
        self._eye_btn.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self._eye_btn)
        lay.addLayout(key_row)

        lay.addWidget(_lbl(
            "OPERATING SYSTEM  "
            f"(auto-detected: {setup_model.OS_LABELS.get(detected_os, 'Linux')})",
            8, C.TEXT_DIM, bold=True,
        ))
        os_row = QHBoxLayout()
        os_row.setSpacing(6)
        for key, label in (("windows", "⊞  Windows"), ("mac", "⌘  macOS"), ("linux", "🐧  Linux")):
            b = QPushButton(label)
            b.setFixedHeight(32)
            b.setFont(hud_font(9, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._select_os(k))
            self._os_btns[key] = b
            os_row.addWidget(b)
        lay.addLayout(os_row)
        self._select_os(self._sel_os)

        hint = _lbl(
            "You can run JARVIS with Gemini Live, or click below to configure local/custom "
            "STT, LLM, and TTS providers (Ollama, LM Studio, Whisper, Piper).",
            8, C.TEXT_MED,
        )
        lay.addWidget(hint)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        primary_txt = "▸  INITIALISE SYSTEMS" if self._first_run else "▸  SAVE CONFIGURATION"
        self._save_btn = QPushButton(primary_txt)
        self._save_btn.setFixedHeight(36)
        self._save_btn.setFont(hud_font(10, QFont.Weight.Bold))
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.setStyleSheet(btn_css("primary", align="center"))
        self._save_btn.clicked.connect(self._submit_key)
        act_row.addWidget(self._save_btn, 1)

        local_txt = "NO KEY — USE LOCAL MODEL" if self._first_run else "🔌  ENGINE & PROVIDERS"
        local_btn = QPushButton(local_txt)
        local_btn.setFixedHeight(36)
        local_btn.setFont(hud_font(9, QFont.Weight.Bold))
        local_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        local_btn.setStyleSheet(btn_css("choice", align="center"))
        local_btn.clicked.connect(self._on_local_or_providers)
        act_row.addWidget(local_btn)
        lay.addLayout(act_row)

        lay.addStretch()
        return page

    # ── Tab / OS / Input helpers ─────────────────────────────────────────────

    def _select_tab(self, key: str) -> None:
        idx = next((i for i, (k, _) in enumerate(_TAB_META) if k == key), 0)
        self._stack.setCurrentIndex(idx)
        for k, b in self._tab_btns.items():
            b.setStyleSheet(btn_css("primary" if k == key else "dim", align="center"))

    def _select_os(self, key: str) -> None:
        self._sel_os = key
        for k, b in self._os_btns.items():
            b.setStyleSheet(btn_css("on" if k == key else "dim", align="center"))

    def _toggle_key_visibility(self) -> None:
        hidden = self._key_input.echoMode() == QLineEdit.EchoMode.Password
        self._key_input.setEchoMode(
            QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password
        )
        self._eye_btn.setText("HIDE" if hidden else "SHOW")

    def _submit_key(self) -> None:
        key = self._key_input.text().strip()
        if self._first_run and not key:
            self._key_input.setStyleSheet(f"""
                QLineEdit {{
                    background: {C.PANEL}; color: {C.TEXT};
                    border: 1px solid {C.RED}; border-radius: 2px; padding: 4px 8px;
                }}
            """)
            self._set_status("Enter a Gemini API key or click 'NO KEY — USE LOCAL MODEL'.", C.RED)
            return
        if self._first_run:
            self.done.emit(key, self._sel_os)
            return
        setup_model.save_setup_config(key, self._sel_os, local_only=not key)
        self._set_status("Configuration saved.", C.GREEN)
        self._append_log(f"Saved settings (OS={self._sel_os.upper()}, Gemini key={'set' if key else 'local-only'}).")

    def _on_local_or_providers(self) -> None:
        if self._first_run:
            self.done.emit("", self._sel_os)
        else:
            self._do_close()
            self.open_providers.emit()

    # ── Diagnostics & Background Actions ─────────────────────────────────────

    def _refresh_async(self) -> None:
        if self._busy:
            return
        self._set_busy(True, "Inspecting system environment…")

        def work():
            snap = setup_model.inspect_environment()
            try:
                self._snapshot_sig.emit(snap)
            except RuntimeError:
                pass

        threading.Thread(target=work, name="setup-inspect", daemon=True).start()

    def _on_snapshot(self, snap: setup_model.SetupSnapshot) -> None:
        self._snapshot = snap
        self._set_busy(False)
        self._summary_lbl.setText(
            f"{snap.os_label} · Python {snap.python_version} · "
            f"{snap.installed_pip_count}/{snap.total_pip_count} pkgs"
        )
        self._populate_categories(snap)

    def _clear_layout(self, lay: QVBoxLayout) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _populate_categories(self, snap: setup_model.SetupSnapshot) -> None:
        self._action_btns.clear()
        by_cat: dict[str, list[setup_model.CheckItem]] = {
            "system": [], "packages": [], "models": [],
        }
        for item in snap.items:
            by_cat.setdefault(item.category, []).append(item)

        for cat, box in self._category_boxes.items():
            self._clear_layout(box)
            if cat == "packages" and (snap.missing_pip_packages or not snap.playwright_browsers_ok):
                box.addWidget(self._make_banner(
                    "Some core packages or browsers are missing for this OS.",
                    "INSTALL ALL MISSING",
                    self._install_all_packages,
                ))
            for item in by_cat.get(cat, []):
                box.addWidget(self._make_item_card(item))
            box.addStretch()

    def _make_banner(self, text: str, btn_text: str, slot) -> QWidget:
        card = QFrame()
        card.setStyleSheet(f"background: {C.PANEL2}; border: 1px solid {C.PRI_DIM}; border-radius: 2px;")
        row = QHBoxLayout(card)
        row.setContentsMargins(10, 8, 10, 8)
        lbl = QLabel(text)
        lbl.setFont(hud_font(9, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color: {C.PRI}; background: transparent; border: none;")
        row.addWidget(lbl, 1)
        b = QPushButton(btn_text)
        b.setFixedHeight(28)
        b.setFont(px_font(10, QFont.Weight.Bold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(btn_css("primary", align="center"))
        b.clicked.connect(slot)
        self._action_btns.append(b)
        row.addWidget(b)
        return card

    def _make_item_card(self, item: setup_model.CheckItem) -> QWidget:
        card = QFrame()
        card.setStyleSheet(f"background: {C.PANEL}; border: 1px solid {C.BORDER}; border-radius: 2px;")
        row = QHBoxLayout(card)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(2)
        t = QLabel(item.title)
        t.setFont(hud_font(9, QFont.Weight.Bold))
        t.setStyleSheet(f"color: {C.TEXT}; background: transparent; border: none;")
        left.addWidget(t)

        detail_txt = item.detail + (f"\n{item.fix_hint}" if item.fix_hint else "")
        d = QLabel(detail_txt)
        d.setWordWrap(True)
        d.setFont(mono_font(8))
        d.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        left.addWidget(d)
        row.addLayout(left, 1)

        badge_txt, badge_col = _STATUS_BADGES.get(item.status, ("INFO", C.TEXT_MED))
        badge = QLabel(badge_txt)
        badge.setFont(px_font(10, QFont.Weight.Bold))
        badge.setStyleSheet(f"color: {badge_col}; background: transparent; border: none;")
        row.addWidget(badge)

        if item.action_id:
            b = QPushButton(item.action_label or "INSTALL")
            b.setFixedHeight(28)
            b.setMinimumWidth(116)
            b.setFont(px_font(10, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(btn_css("primary", align="center"))
            b.clicked.connect(lambda _=False, aid=item.action_id: self._run_action(aid))
            self._action_btns.append(b)
            row.addWidget(b)

        return card

    def _install_all_packages(self) -> None:
        if self._busy:
            return
        self._set_busy(True, "Installing missing core packages & Playwright browsers…")
        self._append_log("▶ Installing core packages and Playwright browsers…")

        def work():
            def log(line: str):
                try:
                    self._log_sig.emit(line)
                except RuntimeError:
                    pass

            ok1, msg1 = setup_model.install_requirements(log_cb=log)
            if not ok1:
                try:
                    self._action_done_sig.emit("install_all", False, msg1)
                except RuntimeError:
                    pass
                return
            ok2, msg2 = setup_model.install_playwright_browsers(log_cb=log)
            try:
                self._action_done_sig.emit("install_all", ok2, msg2)
            except RuntimeError:
                pass

        threading.Thread(target=work, name="setup-install-all", daemon=True).start()

    def _run_action(self, action_id: str) -> None:
        if self._busy:
            return
        self._set_busy(True, f"Running {action_id}…")
        self._append_log(f"▶ Starting {action_id}…")

        def work():
            def log(line: str):
                try:
                    self._log_sig.emit(line)
                except RuntimeError:
                    pass

            ok, msg = setup_model.run_action(action_id, log_cb=log)
            try:
                self._action_done_sig.emit(action_id, ok, msg)
            except RuntimeError:
                pass

        threading.Thread(target=work, name=f"setup-{action_id}", daemon=True).start()

    def _on_action_done(self, action_id: str, ok: bool, msg: str) -> None:
        self._set_busy(False)
        color = C.GREEN if ok else C.RED
        prefix = "✓" if ok else "✕"
        self._set_status(f"{prefix} {msg}", color)
        self._append_log(f"{prefix} [{action_id}] {msg}")
        self._refresh_async()

    def _set_busy(self, busy: bool, status_msg: str = "") -> None:
        self._busy = busy
        self._progress.setVisible(busy)
        self._refresh_btn.setEnabled(not busy)
        for b in self._action_btns:
            try:
                b.setEnabled(not busy)
            except RuntimeError:
                pass
        if status_msg:
            self._set_status(status_msg, C.PRI)

    def _set_status(self, msg: str, color: str = C.TEXT_MED) -> None:
        self._status_lbl.setText(msg)
        self._status_lbl.setStyleSheet(f"color: {color}; background: transparent;")

    def _append_log(self, line: str) -> None:
        self._log_box.append(line)
        sb = self._log_box.verticalScrollBar()
        if sb is not None:
            sb.setValue(sb.maximum())

    def _do_close(self) -> None:
        self.hide()
        self.closed.emit()
