"""PAK browser, preview, and file grid."""
from __future__ import annotations

from app.mixins._common_imports import *  # noqa: F403
from app.thumb_worker import _ColorsThumbWorker
from lib.texture_loader import decode_text_bytes


class BrowserMixin:
        def _build_preview_page(self):
            preview_page = QWidget()
            preview_page.setStyleSheet(f"background: {BG};")
            pp_lo = QVBoxLayout(preview_page)
            pp_lo.setContentsMargins(0, 0, 0, 0)
            pp_lo.setSpacing(0)

            # Edit / action toolbar
            self.edit_bar = QFrame()
            self.edit_bar.setFixedHeight(44)
            self.edit_bar.setStyleSheet(
                f"QFrame {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; }}"
            )
            eb = QHBoxLayout(self.edit_bar)
            eb.setContentsMargins(14, 0, 14, 0)
            eb.setSpacing(6)

            self.edit_btn = _small_edit_btn("Edit", _icon_edit(13, ACCENT), 'accent-outline')
            self.edit_btn.clicked.connect(self._toggle_edit)
            eb.addWidget(self.edit_btn)

            self.save_btn = _small_edit_btn("Save", _icon_save(13, "#0A0A0A"), 'primary')
            self.save_btn.clicked.connect(self._save_file)
            self.save_btn.hide()
            eb.addWidget(self.save_btn)

            self.export_btn = _small_edit_btn("Export", icon_export(13, TEXT2))
            self.export_btn.clicked.connect(self._export_current)
            eb.addWidget(self.export_btn)

            eb.addStretch()

            self.edit_status = QLabel()
            self.edit_status.setStyleSheet(
                f"color: {TEXT2}; font-size: 10px; border: none; background: transparent;"
            )
            eb.addWidget(self.edit_status)

            self.edit_bar.hide()
            pp_lo.addWidget(self.edit_bar)

            # Preview content stack
            self.preview_stack = QStackedWidget()
            self.preview_stack.setStyleSheet(f"background: {BG}; border: none;")

            # 0: image label
            self.preview_label = QLabel()
            self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.preview_label.setStyleSheet(f"background: {BG}; border: none;")
            self.preview_stack.addWidget(self.preview_label)

            # 1: text editor
            self.preview_text = QPlainTextEdit()
            self.preview_text.setReadOnly(True)
            self.preview_text.setStyleSheet(
                f"QPlainTextEdit {{ background: {BG}; color: {TEXT};"
                "border: none; font-size: 12px; padding: 12px; }"
            )
            self.preview_text.setFont(QFont('Consolas', 10))
            self.preview_stack.addWidget(self.preview_text)

            # 2: info / placeholder label
            self.preview_info = QLabel()
            self.preview_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.preview_info.setStyleSheet(
                f"color: {TEXT2}; font-size: 13px; background: {BG}; border: none;"
            )
            self.preview_stack.addWidget(self.preview_info)

            pp_lo.addWidget(self.preview_stack, 1)
            return preview_page

        def _load_paks(self):
            from app.tasks import run_task

            self.statusBar().showMessage("Scanning PAKs...")
            # Indexing reads every PAK's directory: do it off the UI thread.
            index = run_task(self, "Loading", "Scanning game PAKs…", build_index)
            self.index, self.font_index = self._separate_fonts(index)
            self.cat_list.blockSignals(True)
            # Drop categories from a previous game folder (avoids duplicates).
            self.cat_list.clear()
            self.current_cat = None
            self.current_items = []
            for cat_name in self._sorted_texture_categories():
                display = self._texture_category_label(cat_name)
                count = len(self.index[cat_name])
                item = QListWidgetItem(f"{display}  ({count})")
                item.setData(Qt.ItemDataRole.UserRole, cat_name)
                self.cat_list.addItem(item)
            self.cat_list.blockSignals(False)
            total = sum(len(v) for v in self.index.values())
            self.statusBar().showMessage(f"Loaded {total:,} images in {len(self.index)} categories")
            if self.cat_list.count() > 0:
                self.cat_list.setCurrentRow(0)
            else:
                self._apply_filter()  # empty index: clear the grid from the old folder
            QTimer.singleShot(100, self._load_file_tree)
            QTimer.singleShot(200, self._warm_pct_cache)

        def _warm_pct_cache(self):
            """Pre-build mip index so the first PCT page opens faster."""
            root = get_game_root()
            if not root:
                return
            from lib.pak_textures import build_mip_index
            from app.tasks import run_task

            self.statusBar().showMessage("Indexing PCT mips…")
            run_task(self, "Loading", "Indexing texture mips…", build_mip_index, root)
            if getattr(self, "_view_mode", "") == "categories":
                self.statusBar().showMessage("Ready")

        def _load_file_tree(self):
            from app.tasks import run_task

            self.statusBar().showMessage("Scanning file tree...")
            self.file_tree_data = run_task(self, "Loading", "Scanning file tree…", scan_all_files)
            self.file_tree.load_data(self.file_tree_data)
            self.statusBar().showMessage("Ready")
            if hasattr(self, '_view_mode') and self._view_mode == 'sounds':
                self._update_sounds()

        def _on_cat_changed(self, row):
            if row < 0:
                return
            item = self.cat_list.item(row)
            self.current_cat = item.data(Qt.ItemDataRole.UserRole)
            self.current_items = self.index.get(self.current_cat, [])
            self._grid_page = 0
            self._apply_filter()

        def _on_search(self, text):
            self._grid_page = 0
            self._apply_filter()

        def _grid_uses_pages(self, cat, total_in_cat: int, q: str) -> bool:
            return (
                not q
                and cat in HEAVY_IMAGE_CATEGORIES
                and total_in_cat >= IMAGE_GRID_PAGE_MIN
            )

        def _grid_page_count(self, total_in_cat: int) -> int:
            return max(1, (total_in_cat + IMAGE_GRID_PAGE_SIZE - 1) // IMAGE_GRID_PAGE_SIZE)

        def _update_grid_pagination(self, cat, q: str, total_in_cat: int) -> None:
            bar = getattr(self, "grid_page_bar", None)
            if bar is None:
                return
            if not self._grid_uses_pages(cat, total_in_cat, q):
                bar.setVisible(False)
                return
            pages = self._grid_page_count(total_in_cat)
            page = max(0, min(self._grid_page, pages - 1))
            self._grid_page = page
            start = page * IMAGE_GRID_PAGE_SIZE + 1
            end = min((page + 1) * IMAGE_GRID_PAGE_SIZE, total_in_cat)
            self.grid_page_lbl.setText(f"{start:,}–{end:,}  ·  {page + 1}/{pages}")
            self.grid_prev_btn.setEnabled(page > 0)
            self.grid_next_btn.setEnabled(page < pages - 1)
            bar.setVisible(True)

        def _grid_page_prev(self):
            if self._grid_page > 0:
                self._grid_page -= 1
                self._apply_filter()

        def _grid_page_next(self):
            self._grid_page += 1
            self._apply_filter()

        def _apply_filter(self):
            from app.tasks import is_task_running

            if is_task_running():
                # Never start a thumbnail reader while a PAK is being rewritten.
                QTimer.singleShot(400, self._apply_filter)
                return
            q = self.search_input.text().lower().strip()
            total_in_cat = len(self.current_items)
            cat = getattr(self, "current_cat", None)

            if q:
                matched = [(n, p) for n, p in self.current_items if q in n.lower()]
            else:
                matched = list(self.current_items)

            if q:
                self.filtered_items = matched[:IMAGE_GRID_MAX_DISPLAY]
                if not matched:
                    self.statusBar().showMessage(
                        f"No matches for \"{q}\" in {self._texture_category_label(cat or '')} "
                        f"({total_in_cat:,} items) — clear search to browse pages"
                    )
                elif len(matched) > IMAGE_GRID_MAX_DISPLAY:
                    self.statusBar().showMessage(
                        f"Showing {IMAGE_GRID_MAX_DISPLAY:,} of {len(matched):,} matches "
                        f"(narrow search for more)"
                    )
            elif self._grid_uses_pages(cat, total_in_cat, q):
                pages = self._grid_page_count(total_in_cat)
                page = max(0, min(self._grid_page, pages - 1))
                self._grid_page = page
                start = page * IMAGE_GRID_PAGE_SIZE
                self.filtered_items = matched[start:start + IMAGE_GRID_PAGE_SIZE]
                self.statusBar().showMessage(
                    f"Page {page + 1} of {pages} — {total_in_cat:,} total "
                    f"(search to jump, Prev/Next to browse)"
                )
            else:
                self.filtered_items = matched[:IMAGE_GRID_MAX_DISPLAY]
                if total_in_cat > len(self.filtered_items):
                    self.statusBar().showMessage(
                        f"Showing {len(self.filtered_items):,} of {total_in_cat:,}"
                    )

            self._update_grid_pagination(cat, q, total_in_cat)

            self.grid.populate(self.filtered_items)
            shown, total = len(self.filtered_items), total_in_cat
            self.status_badge.setText(f"{shown:,} / {total:,}")
            self._retire_thumb_loader()
            use_fast_thumbs = cat in HEAVY_IMAGE_CATEGORIES
            thumb_limit = IMAGE_THUMB_DECODE_BY_CAT.get(cat, IMAGE_THUMB_DECODE_MAX)
            self._loader = ThumbLoader(
                self.filtered_items,
                thumb_limit=thumb_limit if use_fast_thumbs else 0,
                preview_max_dim=IMAGE_THUMB_MAX_DIM if use_fast_thumbs else 0,
            )
            self._loader.thumb_ready.connect(self._on_thumb_ready)
            self._loader.progress.connect(self._on_load_progress)
            self._loader.finished.connect(self._on_load_finished)
            self._loader.start()

        def _on_thumb_ready(self, path, img):
            if img is None:
                self.grid.set_thumb(path, None)
                return
            if isinstance(img, QPixmap):
                pm = img
            else:
                pm = QPixmap.fromImage(img) if not img.isNull() else None
            self.grid.set_thumb(path, pm)

        def _retire_thumb_loader(self):
            """Ask the current grid ThumbLoader to stop without blocking the UI.

            The QThread is kept referenced until its ``finished`` signal, then
            deleteLater() — dropping a running QThread aborts the process.
            """
            old = getattr(self, '_loader', None)
            self._loader = None
            if old is None:
                return
            try:
                old.quit_now()
                for sig in (old.thumb_ready, old.progress, old.finished):
                    try:
                        sig.disconnect()
                    except (TypeError, RuntimeError):
                        pass  # nothing connected
                retired = self.__dict__.setdefault('_retired_loaders', [])
                retired.append(old)
                old.finished.connect(lambda ld=old: self._release_thumb_loader(ld))
                if not old.isRunning():
                    self._release_thumb_loader(old)
            except RuntimeError:
                pass  # underlying QThread already deleted

        def _release_thumb_loader(self, loader):
            retired = getattr(self, '_retired_loaders', [])
            if loader in retired:
                retired.remove(loader)
                loader.deleteLater()

        def _locate_in_files(self, path, name):
            """Switch to Files tab and search for this texture's file."""
            self._set_view('Files')
            from lib.texture_loader import PCTVFS_PREFIX, PAKIMG_PREFIX
            if path.startswith(PCTVFS_PREFIX):
                search = path[len(PCTVFS_PREFIX):].split('/')[-1]
            elif path.startswith(PAKIMG_PREFIX):
                search = path.split(':', 2)[-1].split('/')[-1]
            else:
                search = name.replace('.texture', '')
            self.file_tree.search.setText(search)

        def _texture_category_label(self, cat_name: str) -> str:
            from app.constants import IMAGE_CATEGORY_LABELS
            if cat_name in IMAGE_CATEGORY_LABELS:
                return IMAGE_CATEGORY_LABELS[cat_name]
            if cat_name.startswith('package_'):
                return cat_name.replace('package_', '').replace('_', ' ').title()
            return cat_name.replace('_', ' ').title()

        def _sorted_texture_categories(self) -> list[str]:
            pct_rank = {name: i for i, name in enumerate(PCT_CATEGORY_ORDER)}

            def sort_key(cat: str) -> tuple:
                if cat.startswith('package_'):
                    return (0, cat)
                if cat.startswith('pct_'):
                    return (1, pct_rank.get(cat, 199), cat)
                if cat == 'images_raw':
                    return (2, cat)
                if cat in ('bsvg', 'font_main', 'fonts'):
                    return (3, cat)
                return (4, cat)
            return sorted(self.index.keys(), key=sort_key)

        def _separate_fonts(self, index):
            font_cats = {}
            texture_cats = {}
            for cat, items in index.items():
                if cat in ('font_main', 'fonts'):
                    font_cats[cat] = items
                else:
                    texture_cats[cat] = items
            return texture_cats, font_cats

        def _clear_preview(self):
            self.preview_text.setPlainText("")
            self.preview_stack.setCurrentIndex(2)
            self.preview_info.setText("Select a file to preview")
            self.edit_bar.hide()

        def _on_tree_item(self, current, previous):
            if not current:
                return
            if getattr(self, '_replacing', False):
                return
            data = current.data(0, Qt.ItemDataRole.UserRole)
            if not data or data[0] != 'file':
                return

            pak_name, file_path = data[1], data[2]
            fname = file_path.split('/')[-1]

            self.content_stack.setCurrentIndex(1)
            self._clear_preview()
            self.preview_info.setText(f"Loading  {file_path}...")

            raw = read_file(pak_name, file_path)
            if raw is None:
                self.preview_info.setText(f"Cannot read: {file_path}")
                return
            self._current_view_raw = raw

            from lib.texture_loader import detect_file_type, is_binary_data, decode_pct
            file_type = detect_file_type(raw, file_path)

            self._current_view_path = file_path
            self.edit_bar.show()
            self.save_btn.hide()
            self.edit_btn.hide()
            self.export_btn.show()
            self.edit_status.setText("")

            preview_pm = None

            import re
            
            if file_type == 'texture':
                # Build path_key matching build_index() — strip ONLY the .asset DIR, not from all dir names
                # Entry: .../name.asset/name.texture.asset  →  path_key: .../name
                parts = file_path.split('/')
                path_key = '/'.join(parts[:-1])  # .../name.asset
                if path_key.endswith('.asset'):
                    path_key = path_key[:-6]  # .../name (remove .asset)
                pm = get_texture_pixmap(path_key)
                if not pm:
                    # Fallback: try removing .asset from filename only
                    name_part = fname.replace('.texture.asset', '')
                    dir_part = '/'.join(parts[:-2]) if len(parts) > 2 else ''
                    path_key2 = f"{dir_part}/{name_part}" if dir_part else name_part
                    pm = get_texture_pixmap(path_key2)
                if pm:
                    preview_pm = pm
                    self.preview_info.setText(f"Texture  —  {pm.width()} x {pm.height()} px")
                else:
                    self.preview_info.setText(f"Cannot decode texture: {file_path}")

            elif file_type == 'texture_pct':
                pil_img = decode_pct(raw)
                if pil_img:
                    preview_pm = pil_to_pixmap(pil_img)
                    if preview_pm:
                        self.preview_info.setText(f"PCT  —  {pil_img.width} x {pil_img.height} px")
                    else:
                        self.preview_info.setText(f"Cannot decode PCT: {file_path}")
                else:
                    self.preview_info.setText(f"Cannot decode PCT: {file_path}")

            elif file_type == 'bsvg':
                qimg = bsvg_to_qimage(file_path)
                if qimg:
                    preview_pm = QPixmap.fromImage(qimg)
                    self.preview_info.setText(f"BSVG Icon  —  {qimg.width()} x {qimg.height()} px")
                else:
                    self.preview_info.setText(f"Cannot decode BSVG: {file_path}")

            elif file_type == 'font':
                qimg = QImage(256, 64, QImage.Format.Format_ARGB32)
                qimg.fill(QColor(20, 20, 20, 255))
                p = QPainter(qimg)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setPen(QColor(ACCENT_C))
                p.setFont(QFont('Segoe UI', 10))
                p.drawText(
                    qimg.rect(),
                    int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap),
                    fname,
                )
                p.end()
                preview_pm = QPixmap.fromImage(qimg)
                self.preview_info.setText(f"Font file  —  {fname}")

            elif file_type == 'image':
                from PyQt6.QtGui import QImageReader
                from PyQt6.QtCore import QBuffer, QByteArray
                reader = QImageReader()
                buf = QBuffer()
                buf.setData(QByteArray(raw))
                reader.setDevice(buf)
                qimg = reader.read()
                if qimg and not qimg.isNull():
                    preview_pm = QPixmap.fromImage(qimg)
                    self.preview_info.setText(f"Image  —  {qimg.width()} x {qimg.height()} px")
                else:
                    self.preview_info.setText(f"Cannot decode image: {fname}")

            if preview_pm:
                max_d = 512
                if preview_pm.width() > max_d or preview_pm.height() > max_d:
                    preview_pm = preview_pm.scaled(
                        max_d, max_d,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                self.preview_label.setPixmap(preview_pm)
                self.preview_stack.setCurrentIndex(0)
                return

            elif file_type == 'text':
                # UTF-8, UTF-16 only with a BOM, else cp1252/latin-1 (round-trips on save).
                text, enc_codec, enc_label = decode_text_bytes(raw)
                
                # If this is a text file that links to a BSVG bytecode blob, try to render it!
                if file_path.endswith('.svg.asset'):
                    bsvg_match = re.search(r'bytecodeBlob:\s*(\S+\.bsvg)', text)
                    if bsvg_match:
                        # Find the actual .bsvg file path
                        bsvg_name = bsvg_match.group(1)
                        # We know bsvg paths in default_other.pak usually start with svg/
                        parts = file_path.split('/')
                        bsvg_full_path = '/'.join(parts[:-1]) + '/' + bsvg_name
                        
                        qimg = bsvg_to_qimage(bsvg_full_path)
                        if qimg:
                            preview_pm = QPixmap.fromImage(qimg)
                            self.preview_info.setText(f"BSVG Icon (Linked)  —  {qimg.width()} x {qimg.height()} px")
                        else:
                            self.preview_info.setText(f"Cannot decode linked BSVG: {bsvg_full_path}")
                        
                        if preview_pm:
                            max_d = 512
                            if preview_pm.width() > max_d or preview_pm.height() > max_d:
                                preview_pm = preview_pm.scaled(
                                    max_d, max_d,
                                    Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation,
                                )
                            self.preview_label.setPixmap(preview_pm)
                            self.preview_stack.setCurrentIndex(0)
                            return
                
                self.preview_text.setPlainText(text)
                self.preview_stack.setCurrentIndex(1)
                self.preview_text.setReadOnly(True)
                self.edit_btn.show()
                self.save_btn.hide()
                self._current_edit_data = (pak_name, file_path, raw, enc_codec)
                self.edit_status.setText(f"{len(raw):,} bytes  —  {enc_label}  —  read-only")
                self.preview_info.setText(f"{fname}  —  {len(raw):,} bytes  —  {enc_label}")
            else:
                hex_lines = [
                    f"Binary file: {fname}",
                    f"Size: {len(raw):,} bytes  |  Type: {file_type}",
                    "",
                ]
                for i in range(0, min(len(raw), 2048), 16):
                    chunk = raw[i:i+16]
                    h = ' '.join(f'{b:02x}' for b in chunk)
                    a = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
                    hex_lines.append(f"{i:08x}:  {h:48}  {a}")
                self.preview_text.setPlainText('\n'.join(hex_lines))
                self.preview_stack.setCurrentIndex(1)
                self.preview_text.setReadOnly(True)
                self.edit_btn.hide()
                self.edit_status.setText(f"Binary  —  {len(raw):,} bytes")
                self.preview_info.setText(f"{fname}  —  {len(raw):,} bytes")

        def _on_load_progress(self, cur, tot):
            self._progress_bar.setVisible(True)
            self._progress_bar.setMaximum(tot)
            self._progress_bar.setValue(cur)
            self.statusBar().showMessage(f"Loading thumbnails  {cur} / {tot}...")

        def _on_load_finished(self):
            self._progress_bar.setVisible(False)
            self.statusBar().showMessage("Ready")

        def _on_selection(self, paths):
            self.statusBar().showMessage(f"{len(paths)} selected" if paths else "Ready")

        def _show_preview(self, path, name):
            self.preview.show_image(path, name)
