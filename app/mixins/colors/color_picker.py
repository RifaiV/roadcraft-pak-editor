"""Pak Editor: inline RGB colour picker block (preview, hex, spins, QColorDialog). App-specific."""
from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QColorDialog,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.theme import ACCENT_C, BORDER, CARD, TEXT, TEXT2
from app.mixins.colors.picker_base import (
    RgbColorPicker,
    _ClickablePreview,
    _preview_style,
    parse_hex_rgb,
)


def build_rgb_color_picker(
    parent: QWidget,
    r: int,
    g: int,
    b: int,
    *,
    preview_height: int = 72,
    pick_title: str = "Choose color",
    on_changed: Callable[[int, int, int], None] | None = None,
) -> RgbColorPicker:
    """Build a professional inline RGB editor with live preview and QColorDialog."""
    root = QWidget(parent)
    root.setStyleSheet("background: transparent; border: none;")
    lo = QVBoxLayout(root)
    lo.setContentsMargins(0, 0, 0, 0)
    lo.setSpacing(10)

    def _open_picker() -> None:
        dlg = QColorDialog(QColor(*get_rgb()), parent)
        dlg.setWindowTitle(pick_title)
        dlg.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        dlg.setStyleSheet(
            f"QColorDialog {{ background: {CARD}; color: {TEXT}; }}"
            f"QPushButton {{ background: #1e1e1e; color: {TEXT}; border: 1px solid {BORDER};"
            " border-radius: 4px; padding: 4px 12px; }"
            f"QPushButton:hover {{ border-color: {ACCENT_C}; }}"
        )
        if dlg.exec():
            col = dlg.selectedColor()
            if col.isValid():
                set_rgb(col.red(), col.green(), col.blue())

    preview = _ClickablePreview(_open_picker)
    preview.setFixedHeight(preview_height)
    preview.setStyleSheet(_preview_style(r, g, b, height=preview_height))
    lo.addWidget(preview)

    pick_btn = QPushButton("Pick color…")
    pick_btn.setObjectName("pickColorBtn")
    pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    pick_btn.setFixedHeight(34)
    pick_btn.setStyleSheet(
        f"QPushButton#pickColorBtn {{ background: {ACCENT_C}; color: #000; border: none;"
        " border-radius: 8px; padding: 0 16px; font-weight: 700; font-size: 11px; }"
        "QPushButton#pickColorBtn:hover { background: #FFD633; }"
        "QPushButton#pickColorBtn:pressed { background: #C89600; }"
    )
    lo.addWidget(pick_btn)

    grid = QGridLayout()
    grid.setHorizontalSpacing(10)
    grid.setVerticalSpacing(8)

    hex_lbl = QLabel("Hex")
    hex_lbl.setStyleSheet(f"color: {TEXT2}; font-size: 10px; font-weight: 600;")
    hex_edit = QLineEdit(f"#{r:02x}{g:02x}{b:02x}")
    hex_edit.setFixedHeight(32)
    hex_edit.setMaxLength(7)
    hex_edit.setStyleSheet(
        f"QLineEdit {{ background: #1e1e1e; color: {TEXT}; border: 1px solid {BORDER};"
        " border-radius: 6px; padding: 0 10px; font-family: Consolas, monospace; font-size: 12px; }"
        f"QLineEdit:focus {{ border-color: {ACCENT_C}; }}"
    )
    grid.addWidget(hex_lbl, 0, 0)
    grid.addWidget(hex_edit, 0, 1, 1, 3)

    spins: dict[str, QSpinBox] = {}

    def _spin(label: str, value: int, col: int) -> QSpinBox:
        lbl = QLabel(label)
        lbl.setStyleSheet(f"color: {TEXT2}; font-size: 10px; font-weight: 600;")
        s = QSpinBox()
        s.setRange(0, 255)
        s.setValue(value)
        s.setFixedHeight(32)
        s.setStyleSheet(
            f"QSpinBox {{ background: #1e1e1e; color: {TEXT}; border: 1px solid {BORDER};"
            " border-radius: 6px; padding: 0 8px; }"
            f"QSpinBox:focus {{ border-color: {ACCENT_C}; }}"
        )
        grid.addWidget(lbl, 1, col)
        grid.addWidget(s, 2, col)
        spins[label] = s
        return s

    rs = _spin("R", r, 0)
    gs = _spin("G", g, 1)
    bs = _spin("B", b, 2)
    lo.addLayout(grid)

    def get_rgb() -> tuple[int, int, int]:
        return rs.value(), gs.value(), bs.value()

    def set_rgb(nr: int, ng: int, nb: int, *, update_hex: bool = True) -> None:
        for spin, val in ((rs, nr), (gs, ng), (bs, nb)):
            spin.blockSignals(True)
            spin.setValue(val)
            spin.blockSignals(False)
        preview.setStyleSheet(_preview_style(nr, ng, nb, height=preview_height))
        if update_hex:
            hex_edit.blockSignals(True)
            hex_edit.setText(f"#{nr:02x}{ng:02x}{nb:02x}")
            hex_edit.blockSignals(False)
        if on_changed:
            on_changed(nr, ng, nb)

    def _from_spins() -> None:
        set_rgb(rs.value(), gs.value(), bs.value())

    def _from_hex() -> None:
        rgb = parse_hex_rgb(hex_edit.text())
        if rgb:
            set_rgb(*rgb, update_hex=False)

    pick_btn.clicked.connect(_open_picker)
    hex_edit.textChanged.connect(_from_hex)
    for s in (rs, gs, bs):
        s.valueChanged.connect(_from_spins)

    return RgbColorPicker(widget=root, preview=preview, get_rgb=get_rgb, set_rgb=set_rgb)
