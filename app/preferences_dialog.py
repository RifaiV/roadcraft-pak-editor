"""Preferences dialog (configurable backup folder, thumbnail refresh, about)."""
from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from app.branding import APP_TITLE, APP_VERSION
from app.settings import (
    ensure_backup_dir,
    get_backup_dir,
    open_folder,
    reset_backup_dir,
    set_backup_dir,
)
from app.theme import ACCENT_C, BG, BORDER, TEXT, TEXT2, _small_edit_btn


def backup_folder_usage(folder: Path) -> tuple[int, int]:
    count = total = 0
    try:
        for f in Path(folder).glob("*.bak"):
            try:
                total += f.stat().st_size
                count += 1
            except OSError:
                pass
    except OSError:
        pass
    return count, total


def format_size(n: int) -> str:
    if n < 1024:
        return f"{n:,} bytes"
    size = float(n)
    for unit in ("KB", "MB", "GB"):
        size /= 1024
        if size < 1024 or unit == "GB":
            break
    return f"{size:,.1f} {unit}"


class PreferencesDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setStyleSheet(
            f"QDialog {{ background: {BG}; color: {TEXT}; }}"
            f"QLineEdit {{ background: #141414; color: {TEXT}; border: 1px solid {BORDER};"
            " border-radius: 6px; padding: 4px 10px; font-size: 12px; }"
        )
        if sys.platform == "win32":
            try:
                import ctypes
                hwnd = int(self.winId())
                val = ctypes.c_int(1)
                dwm = ctypes.windll.dwmapi
                if dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)) != 0:
                    dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
                cap = ctypes.c_int(0x000D0D0D)
                dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), ctypes.sizeof(cap))
            except Exception:
                pass

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(14)

        def _sec_lbl(text: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setStyleSheet(
                f"color: {ACCENT_C}; font-size: 11px; font-weight: 700;"
                " letter-spacing: 0.8px; text-transform: uppercase; background: transparent; border: none;"
            )
            return lbl

        root.addWidget(_sec_lbl("Backups"))
        backup_row = QHBoxLayout()
        backup_row.setSpacing(8)
        self._backup_edit = QLineEdit()
        self._backup_edit.setReadOnly(True)
        self._backup_edit.setText(str(get_backup_dir()))
        self._backup_edit.setMinimumHeight(32)
        browse_btn = _small_edit_btn("Browse…")
        browse_btn.clicked.connect(self._browse_backup_dir)
        self._backup_size = QLabel()
        self._backup_size.setStyleSheet(
            f"color: {TEXT2}; font-size: 11px; background: transparent; border: none;"
        )
        backup_row.addWidget(self._backup_edit, 1)
        backup_row.addWidget(self._backup_size)
        backup_row.addWidget(browse_btn)
        self._update_backup_size()
        root.addLayout(backup_row)

        backup_actions = QHBoxLayout()
        backup_actions.setSpacing(8)
        open_btn = _small_edit_btn("Open folder")
        open_btn.clicked.connect(self._open_backup_folder)
        reset_btn = _small_edit_btn("Reset to default")
        reset_btn.clicked.connect(self._reset_backup_dir)
        backup_actions.addWidget(open_btn)
        backup_actions.addWidget(reset_btn)
        backup_actions.addStretch()
        root.addLayout(backup_actions)

        hint = QLabel("All texture replacements, PAK edits, and paint saves write .bak backups here before modifying game files.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {TEXT2}; font-size: 10px; background: transparent; border: none;")
        root.addWidget(hint)

        root.addWidget(_sec_lbl("Previews"))
        refresh_btn = _small_edit_btn("Refresh customize thumbnails", style="accent-outline")
        refresh_btn.clicked.connect(self._request_refresh)
        root.addWidget(refresh_btn)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {BORDER}; background: {BORDER}; max-height: 1px; border: none;")
        root.addWidget(sep)

        about = QLabel(
            f"<b>{APP_TITLE}</b>  ·  v{APP_VERSION}<br>"
            "Close RoadCraft before patching PAKs, textures, audio, or paint files.<br>"
            "Use <b>Backups</b> on the toolbar to restore any modified PAK."
        )
        about.setWordWrap(True)
        about.setStyleSheet(f"color: {TEXT2}; font-size: 11px; background: transparent; border: none;")
        root.addWidget(about)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_btn = btns.button(QDialogButtonBox.StandardButton.Close)
        if close_btn:
            close_btn.setText("Done")
            close_btn.setStyleSheet(
                f"QPushButton {{ background: {ACCENT_C}; color: #0A0A0A; border: none;"
                " border-radius: 6px; padding: 7px 20px; font-weight: 700; font-size: 12px; }"
                "QPushButton:hover { background: #FFD633; }"
            )
        btns.rejected.connect(self.accept)
        root.addWidget(btns)

    def _browse_backup_dir(self) -> None:
        start = str(get_backup_dir() if get_backup_dir().is_dir() else Path.home())
        raw = QFileDialog.getExistingDirectory(self, "Select backup folder", start)
        if not raw:
            return
        path = Path(raw)
        set_backup_dir(path)
        self._backup_edit.setText(str(path.resolve()))
        self._update_backup_size()

    def _update_backup_size(self) -> None:
        count, total = backup_folder_usage(get_backup_dir())
        self._backup_size.setText(format_size(total))
        self._backup_size.setToolTip(f"{count} backup file(s) in this folder.")

    def _open_backup_folder(self) -> None:
        open_folder(ensure_backup_dir())

    def _reset_backup_dir(self) -> None:
        path = reset_backup_dir()
        ensure_backup_dir()
        self._backup_edit.setText(str(path.resolve()))
        self._update_backup_size()

    def _request_refresh(self) -> None:
        parent = self.parent()
        if parent is not None and hasattr(parent, "_invalidate_colors_cache"):
            parent._invalidate_colors_cache()
        if parent is not None and hasattr(parent, "_reload_colors_page"):
            parent._reload_colors_page(force=True)
        if parent is not None and hasattr(parent, "statusBar"):
            parent.statusBar().showMessage("Thumbnails refreshed")
