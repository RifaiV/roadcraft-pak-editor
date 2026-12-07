"""Sound browser and media player."""
from __future__ import annotations

from app.mixins._common_imports import *  # noqa: F403
from lib.safe_paths import private_temp_path, safe_join


class SoundMixin:
        def _build_sound_page(self):
            sound_page = QWidget()
            sound_page.setStyleSheet(f"background: {BG};")
            sound_lo = QVBoxLayout(sound_page)
            sound_lo.setContentsMargins(0, 0, 0, 0)
            sound_lo.setSpacing(0)

            # Header
            snd_hdr = QFrame()
            snd_hdr.setObjectName("soundHdr")
            snd_hdr.setFixedHeight(56)
            snd_hdr.setStyleSheet(
                f"QFrame#soundHdr {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; }}"
            )
            sh = QHBoxLayout(snd_hdr)
            sh.setContentsMargins(20, 0, 20, 0)
            sh.setSpacing(10)

            lbl = QLabel("Audio Studio")
            lbl.setStyleSheet(
                f"color: {TEXT}; font-size: 14px; font-weight: 700;"
                "background: transparent; border: none;"
            )
            sub = QLabel("Double-click or click Play to listen")
            sub.setStyleSheet(
                f"color: {TEXT2}; font-size: 11px; background: transparent; border: none;"
            )
            sh.addWidget(lbl)
            sh.addSpacing(6)
            sh.addWidget(sub)
            sh.addStretch(1)

            self.sound_search = QLineEdit()
            self.sound_search.setPlaceholderText("Filter audio banks & tracks…")
            self.sound_search.setClearButtonEnabled(True)
            self.sound_search.setFixedWidth(220)
            self.sound_search.setFixedHeight(32)
            self.sound_search.setStyleSheet(
                f"QLineEdit {{ background: #17191E; color: {TEXT}; border: 1px solid {BORDER};"
                " border-radius: 6px; padding: 3px 10px; font-size: 11px; }"
                f"QLineEdit:focus {{ border-color: {ACCENT_C}; }}"
            )
            self.sound_search.textChanged.connect(self._filter_sound_tree)
            sh.addWidget(self.sound_search)

            self._snd_play_btn = _action_btn("Play", icon_play(12, "#0A0A0A"), primary=True)
            self._snd_play_btn.setFixedHeight(32)
            self._snd_play_btn.setEnabled(False)
            self._snd_play_btn.clicked.connect(self._play_selected_sound)
            sh.addWidget(self._snd_play_btn)

            self._snd_export_btn = _action_btn("Export", icon_export(12, TEXT2))
            self._snd_export_btn.setFixedHeight(32)
            self._snd_export_btn.setEnabled(False)
            self._snd_export_btn.clicked.connect(self._export_selected_sound)
            sh.addWidget(self._snd_export_btn)

            self._snd_replace_btn = _action_btn("Replace Audio", _icon_edit(12, ACCENT_C))
            self._snd_replace_btn.setFixedHeight(32)
            self._snd_replace_btn.setEnabled(False)
            self._snd_replace_btn.clicked.connect(self._replace_selected_sound)
            sh.addWidget(self._snd_replace_btn)

            sound_lo.addWidget(snd_hdr)

            self.sound_tree = QTreeWidget()
            self.sound_tree.setHeaderHidden(True)
            self.sound_tree.setColumnCount(1)
            self.sound_tree.setStyleSheet(
                f"QTreeWidget {{ background: {BG}; color: {TEXT}; border: none; font-size: 12px; outline: none; }}"
                f"QTreeWidget::item {{ padding: 8px 14px; min-height: 22px; border-bottom: 1px solid {BORDER}; color: {TEXT2}; }}"
                f"QTreeWidget::item:hover {{ background: {_accent_a(8)}; color: {TEXT}; }}"
                f"QTreeWidget::item:selected {{ background: {_accent_a(18)}; color: {ACCENT_C}; }}"
            )
            self.sound_tree.setIndentation(22)
            self.sound_tree.verticalScrollBar().setStyleSheet(StyleManager.SCROLLBAR_STYLE)
            self.sound_tree.itemDoubleClicked.connect(self._play_sound)
            self.sound_tree.itemExpanded.connect(self._on_sound_expand)
            self.sound_tree.currentItemChanged.connect(self._on_sound_selection_changed)
            self.sound_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.sound_tree.customContextMenuRequested.connect(self._sound_context_menu)
            sound_lo.addWidget(self.sound_tree, 1)
            return sound_page

        def _on_sound_selection_changed(self, current, _prev=None):
            has_data = bool(current and current.data(0, Qt.ItemDataRole.UserRole))
            for btn in (
                getattr(self, "_snd_play_btn", None),
                getattr(self, "_snd_export_btn", None),
                getattr(self, "_snd_replace_btn", None),
            ):
                if btn is not None:
                    btn.setEnabled(has_data)

        def _play_selected_sound(self):
            item = self.sound_tree.currentItem()
            if item and item.data(0, Qt.ItemDataRole.UserRole):
                self._play_sound(item)

        def _export_selected_sound(self):
            item = self.sound_tree.currentItem()
            if item and item.data(0, Qt.ItemDataRole.UserRole):
                self._export_sound_file(item)

        def _replace_selected_sound(self):
            item = self.sound_tree.currentItem()
            if item and item.data(0, Qt.ItemDataRole.UserRole):
                self._replace_sound_file(item)

        def _filter_sound_tree(self, text: str):
            q = (text or "").strip().lower()
            for i in range(self.sound_tree.topLevelItemCount()):
                top = self.sound_tree.topLevelItem(i)
                top_match = (not q) or (q in top.text(0).lower())
                child_match = False
                for c in range(top.childCount()):
                    ch = top.child(c)
                    m = (not q) or (q in ch.text(0).lower())
                    ch.setHidden(not (m or top_match))
                    if m:
                        child_match = True
                top.setHidden(not (top_match or child_match))

        def _build_media_bar(self):
            self.media_bar = QFrame()
            self.media_bar.setObjectName("mediaBar")
            self.media_bar.setFixedHeight(0)
            self.media_bar.setStyleSheet(
                f"QFrame#mediaBar {{ background: {PANEL}; border-top: 1px solid {BORDER}; }}"
            )
            media_lo = QHBoxLayout(self.media_bar)
            media_lo.setContentsMargins(16, 0, 16, 0)
            media_lo.setSpacing(10)

            # Play button
            self.m_play = QPushButton()
            self.m_play.setIcon(_make_icon(icon_play(16, "#0A0A0A")))
            self.m_play.setIconSize(QSize(16, 16))
            self.m_play.setFixedSize(36, 36)
            self.m_play.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.m_play.setCursor(Qt.CursorShape.PointingHandCursor)
            self.m_play.setStyleSheet(
                f"QPushButton {{ background: {ACCENT_C}; border: none;"
                "border-radius: 18px; }"
                "QPushButton:hover { background: #FFD633; }"
                "QPushButton:pressed { background: #C89600; }"
            )
            self.m_play.clicked.connect(self._toggle_play)
            media_lo.addWidget(self.m_play)

            # Stop button
            self.m_stop = QPushButton()
            self.m_stop.setIcon(_make_icon(icon_stop(14, TEXT2)))
            self.m_stop.setIconSize(QSize(14, 14))
            self.m_stop.setFixedSize(30, 30)
            self.m_stop.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.m_stop.setCursor(Qt.CursorShape.PointingHandCursor)
            self.m_stop.setStyleSheet(
                "QPushButton { background: transparent; border: 1px solid #333;"
                "border-radius: 15px; }"
                f"QPushButton:hover {{ border-color: {ACCENT_C}; }}"
            )
            self.m_stop.clicked.connect(self._stop_player)
            media_lo.addWidget(self.m_stop)

            # Track name
            self.m_name = QLabel("No audio playing")
            self.m_name.setStyleSheet(
                f"color: {TEXT}; font-size: 11px; border: none; background: transparent;"
                "min-width: 120px; max-width: 280px;"
            )
            media_lo.addWidget(self.m_name)

            # Time label
            self.m_time = QLabel("0:00 / 0:00")
            self.m_time.setStyleSheet(
                f"color: {TEXT2}; font-size: 11px; border: none; background: transparent; min-width: 80px;"
            )
            media_lo.addWidget(self.m_time)

            # Seek slider
            self.m_slider = QSlider(Qt.Orientation.Horizontal)
            self.m_slider.setRange(0, 1000)
            self.m_slider.setCursor(Qt.CursorShape.PointingHandCursor)
            self.m_slider.setStyleSheet(
                f"QSlider::groove:horizontal {{ background: #2A2A2A; height: 4px; border-radius: 2px; }}"
                f"QSlider::handle:horizontal {{ background: {ACCENT_C}; width: 12px; height: 12px;"
                "margin: -4px 0; border-radius: 6px; }"
                f"QSlider::sub-page:horizontal {{ background: {ACCENT_C}; border-radius: 2px; }}"
            )
            self.m_slider.sliderMoved.connect(
                lambda v: self._player.setPosition(int(v / 1000 * self._player.duration()))
                if hasattr(self, '_player') else None
            )
            media_lo.addWidget(self.m_slider, 1)

            # Volume icon + slider
            vol_icon = QLabel()
            vol_icon.setPixmap(icon_volume(14, TEXT2))
            vol_icon.setFixedSize(16, 16)
            vol_icon.setStyleSheet("background: transparent; border: none;")
            media_lo.addWidget(vol_icon)

            self.m_vol = QSlider(Qt.Orientation.Horizontal)
            self.m_vol.setRange(0, 100)
            self.m_vol.setValue(80)
            self.m_vol.setFixedWidth(72)
            self.m_vol.setCursor(Qt.CursorShape.PointingHandCursor)
            self.m_vol.setStyleSheet(
                f"QSlider::groove:horizontal {{ background: #2A2A2A; height: 3px; border-radius: 1px; }}"
                f"QSlider::handle:horizontal {{ background: {ACCENT_C}; width: 10px; height: 10px;"
                "margin: -3px 0; border-radius: 5px; }"
                f"QSlider::sub-page:horizontal {{ background: {ACCENT_C}; border-radius: 1px; }}"
            )
            self.m_vol.valueChanged.connect(
                lambda v: self._audio_out.setVolume(v / 100.0) if hasattr(self, '_audio_out') else None
            )
            media_lo.addWidget(self.m_vol)

            return self.media_bar

        def _update_sounds(self, _retries: int = 0):
            self.sound_tree.clear()
            if not hasattr(self, 'file_tree_data') or not self.file_tree_data:
                if _retries >= 10:
                    QTreeWidgetItem(self.sound_tree, ["No sound PAKs found"])
                    return
                QTreeWidgetItem(self.sound_tree, ["Scanning PAKs..."])
                QTimer.singleShot(500, lambda: self._update_sounds(_retries + 1))
                return
            sound_paks = [k for k in self.file_tree_data if 'sound' in k]
            if not sound_paks:
                QTreeWidgetItem(self.sound_tree, ["No sound PAKs found"])
                return
            audio_exts = {'.bnk', '.zip'}
            for pak_name in sorted(sound_paks):
                files = list_pak_files(pak_name)
                for fp, sz, _ in files:
                    ext = os.path.splitext(fp)[1].lower()
                    if ext not in audio_exts:
                        continue
                    name = fp.split('/')[-1]
                    if ext == '.zip':
                        name = f"{name}  [? tracks]"
                        item = QTreeWidgetItem(self.sound_tree, [name])
                        item.setData(0, Qt.ItemDataRole.UserRole, (pak_name, fp, ext))
                        item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
                    else:
                        name = f"{name}  ({sz // 1024} KB)"
                        item = QTreeWidgetItem(self.sound_tree, [name])
                        item.setData(0, Qt.ItemDataRole.UserRole, (pak_name, fp, ext))
            if self.sound_tree.topLevelItemCount() == 0:
                QTreeWidgetItem(self.sound_tree, ["No audio files found"])

        def _on_sound_expand(self, item):
            """Lazy-load .wem children when a .zip is expanded."""
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if not data or data[2] != '.zip':
                return
            if item.childCount() > 0:
                return
            pak_name, fp, ext = data
            from io import BytesIO
            try:
                raw = read_file(pak_name, fp)
                if raw:
                    with zipfile.ZipFile(BytesIO(raw)) as z:
                        wems = [n for n in z.namelist() if n.endswith('.wem')]
                    for w in sorted(wems):
                        sub = QTreeWidgetItem([f"  {w}"])
                        sub.setData(0, Qt.ItemDataRole.UserRole, (pak_name, f"{fp}/{w}", '.wem'))
                        sub.setToolTip(0, w)
                        item.addChild(sub)
                    # Update parent text with count
                    item.setText(0, item.text(0).replace('[? tracks]', f'({len(wems)} tracks)'))
            except (OSError, zipfile.BadZipFile, KeyError):
                pass

        def _sound_context_menu_at(
            self, tree: QTreeWidget, pos, parent: QWidget | None = None,
        ) -> None:
            """Right-click sound menu — shared by main Audio tab and UV Kit."""
            item = tree.itemAt(pos)
            if not item:
                return
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if not data:
                return
            menu = QMenu(parent or self)
            menu.setStyleSheet(
                f"QMenu {{ background: {CARD}; border: 1px solid {BORDER}; padding: 4px; border-radius: 6px; }}"
                f"QMenu::item {{ padding: 6px 18px; border-radius: 4px; font-size: 12px; color: {TEXT2}; }}"
                f"QMenu::item:selected {{ background: {_accent_a(18)}; color: {ACCENT}; }}"
            )
            play_act = menu.addAction("Play")
            play_act.triggered.connect(lambda: self._play_sound(item))
            export_act = menu.addAction("Export")
            export_act.triggered.connect(lambda: self._export_sound_file(item))
            menu.addSeparator()
            replace_act = menu.addAction("Replace Audio...")
            replace_act.triggered.connect(lambda: self._replace_sound_file(item))
            menu.exec(tree.viewport().mapToGlobal(pos))

        def _sound_context_menu(self, pos):
            self._sound_context_menu_at(self.sound_tree, pos, self)

        def _export_sound_file(self, item):
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if not data: return
            pak_name, fp, ext = data
            folder = QFileDialog.getExistingDirectory(self, "Export to...")
            if not folder: return
            if ext == '.wem':
                zip_fp, wem_name = fp.rsplit('/', 1)[0], fp.rsplit('/', 1)[-1]
                raw_zip = read_file(pak_name, zip_fp)
                if not raw_zip:
                    QMessageBox.warning(self, "Export Failed", f"Cannot read: {zip_fp}")
                    return
                try:
                    with zipfile.ZipFile(BytesIO(raw_zip)) as z:
                        wem_data = z.read(wem_name)
                except (KeyError, zipfile.BadZipFile) as e:
                    QMessageBox.warning(
                        self, "Export Failed", f"Cannot read {wem_name} from {zip_fp}:\n{e}",
                    )
                    return
                safe_join(folder, wem_name).write_bytes(wem_data)
            else:
                raw = read_file(pak_name, fp)
                if not raw:
                    QMessageBox.warning(self, "Export Failed", f"Cannot read: {fp}")
                    return
                safe_join(folder, fp.split('/')[-1]).write_bytes(raw)

        def _replace_audio_data(self, pak_name: str, fp: str, ext: str) -> None:
            """Replace one audio entry in a PAK (bnk, zip, or wem-in-zip)."""
            zip_fp, wem_name = None, None
            if ext == ".wem":
                zip_fp = fp.rsplit("/", 1)[0]
                wem_name = fp.rsplit("/", 1)[-1]
            display = wem_name or fp.split("/")[-1]

            if ext == ".bnk":
                pick = QFileDialog.getOpenFileName(
                    self, f"Replace {display}",
                    "", "Wwise bank (*.bnk);;All files (*)",
                )[0]
                if not pick:
                    return
                if Path(pick).suffix.lower() != ".bnk":
                    QMessageBox.warning(
                        self, "BNK required",
                        "Engine banks must be replaced with another Wwise .bnk file.\n"
                        "WAV/MP3 cannot be used directly for .bnk entries.",
                    )
                    return
                if QMessageBox.warning(
                    self, "Replace engine bank",
                    f"Replace <b>{display}</b> in the PAK?<br><br>"
                    "Close RoadCraft first. The new file must be a valid Wwise bank "
                    "for this vehicle or the truck may be silent in-game.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
                ok = self._do_replace_in_pak(pak_name, fp, pick, display)
                self.m_name.setText(f"Replaced {display}" if ok else f"Replace failed: {display}")
                QTimer.singleShot(2000, lambda: self.media_bar.setFixedHeight(0))
                if ok:
                    self._vehicle_sound_index = None
                return

            pick = QFileDialog.getOpenFileName(
                self, f"Replace {display}",
                "", "Audio (*.wav *.wem *.mp3 *.ogg *.flac *.m4a);;All (*)",
            )[0]
            if not pick:
                return
            p = Path(pick)

            if p.suffix.lower() != ".wem":
                from lib.wem_convert import find_wwise, convert_to_wem
                has_wwise = find_wwise() is not None

                if not has_wwise:
                    reply = QMessageBox(self)
                    reply.setWindowTitle("Wwise Required")
                    reply.setText(
                        "Proper WEM encoding needs Wwise Studio (free).\n\n"
                        "Without it, the replacement won't play in-game."
                    )
                    dl_btn = reply.addButton("Download Wwise (free)", QMessageBox.ButtonRole.ActionRole)
                    retry_btn = reply.addButton("Check Again", QMessageBox.ButtonRole.ActionRole)
                    reply.addButton(QMessageBox.StandardButton.Cancel)
                    reply.exec()

                    if reply.clickedButton() == dl_btn:
                        import webbrowser
                        webbrowser.open("https://www.audiokinetic.com/en/download/")
                        QMessageBox.information(
                            self, "After Installing",
                            "After installing Wwise, click 'Check Again'.\nNo restart needed.",
                        )
                    elif reply.clickedButton() == retry_btn:
                        has_wwise = find_wwise(refresh=True) is not None
                        if not has_wwise:
                            QMessageBox.information(
                                self, "Not Found",
                                "Wwise not detected. Make sure it's installed and try again.",
                            )
                    self.media_bar.setFixedHeight(0)
                    return

                self.m_name.setText(f"Converting {p.name} to WEM...")
                self.media_bar.setFixedHeight(52)
                from PyQt6.QtCore import QCoreApplication
                from lib.wem_convert import WemConvertError
                QCoreApplication.processEvents()
                out = private_temp_path(display)
                try:
                    pick = convert_to_wem(pick, str(out))
                except WemConvertError as e:
                    QMessageBox.warning(self, "Conversion Failed", str(e))
                    self.media_bar.setFixedHeight(0)
                    return
                self.m_name.setText(f"Converted: {Path(pick).name}")
                QCoreApplication.processEvents()

            self.m_name.setText("Writing to PAK...")
            from PyQt6.QtCore import QCoreApplication
            QCoreApplication.processEvents()
            if ext == ".wem":
                raw_zip = read_file(pak_name, zip_fp)
                if not raw_zip:
                    QMessageBox.warning(self, "Error", f"Cannot read {zip_fp} from {pak_name}.")
                    self.media_bar.setFixedHeight(0)
                    return
                new_zip = BytesIO()
                try:
                    with zipfile.ZipFile(BytesIO(raw_zip), "r") as zin:
                        with zipfile.ZipFile(new_zip, "w", zipfile.ZIP_STORED) as zout:
                            for entry in zin.infolist():
                                if entry.filename == wem_name:
                                    zout.write(pick, wem_name)
                                else:
                                    zout.writestr(entry, zin.read(entry.filename))
                except (OSError, KeyError, zipfile.BadZipFile) as e:
                    QMessageBox.warning(self, "Error", f"Cannot rebuild {zip_fp}:\n{e}")
                    self.media_bar.setFixedHeight(0)
                    return
                new_raw = new_zip.getvalue()
                ok = self._do_replace_in_pak(pak_name, zip_fp, new_raw, display)
            else:
                ok = self._do_replace_in_pak(pak_name, fp, pick, display)
            self.m_name.setText(f"Replaced {display}" if ok else f"Replace failed: {display}")
            if ok:
                self._vehicle_sound_index = None
            QTimer.singleShot(2000, lambda: self.media_bar.setFixedHeight(0))

        def _replace_sound_file(self, item):
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if not data:
                return
            self._replace_audio_data(*data)

        def _replace_wem_in_zip(self, pak_name, zip_fp, wem_name):
            pick = QFileDialog.getOpenFileName(self, f"Select replacement for {wem_name}",
                "", "Audio files (*.wav *.wem *.ogg *.mp3 *.flac *.m4a);;All files (*)")[0]
            if not pick: return
            ext = Path(pick).suffix.lower()
            raw_not_wem = False
            # Convert to a real Wwise .wem (needs Wwise installed — no fallback encoder)
            if ext != '.wem':
                from lib.wem_convert import convert_to_wem, WemConvertError
                out_wem = private_temp_path(wem_name)
                try:
                    pick = convert_to_wem(pick, str(out_wem))
                except WemConvertError as e:
                    reply = QMessageBox.question(self, "Convert Failed",
                        f"{e}\n\nUse the raw file anyway (the game will not play it)?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                    if reply != QMessageBox.StandardButton.Yes: return
                    raw_not_wem = True
            # Warn
            note = (
                "The selected file is NOT a Wwise .wem — the game will not play it.\n\n"
                if raw_not_wem else
                "WEM files must be Wwise-encoded or the game will not play them.\n\n"
            )
            if QMessageBox.warning(self, "⚠ Replace WEM",
                f"{note}Replace {wem_name} in {zip_fp.split('/')[-1]}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            # Read the zip from PAK
            raw_zip = read_file(pak_name, zip_fp)
            if not raw_zip:
                QMessageBox.warning(self, "Error", "Cannot read zip from PAK")
                return
            # Build new zip with replaced wem
            new_zip = BytesIO()
            try:
                with zipfile.ZipFile(BytesIO(raw_zip), 'r') as zin:
                    with zipfile.ZipFile(new_zip, 'w', zipfile.ZIP_STORED) as zout:
                        for entry in zin.infolist():
                            if entry.filename == wem_name:
                                zout.write(pick, wem_name)
                            else:
                                zout.writestr(entry, zin.read(entry.filename))
            except (OSError, KeyError, zipfile.BadZipFile) as e:
                QMessageBox.warning(self, "Error", f"Cannot rebuild {zip_fp}:\n{e}")
                return
            new_raw = new_zip.getvalue()
            # Replace the zip entry inside the PAK (preserves per-entry compression)
            self._do_replace_in_pak(pak_name, zip_fp, new_raw, wem_name)

        def _play_sound(self, item):
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if not data:
                return
            pak_name, fp, ext = data
            if ext == '.wem':
                zip_fp = fp.rsplit('/', 1)[0]
                wem_name = fp.rsplit('/', 1)[-1]
                raw_zip = read_file(pak_name, zip_fp)
                if not raw_zip:
                    QMessageBox.warning(self, "Error", f"Cannot read: {zip_fp}")
                    return
                from io import BytesIO
                try:
                    with zipfile.ZipFile(BytesIO(raw_zip)) as z:
                        wem_data = z.read(wem_name)
                except (KeyError, zipfile.BadZipFile) as e:
                    QMessageBox.warning(self, "Error", f"Cannot read {wem_name}:\n{e}")
                    return
                self._os_play_raw(wem_data, wem_name)
                return
            raw = read_file(pak_name, fp)
            if not raw:
                QMessageBox.warning(self, "Error", f"Cannot read: {fp}")
                return
            if ext == '.zip':
                self._play_zip(raw, fp)
                return
            self._os_play_raw(raw, fp)

        def _ensure_decoder(self):
            from lib.vgmstream import has_any, download_vgmstream
            if has_any():
                return True
            reply = QMessageBox.question(
                self, "Download Audio Decoder",
                "This audio needs vgmstream to play.\n"
                "Download vgmstream (~4 MB) to enable in-app playback?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                from app.tasks import run_task

                return run_task(
                    self, "Audio decoder", "Downloading vgmstream (4.3 MB)…", download_vgmstream,
                )
            return False

        def _new_sound_temp(self, name, data=None):
            """Create a uniquely named temp file for playback and track it for cleanup."""
            safe = re.sub(r'[^A-Za-z0-9._-]+', '_', name.split('/')[-1])[-80:] or 'audio'
            fd, path = tempfile.mkstemp(prefix='rc_snd_', suffix=f'_{safe}')
            with os.fdopen(fd, 'wb') as f:
                if data:
                    f.write(data)
            self._track_sound_temp(path)
            return path

        def _track_sound_temp(self, path):
            files = self.__dict__.setdefault('_sound_temp_files', [])
            if path and path not in files:
                files.append(path)

        def _cleanup_sound_temps(self, keep=()):
            """Delete tracked temp files (except ``keep``); files still locked are retried later."""
            keep = {str(k) for k in keep if k}
            remaining = []
            for path in getattr(self, '_sound_temp_files', []):
                if path in keep:
                    remaining.append(path)
                    continue
                try:
                    os.unlink(path)
                except FileNotFoundError:
                    pass
                except OSError:
                    remaining.append(path)
            self._sound_temp_files = remaining

        def _release_player(self):
            """Stop the current player and release its file so the temp file can be deleted."""
            player = getattr(self, '_player', None)
            if player is None:
                return
            from PyQt6.QtCore import QUrl
            try:
                player.stop()
                player.setSource(QUrl())
                player.deleteLater()
            except RuntimeError:
                pass  # C++ object already gone
            self._player = None
            audio_out = getattr(self, '_audio_out', None)
            if audio_out is not None:
                try:
                    audio_out.deleteLater()
                except RuntimeError:
                    pass
                self._audio_out = None

        def _play_converted(self, wav_path, name):
            # Release the previous player (and its source) without deleting the new files.
            self._release_player()
            self._player = QMediaPlayer()
            self._audio_out = QAudioOutput()
            self._player.setAudioOutput(self._audio_out)
            self._audio_out.setVolume(self.m_vol.value() / 100.0)
            self.media_bar.setFixedHeight(52)
            self.m_play.setIcon(_make_icon(icon_pause(16, "#0A0A0A")))
            self.m_name.setText(name)
            self.m_time.setText("0:00 / 0:00")
            self.m_slider.setValue(0)
            self._player.positionChanged.connect(self._update_p_time)
            self._player.durationChanged.connect(
                lambda d: self._update_p_time(self._player.position())
            )
            self._player.mediaStatusChanged.connect(self._on_media_status)
            from PyQt6.QtCore import QUrl
            self._player.setSource(QUrl.fromLocalFile(wav_path))
            self._player.play()

        def _toggle_play(self):
            player = getattr(self, '_player', None)
            if player is None:
                self._play_selected_sound()
                return
            if player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                player.pause()
                self.m_play.setIcon(_make_icon(icon_play(16, "#0A0A0A")))
            else:
                player.play()
                self.m_play.setIcon(_make_icon(icon_pause(16, "#0A0A0A")))

        def _stop_player(self):
            self._release_player()
            self._cleanup_sound_temps()
            self.m_play.setIcon(_make_icon(icon_play(16, "#0A0A0A")))
            self.m_name.setText("No audio playing")
            self.m_time.setText("0:00 / 0:00")
            self.m_slider.setValue(0)
            if getattr(self, "_view_mode", "") == "sounds":
                self.media_bar.setFixedHeight(56)
            else:
                self.media_bar.setFixedHeight(0)

        def _update_p_time(self, pos):
            if not hasattr(self, '_player'):
                return
            dur = self._player.duration()
            if dur > 0:
                self.m_slider.blockSignals(True)
                self.m_slider.setValue(int(pos / dur * 1000))
                self.m_slider.blockSignals(False)

                def fmt(ms):
                    s = ms // 1000
                    m = s // 60
                    s = s % 60
                    return f"{m}:{s:02d}"
                self.m_time.setText(f"{fmt(pos)} / {fmt(dur)}")

        def _on_media_status(self, status):
            if status in (
                QMediaPlayer.MediaStatus.EndOfMedia,
                QMediaPlayer.MediaStatus.InvalidMedia,
                QMediaPlayer.MediaStatus.NoMedia,
            ):
                self.m_play.setIcon(_make_icon(icon_play(16, "#0A0A0A")))

        def _os_play_raw(self, raw, fp):
            if not self._ensure_decoder():
                return
            display = fp.split('/')[-1]
            # Release the previous sound and delete its temp files before creating new ones.
            self._stop_player()
            tmp = self._new_sound_temp(display, raw)
            self.m_name.setText(f"Converting  {display}...")
            self.media_bar.setFixedHeight(52)
            from PyQt6.QtCore import QCoreApplication
            QCoreApplication.processEvents()
            from lib.vgmstream import convert_to_wav
            # Track vgmstream's output name (same rule as convert_to_wav) even if it fails.
            self._track_sound_temp(str(Path(tmp).with_suffix('.wav')))
            wav = convert_to_wav(tmp)
            if wav:
                self._track_sound_temp(wav)
            if wav and os.path.exists(wav) and os.path.getsize(wav) > 0:
                self._play_converted(wav, display)
            else:
                self._stop_player()
                if 'init' not in display.lower():
                    QMessageBox.warning(self, "Conversion Error", f"Cannot convert:\n{display}")

        def _play_zip(self, raw, fp):
            try:
                with zipfile.ZipFile(BytesIO(raw)) as z:
                    wems = [n for n in z.namelist() if n.endswith('.wem')]
                    if not wems:
                        QMessageBox.information(self, "No Audio", "No .wem files in this package.")
                        return
                    if len(wems) == 1:
                        choice = wems[0]
                    else:
                        from PyQt6.QtWidgets import QDialog, QVBoxLayout, QListWidget, QDialogButtonBox
                        dlg = QDialog(self)
                        dlg.setWindowTitle(f"Select .wem — {fp.split('/')[-1]}")
                        dlg.setMinimumSize(400, 400)
                        dlg.setStyleSheet(f"background: {BG}; color: {TEXT};")
                        dl = QVBoxLayout(dlg)
                        lbl = QLabel(f"{fp.split('/')[-1]} contains {len(wems)} audio files:")
                        lbl.setStyleSheet(f"color: {TEXT2}; font-size: 12px; padding: 8px; border: none;")
                        dl.addWidget(lbl)
                        lw = QListWidget()
                        lw.setStyleSheet(
                            f"QListWidget {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 4px; }}"
                            f"QListWidget::item {{ padding: 6px 10px; color: {TEXT2}; border: none; }}"
                            f"QListWidget::item:hover {{ background: {_rgba(240, 184, 0, 10)}; color: {TEXT}; }}"
                            f"QListWidget::item:selected {{ background: {_rgba(240, 184, 0, 25)}; color: {ACCENT}; }}"
                        )
                        for w in wems:
                            lw.addItem(w)
                        dl.addWidget(lw, 1)
                        btns = QDialogButtonBox(
                            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                        )
                        btns.accepted.connect(dlg.accept)
                        btns.rejected.connect(dlg.reject)
                        dl.addWidget(btns)
                        if dlg.exec() != QDialog.DialogCode.Accepted or not lw.currentItem():
                            return
                        choice = lw.currentItem().text()
                    wem_data = z.read(choice)
                    if not self._ensure_decoder():
                        return
                    # Release the previous sound and delete its temp files first.
                    self._stop_player()
                    tmp_wem = self._new_sound_temp(choice, wem_data)
                    self.m_name.setText(f"Converting  {choice}...")
                    self.media_bar.setFixedHeight(52)
                    from PyQt6.QtCore import QCoreApplication
                    QCoreApplication.processEvents()
                    from lib.vgmstream import convert_to_wav
                    # Track vgmstream's output name (same rule as convert_to_wav) even if it fails.
                    self._track_sound_temp(str(Path(tmp_wem).with_suffix('.wav')))
                    wav = convert_to_wav(tmp_wem)
                    if wav:
                        self._track_sound_temp(wav)
                    if wav and os.path.exists(wav) and os.path.getsize(wav) > 0:
                        self._play_converted(wav, choice)
                    else:
                        self._stop_player()
                        QMessageBox.warning(self, "Error", f"Cannot convert:\n{choice}")
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Cannot play: {e}")
