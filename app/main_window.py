"""Main application window shell."""
from __future__ import annotations

import app._paths  # noqa: F401

from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QFileDialog, QMessageBox,
    QFrame, QStatusBar, QProgressBar, QSplitter, QListWidget, QListWidgetItem,
    QStackedWidget, QScrollArea,
)
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QIcon

from app.settings import get_cached_game_path, set_cached_game_path
from lib.texture_loader import set_game_dir, get_game_root, build_index
from app.widgets import ThumbGrid, PreviewWindow, icon_export
from app.theme import *
from app.constants import *
from app.pak_file_tree import PakFileTree
from app.style import StyleManager


from app.assets import app_icon, logo_pixmap
from app.branding import APP_TITLE, DEFAULT_NAV, NAV_ITEMS
from app.mixins.colors import ColorsMixin
from app.mixins.sound import SoundMixin
from app.mixins.browser import BrowserMixin
from app.mixins.pak_edit import PakEditMixin

class MainWindow(ColorsMixin, SoundMixin, BrowserMixin, PakEditMixin, QMainWindow):
        def __init__(self, game_dir=None):
            super().__init__()
            self.setWindowTitle(APP_TITLE)
            self.setWindowIcon(app_icon())
            self.setMinimumSize(900, 580)
            from PyQt6.QtWidgets import QApplication
            screen = QApplication.primaryScreen()
            if screen is not None:
                avail = screen.availableGeometry()
                w = min(1440, max(900, int(avail.width() * 0.9)))
                h = min(900, max(580, int(avail.height() * 0.9)))
                self.resize(w, h)
            else:
                self.resize(1440, 900)
            import sys
            if sys.platform == "win32":
                try:
                    import ctypes
                    hwnd = int(self.winId())
                    val = ctypes.c_int(1)
                    dwm = ctypes.windll.dwmapi
                    if dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)) != 0:
                        dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
                    cap = ctypes.c_int(0x00181412)
                    dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), ctypes.sizeof(cap))
                except Exception:
                    pass

            self._game_dir = Path(game_dir) if game_dir else get_game_root()
            self.index = {}
            self.current_cat = None
            self.current_items = []
            self.filtered_items = []
            self._grid_page = 0
            self.file_tree_data = {}
            self._view_mode = 'categories'
            self._progress_bar = None

            self._build_ui()
            self._load_paks()
            self._update_game_path_status()

        def _build_ui(self):
            central = QWidget()
            central.setObjectName("central_bg")
            central.setStyleSheet(f"QWidget#central_bg {{ background: {BG}; }}")
            self.setCentralWidget(central)

            ml = QVBoxLayout(central)
            ml.setContentsMargins(0, 0, 0, 0)
            ml.setSpacing(0)

            ml.addWidget(self._build_toolbar())
            ml.addWidget(self._build_body(), 1)
            ml.addWidget(self._build_media_bar())

            self._build_status_bar()
            self.preview = PreviewWindow()
            self._update_toolbar_for_view(DEFAULT_NAV)

            self.grid.selection_changed.connect(self._on_selection)
            self.grid.preview_requested.connect(self._show_preview)
            self.grid.export_requested.connect(self._export_single)
            self.grid.locate_requested.connect(self._locate_in_files)

        def _build_toolbar(self):
            toolbar = QFrame()
            toolbar.setObjectName("appToolbar")
            toolbar.setFixedHeight(60)
            toolbar.setStyleSheet(
                f"QFrame#appToolbar {{ background: {PANEL};"
                f"border-bottom: 1px solid {BORDER}; }}"
            )
            tb = QHBoxLayout(toolbar)
            tb.setContentsMargins(20, 0, 20, 0)
            tb.setSpacing(4)

            # ── Brand (logo only — title/icon live in window + taskbar) ────────────
            logo_pm = logo_pixmap(44)
            if logo_pm is not None:
                logo_lbl = QLabel()
                logo_lbl.setPixmap(logo_pm)
                logo_lbl.setFixedHeight(44)
                logo_lbl.setStyleSheet("border: none; background: transparent;")
                tb.addWidget(logo_lbl)
            else:
                fallback = QLabel(APP_TITLE)
                fallback.setStyleSheet(
                    f"color: {ACCENT_C}; font-size: 15px; font-weight: 900;"
                    " letter-spacing: 0.3px; border: none; background: transparent;"
                )
                tb.addWidget(fallback)

            tb.addSpacing(24)
            tb.addWidget(_vsep())
            tb.addSpacing(16)

            # ── Nav pills ───────────────────────────────────────────────────────────
            self.view_btns: dict[str, QPushButton] = {}
            self._nav_icon_fn = {
                "Textures": _icon_grid,
                "Files": _icon_file,
                "Sounds": _icon_music,
                "Paint Studio": _icon_palette,
                "Customize": _icon_palette,
            }
            nav_frame = QFrame()
            nav_frame.setStyleSheet("background: transparent; border: none;")
            nav_lo = QHBoxLayout(nav_frame)
            nav_lo.setContentsMargins(0, 0, 0, 0)
            nav_lo.setSpacing(4)
            for mode, label in NAV_ITEMS:
                btn = QPushButton(label)
                btn.setObjectName(f"navBtn_{mode}")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setFixedHeight(36)
                btn.setIconSize(QSize(14, 14))
                self._apply_nav_style(btn, mode, mode == DEFAULT_NAV)
                btn.clicked.connect(lambda _c, m=mode: self._set_view(m))
                nav_lo.addWidget(btn)
                self.view_btns[mode] = btn
            tb.addWidget(nav_frame)

            tb.addStretch()

            path_wrap = QFrame()
            path_wrap.setObjectName("gamePathWrap")
            path_wrap.setFixedHeight(36)
            path_wrap.setMinimumWidth(280)
            path_wrap.setMaximumWidth(420)
            path_wrap.setStyleSheet(_toolbar_game_path_stylesheet())
            path_lo = QHBoxLayout(path_wrap)
            path_lo.setContentsMargins(1, 1, 1, 1)
            path_lo.setSpacing(0)

            self.game_path_edit = QLineEdit()
            self.game_path_edit.setObjectName("gamePathEdit")
            self.game_path_edit.setReadOnly(True)
            self.game_path_edit.setPlaceholderText("RoadCraft root folder…")
            self.game_path_edit.setMinimumHeight(34)
            self.game_path_edit.setCursor(Qt.CursorShape.PointingHandCursor)
            self.game_path_edit.setToolTip("Click to change game folder")
            self.game_path_edit.mousePressEvent = self._game_path_edit_clicked  # type: ignore[method-assign]

            path_browse = QPushButton()
            path_browse.setObjectName("gamePathBrowse")
            path_browse.setFixedSize(36, 34)
            path_browse.setIcon(QIcon(_icon_folder(15, TEXT2)))
            path_browse.setIconSize(QSize(15, 15))
            path_browse.setCursor(Qt.CursorShape.PointingHandCursor)
            path_browse.setToolTip("Browse for RoadCraft root folder")
            path_browse.clicked.connect(self._change_game_dir)

            path_lo.addWidget(self.game_path_edit, 1)
            path_lo.addWidget(path_browse)
            tb.addWidget(path_wrap)

            tb.addSpacing(8)

            self._btn_backups = _action_btn("Backups", _icon_restore(13, TEXT2))
            self._btn_backups.clicked.connect(self._open_backup_manager)
            tb.addWidget(self._btn_backups)

            tb.addSpacing(6)

            self._btn_prefs = _action_btn("Prefs", _icon_sliders(13, TEXT2))
            self._btn_prefs.setToolTip("Preferences (backup folder, thumbnails, about)")
            self._btn_prefs.clicked.connect(self._open_preferences)
            tb.addWidget(self._btn_prefs)

            tb.addSpacing(8)

            self.grid_page_bar = QWidget()
            self.grid_page_bar.setStyleSheet("background: transparent; border: none;")
            gpl = QHBoxLayout(self.grid_page_bar)
            gpl.setContentsMargins(0, 0, 0, 0)
            gpl.setSpacing(4)

            _page_btn_style = (
                f"QPushButton {{ background: #1A1A1A; color: {TEXT2}; border: 1px solid #333;"
                f" border-radius: 6px; padding: 4px 8px; font-size: 11px; }}"
                f"QPushButton:hover:enabled {{ border-color: {ACCENT_C}; color: {ACCENT_C}; }}"
                f"QPushButton:disabled {{ color: #444; border-color: #222; }}"
            )
            self.grid_prev_btn = QPushButton("Prev")
            self.grid_prev_btn.setFixedHeight(28)
            self.grid_prev_btn.setStyleSheet(_page_btn_style)
            self.grid_prev_btn.clicked.connect(self._grid_page_prev)
            gpl.addWidget(self.grid_prev_btn)

            self.grid_page_lbl = QLabel()
            self.grid_page_lbl.setStyleSheet(
                f"color: {TEXT2}; font-size: 11px; border: none; background: transparent;"
                " padding: 0 6px;"
            )
            gpl.addWidget(self.grid_page_lbl)

            self.grid_next_btn = QPushButton("Next")
            self.grid_next_btn.setFixedHeight(28)
            self.grid_next_btn.setStyleSheet(_page_btn_style)
            self.grid_next_btn.clicked.connect(self._grid_page_next)
            gpl.addWidget(self.grid_next_btn)

            self.grid_page_bar.setVisible(False)
            tb.addWidget(self.grid_page_bar)

            return toolbar

        def _game_path_edit_clicked(self, event) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self._change_game_dir()
            else:
                QLineEdit.mousePressEvent(self.game_path_edit, event)

        def _apply_nav_style(self, btn: QPushButton, mode: str, active: bool) -> None:
            """Apply active/inactive style to a nav pill button."""
            icon_fn = self._nav_icon_fn.get(mode, _icon_file)
            color = ACCENT_C if active else TEXT2
            btn.setIcon(QIcon(icon_fn(14, color)))
            btn.setStyleSheet(_nav_pill_style(active))

        def _update_toolbar_for_view(self, mode: str) -> None:
            """Show toolbar controls only where they apply."""
            if hasattr(self, "_export_footer"):
                self._export_footer.setVisible(mode == "Textures")
            if hasattr(self, "status_badge"):
                self.status_badge.setVisible(mode == "Textures")
            if mode != "Textures":
                self.grid_page_bar.setVisible(False)

        def _build_sidebar_search(self, placeholder: str) -> QFrame:
            wrap = QFrame()
            wrap.setObjectName("sidebarSearchWrap")
            wrap.setFixedHeight(48)
            wrap.setStyleSheet(_sidebar_search_wrap_style())
            lo = QHBoxLayout(wrap)
            lo.setContentsMargins(12, 8, 12, 8)
            lo.setSpacing(0)

            field = QLineEdit()
            field.setPlaceholderText(placeholder)
            field.setStyleSheet(_sidebar_search_field_style())
            lo.addWidget(field, 1)
            wrap._search_field = field  # type: ignore[attr-defined]
            return wrap

        def _open_preferences(self):
            from app.preferences_dialog import PreferencesDialog
            dlg = PreferencesDialog(self)
            dlg.exec()

        def _build_body(self):
            self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
            self.main_splitter.setStyleSheet(
                f"QSplitter::handle {{ background: {BORDER}; }}"
                "QSplitter::handle:horizontal { width: 1px; }"
            )
            self.main_splitter.setHandleWidth(1)

            # ── Sidebar ──────────────────────────────────────────────────────────
            self.sidebar = QStackedWidget()
            self.sidebar.setMinimumWidth(0)
            self.sidebar.setStyleSheet(
                f"background: {BG}; border-right: 1px solid {BORDER};"
            )

            # Page 0: category list + export footer (Images mode)
            cat_page = QWidget()
            cat_page.setStyleSheet(f"background: {BG}; border: none;")
            cat_lo = QVBoxLayout(cat_page)
            cat_lo.setContentsMargins(0, 0, 0, 0)
            cat_lo.setSpacing(0)

            cat_hdr = QFrame()
            cat_hdr.setObjectName("sidebarHeader")
            cat_hdr.setFixedHeight(48)
            cat_hdr.setStyleSheet(_sidebar_header_style())
            ch = QHBoxLayout(cat_hdr)
            ch.setContentsMargins(14, 0, 14, 0)
            cat_title = QLabel("Images")
            cat_title.setStyleSheet(_sidebar_section_label_style())
            cat_hint = QLabel("Filter by category")
            cat_hint.setStyleSheet(_sidebar_hint_style())
            ch.addWidget(cat_title)
            ch.addSpacing(10)
            ch.addWidget(cat_hint)
            ch.addStretch()
            cat_lo.addWidget(cat_hdr)

            images_search = self._build_sidebar_search(
                "Search images… (large lists use Prev/Next)",
            )
            self.search_input = images_search._search_field  # type: ignore[attr-defined]
            self.search_input.textChanged.connect(self._on_search)
            cat_lo.addWidget(images_search)

            self.cat_list = QListWidget()
            self.cat_list.setStyleSheet(_sidebar_list_style())
            self.cat_list.verticalScrollBar().setStyleSheet(StyleManager.SCROLLBAR_STYLE)
            self.cat_list.setMinimumWidth(190)
            self.cat_list.setMaximumWidth(280)
            self.cat_list.currentRowChanged.connect(self._on_cat_changed)
            cat_lo.addWidget(self.cat_list, 1)

            self._export_footer = QFrame()
            self._export_footer.setStyleSheet(
                f"QFrame {{ background: {PANEL}; border-top: 1px solid {BORDER}; }}"
            )
            export_lo = QHBoxLayout(self._export_footer)
            export_lo.setContentsMargins(10, 8, 10, 8)
            export_lo.setSpacing(6)

            self._btn_export = _action_btn("Export", icon_export(13, TEXT2))
            self._btn_export.clicked.connect(self.export_selected)
            export_lo.addWidget(self._btn_export, 1)

            self._btn_export_all = _action_btn("Export All", icon_export(13, ACCENT_C))
            self._btn_export_all.clicked.connect(self.export_all)
            export_lo.addWidget(self._btn_export_all, 1)

            cat_lo.addWidget(self._export_footer)
            self.sidebar.addWidget(cat_page)

            # Page 1: file tree (Files mode)
            self.file_tree = PakFileTree()
            self.file_tree.tree.currentItemChanged.connect(self._on_tree_item)
            self.sidebar.addWidget(self.file_tree)

            # Page 2: Sounds mode sidebar placeholder
            sp = QWidget()
            sp.setStyleSheet(f"background: {BG}; border: none;")
            self.sidebar.addWidget(sp)

            self.sidebar.setCurrentIndex(0)
            self.main_splitter.addWidget(self.sidebar)

            # ── Content area ──────────────────────────────────────────────────────
            self.content_stack = QStackedWidget()
            self.content_stack.setStyleSheet(f"background: {BG}; border: none;")

            # Page 0: Texture thumbnail grid
            tex_scroll = QScrollArea()
            tex_scroll.setWidgetResizable(True)
            tex_scroll.setStyleSheet(
                f"QScrollArea {{ background: {BG}; border: none; }}"
                + StyleManager.SCROLLBAR_STYLE
            )
            self.grid = ThumbGrid()
            tex_scroll.setWidget(self.grid)
            self.content_stack.addWidget(tex_scroll)

            # Page 1: File preview
            self.content_stack.addWidget(self._build_preview_page())

            # Page 2: Sound list
            self.content_stack.addWidget(self._build_sound_page())

            # Page 3: Truck customization (paint, liveries, logos)
            self._colors_page = self._build_colors_page()
            self.content_stack.addWidget(self._colors_page)

            self.main_splitter.addWidget(self.content_stack)
            self.main_splitter.setStretchFactor(0, 0)
            self.main_splitter.setStretchFactor(1, 1)
            self.main_splitter.setSizes([240, 1000])

            return self.main_splitter

        def _build_status_bar(self):
            sb = QStatusBar()
            sb.setStyleSheet(
                f"QStatusBar {{ background: {PANEL}; color: {TEXT2};"
                f"padding: 2px 10px; border-top: 1px solid {BORDER}; font-size: 11px; }}"
            )

            self._progress_bar = QProgressBar()
            self._progress_bar.setFixedWidth(160)
            self._progress_bar.setFixedHeight(10)
            self._progress_bar.setStyleSheet(
                f"QProgressBar {{ border: 1px solid #333; border-radius: 3px;"
                f"background: #1C1C1C; text-align: center; }}"
                f"QProgressBar::chunk {{ background: {ACCENT_C}; border-radius: 2px; }}"
            )
            self._progress_bar.setTextVisible(False)
            self._progress_bar.setVisible(False)
            sb.addPermanentWidget(self._progress_bar)

            self.status_badge = QLabel()
            self.status_badge.setStyleSheet(
                f"color: {TEXT2}; font-size: 11px; border: none; background: transparent;"
                " padding: 0 10px;"
            )
            self.status_badge.setVisible(False)
            sb.addPermanentWidget(self.status_badge)

            self.setStatusBar(sb)

        def _update_game_path_status(self):
            root = get_game_root()
            if root:
                self.game_path_edit.setText(str(root))
                self.game_path_edit.setToolTip(str(root))
                self.statusBar().showMessage("Ready")
            else:
                self.game_path_edit.clear()
                self.game_path_edit.setToolTip("RoadCraft root not set")
                self.statusBar().showMessage("Set game folder to begin")

        def _change_game_dir(self):
            from app.bootstrap import pick_game_dir

            game_dir = pick_game_dir(self, get_game_root() or Path.home())
            if not game_dir:
                return
            confirm_discard = getattr(self, "_colors_confirm_discard", None)
            if confirm_discard is not None and not confirm_discard():
                return
            # No thread may keep reading the old folder's PAKs while handles are swapped.
            self._stop_background_workers()
            set_game_dir(game_dir)
            self._colors_modified = {}
            set_cached_game_path(game_dir)
            self._game_dir = game_dir
            self._vehicle_sound_index = None
            self._invalidate_colors_cache()
            self._load_paks()
            self._update_game_path_status()
            if getattr(self, "_view_mode", "") == "colors":
                self._reload_colors_page(force=True)

        def closeEvent(self, event):
            confirm_discard = getattr(self, "_colors_confirm_discard", None)
            if confirm_discard is not None and not confirm_discard():
                event.ignore()
                return
            # Join PAK-reading threads so no QThread is destroyed while running.
            self._stop_background_workers()
            if hasattr(self, "m_play"):
                self._stop_player()  # release the media file and delete playback temp files
            event.accept()

        def _set_view(self, mode):
            for m, b in self.view_btns.items():
                self._apply_nav_style(b, m, m == mode)
            self._update_toolbar_for_view(mode)
            self._stop_player()
            if mode != 'Sounds':
                self.media_bar.setFixedHeight(0)

            if mode == 'Textures':
                self._view_mode = 'categories'
                self.sidebar.setCurrentIndex(0)
                self.sidebar.setMinimumWidth(190)
                self.sidebar.setMaximumWidth(280)
                self.sidebar.show()
                self.content_stack.setCurrentIndex(0)
                self.main_splitter.setSizes([240, 1000])
                self._grid_page = 0
                if self.cat_list.count() > 0 and self.cat_list.currentRow() < 0:
                    self.cat_list.setCurrentRow(0)
                elif self.cat_list.currentRow() >= 0:
                    self._apply_filter()

            elif mode == 'Files':
                self._view_mode = 'files'
                self.sidebar.setCurrentIndex(1)
                self.sidebar.setMinimumWidth(240)
                self.sidebar.setMaximumWidth(420)
                self.sidebar.show()
                self._clear_preview()
                self.content_stack.setCurrentIndex(1)
                self.main_splitter.setSizes([280, 960])

            elif mode == 'Sounds':
                self._view_mode = 'sounds'
                self.sidebar.setCurrentIndex(2)
                self.sidebar.setMinimumWidth(0)
                self.sidebar.setMaximumWidth(0)
                self.sidebar.hide()
                self.content_stack.setCurrentIndex(2)
                self.main_splitter.setSizes([0, 1440])
                self.media_bar.setFixedHeight(56)
                self._update_sounds()

            elif mode == 'Customize':
                self._view_mode = 'colors'
                self.sidebar.setMinimumWidth(0)
                self.sidebar.setMaximumWidth(0)
                self.sidebar.hide()
                self.content_stack.setCurrentIndex(3)
                self.main_splitter.setSizes([0, 1440])
                self._reload_colors_page()
