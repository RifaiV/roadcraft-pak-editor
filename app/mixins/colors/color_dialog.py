"""Pak Editor: the paint / logo tint colour dialog.

App-specific (not shared): this app's dialog layout. The shared paint.py calls it from
_open_color_editor and _add_new_color_dialog.
"""
from app.mixins.colors._imports import *  # noqa: F403
from app.mixins.colors.picker_base import parse_hex_rgb


class ColorsColorDialogMixin:
            def _paint_color_dialog(
                self,
                *,
                title: str,
                key: str,
                r: int,
                g: int,
                b: int,
                material: str,
                is_logo: bool,
                allow_key_edit: bool = False,
                allow_type_toggle: bool = False,
            ) -> dict | None:
                """Professional color editor — returns result dict or None if cancelled."""
                from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QSpinBox, QComboBox

                dlg = QDialog(self)
                dlg.setWindowTitle(title)
                dlg.setModal(True)
                dlg.setMinimumWidth(400)
                dlg.setStyleSheet(
                    f"QDialog {{ background: {CARD}; color: {TEXT}; }}"
                    f"QLabel {{ color: {TEXT}; background: transparent; border: none; }}"
                    f"QSpinBox, QLineEdit, QComboBox {{ background: #1e1e1e; color: {TEXT};"
                    f" border: 1px solid {BORDER}; border-radius: 4px; padding: 4px 8px; }}"
                    f"QPushButton#pickColorBtn {{ background: {ACCENT_C}; color: #000; border: none;"
                    " border-radius: 6px; padding: 8px 14px; font-weight: bold; }"
                )
                lo = QVBoxLayout(dlg)
                lo.setSpacing(10)
                lo.setContentsMargins(20, 20, 20, 16)

                kind_lbl = QLabel(
                    "<b>Logo / graffiti tint</b>" if is_logo else "<b>Solid truck paint</b>"
                )
                kind_lbl.setTextFormat(Qt.TextFormat.RichText)
                lo.addWidget(kind_lbl)

                preview = QFrame()
                preview.setFixedHeight(72)
                preview.setStyleSheet(
                    f"QFrame {{ background: rgb({r},{g},{b}); border-radius: 10px;"
                    f" border: 2px solid {BORDER}; }}"
                )
                lo.addWidget(preview)

                pick_btn = QPushButton("Pick color…")
                pick_btn.setObjectName("pickColorBtn")
                pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                lo.addWidget(pick_btn)

                form = QFormLayout()
                form.setSpacing(8)

                key_edit = QLineEdit(key)
                key_edit.setFixedHeight(30)
                key_edit.setReadOnly(not allow_key_edit)
                if allow_key_edit:
                    form.addRow("Key", key_edit)

                hex_edit = QLineEdit(f"#{r:02x}{g:02x}{b:02x}")
                hex_edit.setFixedHeight(30)
                hex_edit.setMaxLength(7)
                form.addRow("Hex", hex_edit)

                def _sp(v: int) -> QSpinBox:
                    s = QSpinBox()
                    s.setRange(0, 255)
                    s.setValue(v)
                    s.setFixedHeight(30)
                    return s

                rs, gs, bs = _sp(r), _sp(g), _sp(b)
                form.addRow("Red", rs)
                form.addRow("Green", gs)
                form.addRow("Blue", bs)

                entry_type = QComboBox()
                entry_type.addItem("Solid truck paint", False)
                entry_type.addItem("Logo / graffiti tint", True)
                entry_type.setCurrentIndex(1 if is_logo else 0)
                entry_type.setEnabled(allow_type_toggle)
                if allow_type_toggle:
                    form.addRow("Color type", entry_type)

                mat = QComboBox()
                finish_help = QLabel()
                for fid, label, desc in PAINT_FINISHES:
                    mat.addItem(f"{label}  ({fid})", fid)
                idx = next((i for i, (fid, _, _) in enumerate(PAINT_FINISHES) if fid == material), 0)
                mat.setCurrentIndex(idx)
                mat.setFixedHeight(30)
                finish_help.setText(_PAINT_FINISH_BY_ID.get(material, ("", ""))[1])
                finish_help.setWordWrap(True)
                finish_help.setStyleSheet(f"color: {TEXT2}; font-size: 10px;")
                finish_lbl = QLabel("Paint finish")
                if not is_logo or allow_type_toggle:
                    form.addRow(finish_lbl, mat)
                    form.addRow("", finish_help)
                if is_logo:
                    finish_lbl.setVisible(False)
                    mat.setVisible(False)
                    finish_help.setVisible(False)

                def _set_rgb(nr: int, ng: int, nb: int, *, update_hex: bool = True) -> None:
                    for spin, val in ((rs, nr), (gs, ng), (bs, nb)):
                        spin.blockSignals(True)
                        spin.setValue(val)
                        spin.blockSignals(False)
                    preview.setStyleSheet(
                        f"QFrame {{ background: rgb({nr},{ng},{nb}); border-radius: 10px;"
                        f" border: 2px solid {BORDER}; }}"
                    )
                    if update_hex:
                        hex_edit.blockSignals(True)
                        hex_edit.setText(f"#{nr:02x}{ng:02x}{nb:02x}")
                        hex_edit.blockSignals(False)

                def _from_spins() -> None:
                    _set_rgb(rs.value(), gs.value(), bs.value())

                def _from_hex() -> None:
                    rgb = parse_hex_rgb(hex_edit.text())
                    if rgb:
                        _set_rgb(*rgb, update_hex=False)

                def _pick_color() -> None:
                    col = QColorDialog.getColor(
                        QColor(rs.value(), gs.value(), bs.value()),
                        dlg,
                        "Choose paint color",
                    )
                    if col.isValid():
                        _set_rgb(col.red(), col.green(), col.blue())

                def _logo_mode_now() -> bool:
                    if allow_type_toggle:
                        return bool(entry_type.currentData())
                    return is_logo

                def _on_mat_changed() -> None:
                    if _logo_mode_now():
                        return
                    fid = mat.currentData()
                    finish_help.setText(_PAINT_FINISH_BY_ID.get(fid, ("", ""))[1])

                def _on_type_changed() -> None:
                    logo_mode = _logo_mode_now()
                    kind_lbl.setText(
                        "<b>Logo / graffiti tint</b>" if logo_mode else "<b>Solid truck paint</b>"
                    )
                    if allow_key_edit:
                        key_edit.setText(self._next_customization_key(logo_mode))
                    if not is_logo or allow_type_toggle:
                        finish_lbl.setVisible(not logo_mode)
                        mat.setVisible(not logo_mode)
                        finish_help.setVisible(not logo_mode)
                    note.setText(
                        "Logo tints apply to <b>both</b> the graffiti icon and its background frame "
                        "in-game (same color list). Finish does not apply to logo tints — "
                        "only RGB matters. Pair with a company logo image below."
                        if logo_mode else
                        "<b>Honest note:</b> finish is real in the game file, but on <b>solid flat paint</b> "
                        "matte vs metallic is often subtle. Compare the same RGB with different finishes "
                        "in bright outdoor sunlight on your truck. For obvious metallic/matte, use a "
                        "<b>livery design</b> and edit finish under Tints."
                    )

                pick_btn.clicked.connect(_pick_color)
                hex_edit.textChanged.connect(_from_hex)
                for s in (rs, gs, bs):
                    s.valueChanged.connect(_from_spins)
                mat.currentIndexChanged.connect(_on_mat_changed)
                if allow_type_toggle:
                    entry_type.currentIndexChanged.connect(_on_type_changed)

                note = QLabel(
                    "Logo tints apply to <b>both</b> the graffiti icon and its background frame "
                    "in-game (same color list). Finish does not apply to logo tints — "
                    "only RGB matters. Pair with a company logo image below."
                    if is_logo else
                    "<b>Honest note:</b> finish is real in the game file, but on <b>solid flat paint</b> "
                    "matte vs metallic is often subtle. Compare the same RGB with different finishes "
                    "in bright outdoor sunlight on your truck. For obvious metallic/matte, use a "
                    "<b>livery design</b> and edit finish under Tints."
                )
                note.setTextFormat(Qt.TextFormat.RichText)
                note.setWordWrap(True)
                note.setStyleSheet(f"color: {TEXT2}; font-size: 10px;")
                lo.addLayout(form)
                lo.addWidget(note)

                btns = QDialogButtonBox(
                    QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                )
                btns.button(QDialogButtonBox.StandardButton.Ok).setStyleSheet(
                    f"QPushButton {{ background: {ACCENT_C}; color: #000; border: none;"
                    " border-radius: 6px; padding: 6px 18px; font-weight: 700; }"
                )
                btns.button(QDialogButtonBox.StandardButton.Cancel).setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {TEXT2}; border: 1px solid {BORDER};"
                    " border-radius: 6px; padding: 6px 18px; }"
                )
                btns.accepted.connect(dlg.accept)
                btns.rejected.connect(dlg.reject)
                lo.addWidget(btns)

                if dlg.exec() != QDialog.DialogCode.Accepted:
                    return None

                logo_out = bool(entry_type.currentData()) if allow_type_toggle else is_logo
                mat_out = "default_cc" if logo_out else (mat.currentData() or "default_cc")
                return {
                    "key": key_edit.text().strip().replace(" ", "_") if allow_key_edit else key,
                    "r": rs.value(),
                    "g": gs.value(),
                    "b": bs.value(),
                    "material": mat_out,
                    "is_logo": logo_out,
                }
