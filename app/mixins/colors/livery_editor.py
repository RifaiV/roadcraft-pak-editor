"""Pak Editor: livery UV-kit editor, livery image and tint dialog. App-specific.

The shared paint.py applies the tint dialog result (_open_livery_tint_editor).
"""
from app.mixins.colors._imports import *  # noqa: F403
from app.game_guard import confirm_game_closed


class ColorsLiveryEditorMixin:
            def _open_livery_parts_editor(self, key: str, entry: dict) -> None:
                """Truck-centric UV kit: search trucks, export UV sheets, preview kit files."""
                from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QSplitter

                icon = entry.get("icon", "")
                game = self._get_game_root()
                if not game:
                    QMessageBox.warning(self, "Livery UV Kit", "Set the game folder first.")
                    return

                try:
                    design, suffix, all_targets, design_name = self._collect_livery_replace_targets(icon, game)
                except Exception as exc:
                    QMessageBox.warning(self, "Livery UV Kit", str(exc))
                    return

                truck_parts = [p for p in all_targets if p.startswith("pct/")]
                if not truck_parts:
                    QMessageBox.warning(self, "Livery UV Kit", "No truck part textures found.")
                    return

                raw_groups = self._livery_group_by_truck(truck_parts)
                catalog = self._load_truck_catalog()
                by_truck = self._merge_livery_groups_by_vehicle(raw_groups, catalog)
                self._get_vehicle_sound_index()

                dlg = QDialog(self)
                dlg.setWindowTitle(f"Truck UV kit — livery design #{design}")
                dlg.setModal(True)
                dlg.resize(1020, 640)
                seg_btn_ss = (
                    f"QPushButton {{ background: #1a1a1a; color: {TEXT2}; border: 1px solid {BORDER};"
                    " border-radius: 4px; padding: 5px 12px; font-size: 11px; }"
                    f"QPushButton:checked {{ background: {_accent_a(28)}; color: {ACCENT_C};"
                    f" border-color: {ACCENT_C}; font-weight: bold; }}"
                )
                dlg.setStyleSheet(
                    f"QDialog {{ background: {CARD}; color: {TEXT}; }}"
                    f"QLabel {{ color: {TEXT}; background: transparent; }}"
                    f"QLineEdit {{ background: #1e1e1e; color: {TEXT}; border: 1px solid {BORDER};"
                    " border-radius: 4px; padding: 6px 10px; font-size: 12px; }"
                    f"QListWidget {{ background: #141414; color: {TEXT}; border: 1px solid {BORDER};"
                    " border-radius: 6px; font-size: 11px; }"
                    f"QListWidget::item {{ padding: 4px 6px; }}"
                    f"QListWidget::item:selected {{ background: {_accent_a(20)}; color: {ACCENT_C}; }}"
                    f"QPlainTextEdit {{ background: #0e0e0e; color: #c8c8c8; border: 1px solid {BORDER};"
                    " border-radius: 6px; font-family: Consolas, 'Courier New', monospace; font-size: 10px; }"
                    f"QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 6px; background: #0e0e0e; }}"
                    f"QTabBar::tab {{ background: #1a1a1a; color: {TEXT2}; padding: 6px 14px;"
                    f" border: 1px solid {BORDER}; border-bottom: none; border-top-left-radius: 4px;"
                    " border-top-right-radius: 4px; }"
                    f"QTabBar::tab:selected {{ background: #0e0e0e; color: {ACCENT_C}; }}"
                    f"QTreeWidget {{ background: #141414; color: {TEXT}; border: 1px solid {BORDER};"
                    " border-radius: 6px; font-size: 11px; }"
                    f"QTreeWidget::item:selected {{ background: {_accent_a(20)}; color: {ACCENT_C}; }}"
                )
                root = QVBoxLayout(dlg)
                root.setContentsMargins(16, 16, 16, 12)
                root.setSpacing(10)

                hdr = QFrame()
                hdr.setStyleSheet(
                    f"QFrame {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 8px; }}"
                )
                hdr_lo = QVBoxLayout(hdr)
                hdr_lo.setContentsMargins(12, 10, 12, 10)
                title = QLabel(f"<span style='font-size:14px;font-weight:bold'>{design_name}</span>"
                               f" &nbsp;·&nbsp; <code>{suffix}</code>")
                title.setTextFormat(Qt.TextFormat.RichText)
                steps = QLabel(
                    f"<span style='color:{TEXT2}'>"
                    "<b>1.</b> Search & pick a truck &nbsp;→&nbsp; "
                    "<b>2.</b> Export kit &nbsp;→&nbsp; "
                    "<b>3.</b> Paint PNGs &nbsp;→&nbsp; "
                    "<b>4.</b> Import kit back</span>"
                )
                steps.setTextFormat(Qt.TextFormat.RichText)
                hdr_lo.addWidget(title)
                hdr_lo.addWidget(steps)
                root.addWidget(hdr)

                split = QSplitter(Qt.Orientation.Horizontal)

                # —— Column 1: truck search + list ——
                truck_col = QWidget()
                tlo = QVBoxLayout(truck_col)
                tlo.setContentsMargins(0, 0, 4, 0)
                tlo.setSpacing(6)
                tlo.addWidget(QLabel("<b>Vehicles</b>"))
                truck_search = QLineEdit()
                truck_search.setPlaceholderText("Search truck name…")
                tlo.addWidget(truck_search)
                truck_list = QListWidget()
                truck_list.setIconSize(QSize(88, 48))
                truck_list.setMinimumWidth(280)

                for _group_id, info in by_truck.items():
                    truck_key = info["truck_key"]
                    parts = info["parts"]
                    meta = {
                        "display_name": info.get("display_name"),
                        "truck_id": info.get("truck_id"),
                        "icon_key": info.get("icon_key"),
                        "variants": info.get("variants") or [],
                    }
                    display = meta.get("display_name") or truck_key.replace("_", " ").title()
                    snd_count = len(self._resolve_truck_sounds(truck_key, meta.get("truck_id")))
                    snd_note = f" · {snd_count} sound(s)" if snd_count else ""
                    item = QListWidgetItem(f"{display}\n{len(parts)} UV sheet(s){snd_note}")
                    icon_pm = self._truck_display_icon(meta, catalog)
                    if icon_pm and not icon_pm.isNull():
                        item.setIcon(QIcon(icon_pm.scaled(
                            88, 48, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )))
                    item.setData(Qt.ItemDataRole.UserRole, {
                        "truck_key": truck_key,
                        "parts": parts,
                        **meta,
                    })
                    truck_list.addItem(item)
                tlo.addWidget(truck_list, 1)
                split.addWidget(truck_col)

                # —— Column 2: UV parts ——
                parts_col = QWidget()
                plo = QVBoxLayout(parts_col)
                plo.setContentsMargins(4, 0, 4, 0)
                plo.setSpacing(6)
                parts_hdr = QLabel("<b>UV parts</b>")
                parts_hdr.setTextFormat(Qt.TextFormat.RichText)
                plo.addWidget(parts_hdr)
                parts_sub = QLabel(f"<span style='color:{TEXT2}'>Select a part to preview its UV sheet</span>")
                parts_sub.setTextFormat(Qt.TextFormat.RichText)
                plo.addWidget(parts_sub)
                list_w = QListWidget()
                list_w.setMinimumWidth(220)
                plo.addWidget(list_w, 1)
                split.addWidget(parts_col)

                # —— Column 3: preview ——
                right = QWidget()
                rlo = QVBoxLayout(right)
                rlo.setContentsMargins(4, 0, 0, 0)
                rlo.setSpacing(8)

                prev_hdr_row = QHBoxLayout()
                prev_hdr_row.addWidget(QLabel("<b>Preview</b>"))
                prev_hdr_row.addStretch()
                preview_btns = QButtonGroup(dlg)
                btn_truck = QPushButton("Truck")
                btn_sounds = QPushButton("Sounds")
                btn_uv = QPushButton("UV sheet")
                btn_kit = QPushButton("Kit files")
                preview_btn_list = (btn_truck, btn_sounds, btn_uv, btn_kit)
                for i, btn in enumerate(preview_btn_list):
                    btn.setCheckable(True)
                    btn.setStyleSheet(seg_btn_ss)
                    preview_btns.addButton(btn, i)
                    prev_hdr_row.addWidget(btn)
                btn_truck.setChecked(True)
                rlo.addLayout(prev_hdr_row)

                preview_stack = QStackedWidget()

                truck_page = QWidget()
                tpl = QVBoxLayout(truck_page)
                tpl.setAlignment(Qt.AlignmentFlag.AlignTop)
                truck_img = QLabel("Select a truck")
                truck_img.setFixedHeight(200)
                truck_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
                truck_img.setStyleSheet(
                    f"background: #0e0e0e; border: 1px solid {BORDER}; border-radius: 8px; color: {TEXT2};"
                )
                truck_name_lbl = QLabel()
                truck_name_lbl.setWordWrap(True)
                truck_name_lbl.setStyleSheet("font-size: 15px; font-weight: bold;")
                truck_meta_lbl = QLabel()
                truck_meta_lbl.setWordWrap(True)
                truck_meta_lbl.setStyleSheet(f"color: {TEXT2}; font-size: 11px;")
                tpl.addWidget(truck_img)
                tpl.addWidget(truck_name_lbl)
                tpl.addWidget(truck_meta_lbl)
                tpl.addStretch()
                preview_stack.addWidget(truck_page)

                sound_page = QWidget()
                spl = QVBoxLayout(sound_page)
                spl.setSpacing(6)
                sound_note = QLabel(
                    f"<span style='color:{TEXT2}'>"
                    "<b>How truck audio works</b><br>"
                    "RoadCraft uses <b>Wwise</b> (Audiokinetic). Each vehicle has "
                    "<code>vhc_&lt;name&gt;.bnk</code> (engine/events bank) and often "
                    "<code>vhc_&lt;name&gt;_streamed.zip</code> (long loops as numbered "
                    "<code>.wem</code> files).<br>"
                    "• Same controls as the main <b>Audio</b> tab: double-click Play, right-click menu<br>"
                    "• Expand <b>.zip</b> → select a <code>.wem</code> track → <b>Replace Audio</b> (needs Wwise)<br>"
                    "• Replacing whole <code>.bnk</code> banks requires another Wwise-encoded bank</span>"
                )
                sound_note.setTextFormat(Qt.TextFormat.RichText)
                sound_note.setWordWrap(True)
                spl.addWidget(sound_note)
                sound_tree = QTreeWidget()
                sound_tree.setHeaderHidden(True)
                sound_tree.setColumnCount(1)
                sound_tree.setIndentation(22)
                sound_tree.verticalScrollBar().setStyleSheet(StyleManager.SCROLLBAR_STYLE)
                sound_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                spl.addWidget(sound_tree, 1)
                sound_btn_row = QHBoxLayout()
                snd_play_btn = QPushButton("Play")
                snd_replace_btn = QPushButton("Replace Audio…")
                snd_export_btn = QPushButton("Export")
                for btn in (snd_play_btn, snd_replace_btn, snd_export_btn):
                    btn.setStyleSheet(
                        f"QPushButton {{ background: #1a1a1a; color: {TEXT}; border: 1px solid {BORDER};"
                        " border-radius: 6px; padding: 6px 12px; font-size: 11px; }"
                        f"QPushButton:hover {{ border-color: {ACCENT_C}; color: {ACCENT_C}; }}"
                    )
                    sound_btn_row.addWidget(btn)
                sound_btn_row.addStretch()
                spl.addLayout(sound_btn_row)
                preview_stack.addWidget(sound_page)

                uv_page = QWidget()
                upl = QVBoxLayout(uv_page)
                preview = QLabel("Select a UV part on the left")
                preview.setFixedSize(320, 320)
                preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
                preview.setStyleSheet(
                    f"background: #0e0e0e; border: 1px solid {BORDER}; border-radius: 8px; color: {TEXT2};"
                )
                meta_lbl = QLabel()
                meta_lbl.setWordWrap(True)
                meta_lbl.setStyleSheet(f"color: {TEXT2}; font-size: 10px;")
                upl.addWidget(preview)
                upl.addWidget(meta_lbl)
                upl.addStretch()
                preview_stack.addWidget(uv_page)

                kit_page = QWidget()
                kpl = QVBoxLayout(kit_page)
                kpl.setSpacing(6)
                kit_note = QLabel(
                    f"<span style='color:{TEXT2}'>Preview of files included when you export this truck's kit.</span>"
                )
                kit_note.setTextFormat(Qt.TextFormat.RichText)
                kpl.addWidget(kit_note)
                kit_tabs = QTabWidget()
                manifest_edit = QPlainTextEdit()
                manifest_edit.setReadOnly(True)
                readme_edit = QPlainTextEdit()
                readme_edit.setReadOnly(True)
                kit_tabs.addTab(manifest_edit, "manifest.json")
                kit_tabs.addTab(readme_edit, "README.txt")
                kpl.addWidget(kit_tabs, 1)
                load_kit_btn = QPushButton("Load manifest from exported folder…")
                kpl.addWidget(load_kit_btn)
                preview_stack.addWidget(kit_page)

                rlo.addWidget(preview_stack, 1)
                split.addWidget(right)
                split.setStretchFactor(0, 3)
                split.setStretchFactor(1, 2)
                split.setStretchFactor(2, 3)
                root.addWidget(split, 1)

                def _selected_truck() -> tuple[str, list[str], dict]:
                    item = truck_list.currentItem()
                    if not item:
                        return "", [], {}
                    data = item.data(Qt.ItemDataRole.UserRole) or {}
                    truck_key = data.get("truck_key", "")
                    parts = data.get("parts") or []
                    return truck_key, parts, data

                def _set_preview_mode(index: int) -> None:
                    preview_stack.setCurrentIndex(index)
                    for i, btn in enumerate(preview_btn_list):
                        btn.setChecked(i == index)

                def _refresh_truck_preview() -> None:
                    truck_key, parts, meta = _selected_truck()
                    if not truck_key:
                        truck_img.setText("Select a truck")
                        truck_img.setPixmap(QPixmap())
                        truck_name_lbl.setText("")
                        truck_meta_lbl.setText("")
                        return
                    display = meta.get("display_name") or truck_key.replace("_", " ").title()
                    truck_name_lbl.setText(display)
                    variants = meta.get("variants") or []
                    lines = [
                        f"<b>{len(parts)}</b> UV paint sheet(s) for this livery design",
                        f"Internal key: <code>{truck_key}</code>",
                    ]
                    if meta.get("truck_id"):
                        lines.append(f"Game ID: <code>{meta['truck_id']}</code>")
                    if len(variants) > 1:
                        lines.append(
                            "Variants: " + ", ".join(f"<i>{v}</i>" for v in variants[:4])
                            + ("…" if len(variants) > 4 else "")
                        )
                    snd_count = len(self._resolve_truck_sounds(truck_key, meta.get("truck_id")))
                    if snd_count:
                        lines.append(f"<b>{snd_count}</b> sound bank(s) — see <b>Audio</b> tab to preview")
                    truck_meta_lbl.setText("<br>".join(lines))
                    icon_pm = self._truck_display_icon(meta, catalog)
                    if icon_pm and not icon_pm.isNull():
                        truck_img.setText("")
                        truck_img.setPixmap(icon_pm.scaled(
                            360, 200, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        ))
                    else:
                        truck_img.setPixmap(QPixmap())
                        truck_img.setText(display)

                def _refresh_sound_list() -> None:
                    sound_tree.clear()
                    truck_key, _, meta = _selected_truck()
                    if not truck_key:
                        QTreeWidgetItem(sound_tree, ["Select a truck"])
                        return
                    entries = self._resolve_truck_sounds(truck_key, meta.get("truck_id"))
                    if not entries:
                        hint = QTreeWidgetItem([
                            "No vhc_* bank matched for this truck",
                        ])
                        hint.setToolTip(0, (
                            "RoadCraft only ships ~46 engine sound families for 100+ vehicles.\n"
                            "Many trucks reuse another vehicle's vhc_* bank.\n"
                            "This one may share audio not linked by name — check the main Audio tab."
                        ))
                        sound_tree.addTopLevelItem(hint)
                        return
                    for entry in entries:
                        fname = entry["path"].split("/")[-1]
                        shared = entry.get("shared_audio")
                        if entry["ext"] == ".zip":
                            label = f"{fname}  (streamed)"
                        else:
                            label = f"{fname}  ({entry['size'] // 1024} KB)"
                        if shared:
                            label += "  [shared family bank]"
                        item = QTreeWidgetItem([label])
                        if shared:
                            item.setToolTip(
                                0,
                                f"Game reuses vhc_{entry['sound_key']} for several vehicles — "
                                "replacing this bank affects all trucks using it.",
                            )
                        item.setData(0, Qt.ItemDataRole.UserRole, (
                            entry["pak"], entry["path"], entry["ext"],
                        ))
                        if entry["ext"] == ".zip":
                            item.setChildIndicatorPolicy(
                                QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator,
                            )
                        sound_tree.addTopLevelItem(item)

                def _kit_sound_item() -> QTreeWidgetItem | None:
                    item = sound_tree.currentItem()
                    if not item or not item.data(0, Qt.ItemDataRole.UserRole):
                        return None
                    return item

                def _kit_sound_action(action) -> None:
                    item = _kit_sound_item()
                    if not item:
                        QMessageBox.information(
                            dlg, "Sounds",
                            "Select a sound bank or .wem track first.\n"
                            "Expand a .zip to pick individual tracks.",
                        )
                        return
                    action(item)

                def _refresh_kit_preview() -> None:
                    truck_key, parts, meta = _selected_truck()
                    if not truck_key:
                        manifest_edit.clear()
                        readme_edit.clear()
                        return
                    manifest_edit.setPlainText(
                        self._draft_livery_kit_manifest(truck_key, parts, design, catalog)
                    )
                    readme_edit.setPlainText(
                        self._draft_livery_kit_readme(truck_key, parts, design, catalog)
                    )

                def _reload_part_list() -> None:
                    truck_key, parts, meta = _selected_truck()
                    display = meta.get("display_name") or truck_key.replace("_", " ").title()
                    parts_hdr.setText(f"<b>UV parts</b> — {display}")
                    list_w.clear()
                    for vfs in parts:
                        part = self._livery_part_short_name(vfs, truck_key)
                        item = QListWidgetItem(f"{part}\n2048×2048")
                        item.setData(Qt.ItemDataRole.UserRole, vfs)
                        list_w.addItem(item)
                    list_w.setCurrentRow(-1)
                    _refresh_truck_preview()
                    _refresh_sound_list()
                    _refresh_kit_preview()
                    _set_preview_mode(0)

                def _current_vfs() -> str | None:
                    item = list_w.currentItem()
                    return item.data(Qt.ItemDataRole.UserRole) if item else None

                def _refresh_uv_preview() -> None:
                    vfs = _current_vfs()
                    truck_key, _, _ = _selected_truck()
                    if not vfs:
                        preview.setText("Select a UV part on the left")
                        preview.setPixmap(QPixmap())
                        meta_lbl.setText("")
                        return
                    part = self._livery_part_short_name(vfs, truck_key)
                    meta_lbl.setText(f"<b>{part}</b><br><code>{vfs}</code>")
                    pil = load_pct_vfs_pil(vfs, game)
                    if not pil:
                        preview.setText("Cannot decode")
                        preview.setPixmap(QPixmap())
                        return
                    pm = pil_to_pixmap(pil)
                    if pm and not pm.isNull():
                        preview.setPixmap(pm.scaled(
                            320, 320, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        ))
                    else:
                        preview.setText("Cannot decode")

                def _on_part_selected() -> None:
                    _refresh_uv_preview()
                    if _current_vfs():
                        _set_preview_mode(2)

                def _filter_trucks(text: str) -> None:
                    q = text.strip().lower()
                    for i in range(truck_list.count()):
                        item = truck_list.item(i)
                        data = item.data(Qt.ItemDataRole.UserRole) or {}
                        hay = " ".join([
                            data.get("display_name", ""),
                            data.get("truck_key", ""),
                            data.get("truck_id", "") or "",
                        ]).lower()
                        item.setHidden(bool(q) and q not in hay)

                def _load_kit_from_folder() -> None:
                    folder = QFileDialog.getExistingDirectory(dlg, "Select exported truck kit folder")
                    if not folder:
                        return
                    base = Path(folder)
                    manifest_path = base / "manifest.json"
                    readme_path = base / "README.txt"
                    if manifest_path.is_file():
                        try:
                            manifest_edit.setPlainText(manifest_path.read_text(encoding="utf-8"))
                        except OSError as exc:
                            QMessageBox.warning(dlg, "Load kit", str(exc))
                    if readme_path.is_file():
                        try:
                            readme_edit.setPlainText(readme_path.read_text(encoding="utf-8"))
                        except OSError:
                            pass
                    if manifest_path.is_file() or readme_path.is_file():
                        _set_preview_mode(3)
                        kit_tabs.setCurrentIndex(0 if manifest_path.is_file() else 1)
                    else:
                        QMessageBox.information(
                            dlg, "Load kit",
                            "No manifest.json or README.txt found in that folder.",
                        )

                def _export_truck_kit() -> None:
                    truck_key, parts, meta = _selected_truck()
                    if not parts:
                        return
                    display = meta.get("display_name") or truck_key.replace("_", " ").title()
                    folder = QFileDialog.getExistingDirectory(dlg, "Choose folder for truck UV kit")
                    if not folder:
                        return
                    kit_dir = Path(folder) / f"livery_d{design:02d}_{truck_key}"
                    ok, fail = self._export_livery_truck_kit(truck_key, parts, kit_dir, design, game)
                    QMessageBox.information(
                        dlg, "Truck kit exported",
                        f"<b>{display}</b><br><br>"
                        f"Folder:<br><code>{kit_dir}</code><br><br>"
                        f"• {ok} UV PNG(s) (2048×2048)<br>"
                        f"• UV_OVERVIEW.png (all parts on one sheet)<br>"
                        f"• README.txt + manifest.json<br>"
                        + (f"<br>{fail} export(s) failed." if fail else "")
                        + "<br><br>Edit PNGs, then <b>Import truck kit</b> with this folder.",
                    )
                    manifest_path = kit_dir / "manifest.json"
                    if manifest_path.is_file():
                        try:
                            manifest_edit.setPlainText(manifest_path.read_text(encoding="utf-8"))
                        except OSError:
                            pass
                    readme_path = kit_dir / "README.txt"
                    if readme_path.is_file():
                        try:
                            readme_edit.setPlainText(readme_path.read_text(encoding="utf-8"))
                        except OSError:
                            pass
                    _set_preview_mode(3)

                def _import_truck_kit() -> None:
                    truck_key, parts, meta = _selected_truck()
                    if not parts:
                        return
                    display = meta.get("display_name") or truck_key.replace("_", " ").title()
                    folder = QFileDialog.getExistingDirectory(
                        dlg, "Select truck kit folder (with edited PNGs)",
                    )
                    if not folder:
                        return
                    if QMessageBox.question(
                        dlg, "Import truck kit",
                        f"Import edited PNGs for <b>{display}</b>?<br><br>"
                        f"Folder: <code>{folder}</code><br><br>"
                        "Only PNG files matching exported names are applied.<br>"
                        "<b>Close RoadCraft</b> before continuing.",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    ) != QMessageBox.StandardButton.Yes:
                        return
                    if not confirm_game_closed(dlg):
                        return
                    ok, skip, errors = self._import_livery_truck_kit(Path(folder), parts, game)
                    summary = f"Applied {ok} UV sheet(s)."
                    if skip:
                        summary += f" Skipped {skip} (no matching PNG in folder)."
                    if errors:
                        summary += "\n\nErrors:\n" + "\n".join(errors[:8])
                        if len(errors) > 8:
                            summary += f"\n… and {len(errors) - 8} more"
                    if ok:
                        QMessageBox.information(dlg, "Import complete", summary)
                        _refresh_uv_preview()
                    else:
                        QMessageBox.warning(dlg, "Import failed", summary or "No files imported.")

                def _export_all_trucks() -> None:
                    folder = QFileDialog.getExistingDirectory(dlg, "Export ALL trucks for this design")
                    if not folder:
                        return
                    base = Path(folder) / f"livery_design_{design:02d}_ALL_TRUCKS"
                    total_ok, trucks = 0, 0
                    for _gid, info in by_truck.items():
                        truck_key = info["truck_key"]
                        parts = info["parts"]
                        ok, _ = self._export_livery_truck_kit(
                            truck_key, parts, base / truck_key, design, game,
                        )
                        total_ok += ok
                        trucks += 1
                    QMessageBox.information(
                        dlg, "Full design export",
                        f"Exported <b>{trucks}</b> truck kit(s) ({total_ok} UV PNGs total) to:<br>"
                        f"<code>{base}</code><br><br>"
                        "Each subfolder is one truck with UV_OVERVIEW.png + PNGs + manifest.json.",
                    )

                kit_row = QHBoxLayout()
                exp_kit_btn = QPushButton("Export truck kit")
                exp_kit_btn.setStyleSheet(
                    f"QPushButton {{ background: {ACCENT_C}; color: #000; border: none;"
                    " border-radius: 6px; padding: 8px 16px; font-weight: bold; }"
                )
                exp_kit_btn.clicked.connect(_export_truck_kit)
                imp_kit_btn = QPushButton("Import truck kit")
                imp_kit_btn.clicked.connect(_import_truck_kit)
                exp_all_btn = QPushButton("Export all trucks…")
                exp_all_btn.clicked.connect(_export_all_trucks)
                kit_row.addWidget(exp_kit_btn)
                kit_row.addWidget(imp_kit_btn)
                kit_row.addWidget(exp_all_btn)
                kit_row.addStretch()
                root.addLayout(kit_row)

                close_btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
                close_btns.rejected.connect(dlg.reject)
                root.addWidget(close_btns)

                preview_btns.idClicked.connect(_set_preview_mode)
                truck_search.textChanged.connect(_filter_trucks)
                truck_list.currentItemChanged.connect(lambda *_: _reload_part_list())
                list_w.currentItemChanged.connect(lambda *_: _on_part_selected())
                load_kit_btn.clicked.connect(_load_kit_from_folder)
                sound_tree.itemExpanded.connect(self._on_sound_expand)
                sound_tree.itemDoubleClicked.connect(self._play_sound)
                sound_tree.customContextMenuRequested.connect(
                    lambda pos: self._sound_context_menu_at(sound_tree, pos, dlg),
                )
                snd_play_btn.clicked.connect(lambda: _kit_sound_action(self._play_sound))
                snd_replace_btn.clicked.connect(lambda: _kit_sound_action(self._replace_sound_file))
                snd_export_btn.clicked.connect(lambda: _kit_sound_action(self._export_sound_file))

                if truck_list.count():
                    truck_list.setCurrentRow(0)
                else:
                    _reload_part_list()

                dlg.exec()

            def _change_livery_style(self, key: str, entry: dict) -> None:
                """One image → truck parts + garage thumbnail for this livery design."""
                icon = entry.get("icon", "")

                game = self._get_game_root()
                if not game:
                    QMessageBox.warning(self, "Livery Style", "Set the game folder first.")
                    return

                try:
                    import ispc_texcomp  # noqa: F401 — BC7 liveries require this
                except ImportError:
                    QMessageBox.critical(
                        self, "Livery Style",
                        "Missing dependency: ispc-texcomp\n\n"
                        "Run in the viewer folder:\n  pip install -r requirements.txt",
                    )
                    return

                try:
                    design, suffix, parts, design_name = self._collect_livery_replace_targets(icon, game)
                except Exception as exc:
                    QMessageBox.warning(self, "Livery Style", str(exc))
                    return

                truck_count = sum(1 for p in parts if p.startswith("pct/"))
                ui_count = len(parts) - truck_count

                if QMessageBox.question(
                    self, "Change Livery Image",
                    f"<b>{design_name}</b>  (palette slot #{design})\n\n"
                    "Liveries are <b>pictures</b> (stripes/logos), not RGB colors.\n"
                    f"Your image replaces:\n"
                    f"• <b>{truck_count}</b> truck textures (<code>{suffix}</code>)\n"
                    f"• <b>{ui_count}</b> garage thumbnail(s)\n\n"
                    "<b>Requirements for 100% working result:</b>\n"
                    "1. Close <b>RoadCraft</b> completely before continuing\n"
                    "2. Use a square image (PNG/JPG) — auto-resized to 2048×2048 on trucks\n"
                    "3. In-game, pick this <b>exact livery slot</b> in the garage\n"
                    "4. If the game crashes, use <b>Restore PAK</b> from pak_backups/\n\n"
                    "Continue?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
                if not confirm_game_closed(self):
                    return

                image_path, _ = QFileDialog.getOpenFileName(
                    self, f"Livery style image — {design_name}",
                    "", "Images (*.png *.jpg *.jpeg *.tga *.bmp *.webp);;All files (*)",
                )
                if not image_path:
                    return

                from lib.pak_textures import replace_textures_batch

                self._colors_quiesce_pak_readers()
                self._clear_texture_caches()
                self._replacing = True
                self.media_bar.setFixedHeight(52)

                try:
                    # Encoding + PAK patching run on a worker thread; the dialog shows
                    # progress and offers Cancel (checked between textures).
                    ok_count, total, failures, detail = run_task(
                        self, "Change Livery Image", "Preparing…",
                        replace_textures_batch, sorted(parts), image_path, game,
                        progress_arg="progress_cb", cancel_arg="cancel_cb",
                    )
                finally:
                    self._replacing = False
                    self._clear_texture_caches()
                    self.media_bar.setFixedHeight(0)

                if "Canceled" in detail and ok_count == 0:
                    self.statusBar().showMessage("Livery replace canceled")
                    QMessageBox.information(self, "Canceled", detail)
                    return

                summary = f"Applied style to {ok_count}/{total} textures."
                if detail:
                    summary += f"\n\n{detail}"
                if failures:
                    fail_lines = "\n".join(f"• {n}: {r}" for n, r in failures[:20])
                    if len(failures) > 20:
                        fail_lines += f"\n... and {len(failures) - 20} more"
                    summary += f"\n\nSome failed:\n{fail_lines}"
                if ok_count:
                    QMessageBox.information(
                        self, "Livery Style Updated",
                        summary
                        + f"\n\nIn garage, select livery slot <b>#{design}</b> "
                        f"(icon: {icon}).\n"
                        "If trucks look unchanged, you picked a different slot.",
                    )
                    self.statusBar().showMessage(
                        f"Livery #{design}: {ok_count} textures ({truck_count} truck + {ui_count} UI)"
                    )
                else:
                    QMessageBox.critical(self, "Livery Style Failed", summary)

            def _livery_tint_dialog(self, key: str, entry: dict) -> tuple[list, str] | None:
                """Edit all 3 static default tint colors for a livery (layer0/1/2)."""
                from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QComboBox, QTabWidget

                from app.mixins.colors.color_picker import build_rgb_color_picker

                layers = list(entry.get("layers") or [(entry["r"], entry["g"], entry["b"])] * 3)
                dlg = QDialog(self)
                dlg.setWindowTitle(f"Livery tints — {entry.get('icon') or key}")
                dlg.setModal(True)
                dlg.setMinimumWidth(460)
                dlg.setStyleSheet(
                    f"QDialog {{ background: {CARD}; color: {TEXT}; }}"
                    f"QLabel {{ color: {TEXT}; background: transparent; border: none; }}"
                    f"QComboBox {{ background: #1e1e1e; color: {TEXT}; border: 1px solid {BORDER};"
                    " border-radius: 6px; padding: 4px 10px; min-height: 30px; }"
                    f"QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 8px;"
                    " background: #141414; top: -1px; }"
                    f"QTabBar::tab {{ background: #1a1a1a; color: {TEXT2}; padding: 8px 18px;"
                    f" border: 1px solid {BORDER}; border-bottom: none;"
                    " border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px;"
                    " font-size: 11px; font-weight: 600; }"
                    f"QTabBar::tab:selected {{ background: #141414; color: {ACCENT_C};"
                    f" border-color: {BORDER}; }}"
                    f"QTabBar::tab:hover:!selected {{ color: {TEXT}; }}"
                )
                lo = QVBoxLayout(dlg)
                lo.setSpacing(12)
                lo.setContentsMargins(22, 22, 22, 18)

                cur_mat = entry.get("material", "default_cc")
                title = QLabel(f"<b>{entry.get('icon') or key}</b> — stripe tint colors")
                title.setTextFormat(Qt.TextFormat.RichText)
                lo.addWidget(title)

                hint = QLabel(
                    "Each livery has <b>3 default tint colors</b> (one per stripe layer) plus a "
                    "<b>paint finish</b>. Click a swatch or <b>Pick color…</b> for the full picker. "
                    "Change the stripe <b>pattern image</b> separately via the Image button."
                )
                hint.setWordWrap(True)
                hint.setStyleSheet(f"color: {TEXT2}; font-size: 10px; line-height: 1.35;")
                lo.addWidget(hint)

                combo_preview = QWidget()
                combo_preview.setStyleSheet(
                    f"background: #101010; border: 1px solid {BORDER}; border-radius: 10px;"
                )
                combo_lo = QHBoxLayout(combo_preview)
                combo_lo.setContentsMargins(10, 10, 10, 10)
                combo_lo.setSpacing(6)
                stripe_labels: list[QLabel] = []
                for i, (r, g, b) in enumerate(layers[:3]):
                    col = QVBoxLayout()
                    col.setSpacing(4)
                    sw = QFrame()
                    sw.setFixedHeight(36)
                    sw.setStyleSheet(
                        f"QFrame {{ background: rgb({r},{g},{b}); border-radius: 6px; border: none; }}"
                    )
                    lbl = QLabel(f"Layer {i}")
                    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    lbl.setStyleSheet(f"color: {TEXT2}; font-size: 9px; font-weight: 600;")
                    col.addWidget(sw)
                    col.addWidget(lbl)
                    combo_lo.addLayout(col, 1)
                    stripe_labels.append(sw)
                lo.addWidget(combo_preview)

                finish_row = QFormLayout()
                finish_row.setSpacing(8)
                mat_combo = QComboBox()
                for fid, label, _desc in PAINT_FINISHES:
                    mat_combo.addItem(f"{label}  ({fid})", fid)
                mat_combo.setCurrentIndex(
                    next((i for i, (fid, _, _) in enumerate(PAINT_FINISHES) if fid == cur_mat), 0)
                )
                finish_help = QLabel(_PAINT_FINISH_BY_ID.get(cur_mat, ("", ""))[1])
                finish_help.setWordWrap(True)
                finish_help.setStyleSheet(f"color: {TEXT2}; font-size: 10px;")
                mat_combo.currentIndexChanged.connect(
                    lambda: finish_help.setText(
                        _PAINT_FINISH_BY_ID.get(mat_combo.currentData(), ("", ""))[1]
                    )
                )
                finish_row.addRow("Paint finish", mat_combo)
                finish_row.addRow("", finish_help)
                lo.addLayout(finish_row)

                tabs = QTabWidget()
                pickers: list = []

                def _sync_combo_stripes() -> None:
                    for i, picker in enumerate(pickers):
                        if i < len(stripe_labels):
                            r, g, b = picker.get_rgb()
                            stripe_labels[i].setStyleSheet(
                                f"QFrame {{ background: rgb({r},{g},{b});"
                                " border-radius: 6px; border: none; }"
                            )

                for i, (r, g, b) in enumerate(layers[:3]):
                    tab = QWidget()
                    tab_lo = QVBoxLayout(tab)
                    tab_lo.setContentsMargins(14, 14, 14, 10)
                    picker = build_rgb_color_picker(
                        tab, r, g, b,
                        preview_height=80,
                        pick_title=f"Layer {i} tint — {entry.get('icon') or key}",
                        on_changed=lambda *_a: _sync_combo_stripes(),
                    )
                    tab_lo.addWidget(picker.widget)
                    tabs.addTab(tab, f"Layer {i}")
                    pickers.append(picker)

                lo.addWidget(tabs)

                btns = QDialogButtonBox(
                    QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                )
                btns.button(QDialogButtonBox.StandardButton.Ok).setStyleSheet(
                    f"QPushButton {{ background: {ACCENT_C}; color: #000; border: none;"
                    " border-radius: 8px; padding: 7px 20px; font-weight: 700; }"
                )
                btns.button(QDialogButtonBox.StandardButton.Cancel).setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {TEXT2}; border: 1px solid {BORDER};"
                    " border-radius: 8px; padding: 7px 20px; }"
                )
                btns.accepted.connect(dlg.accept)
                btns.rejected.connect(dlg.reject)
                lo.addWidget(btns)

                if dlg.exec() != QDialog.DialogCode.Accepted:
                    return None

                return [picker.get_rgb() for picker in pickers], mat_combo.currentData()
