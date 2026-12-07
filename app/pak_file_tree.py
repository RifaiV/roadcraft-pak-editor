"""PAK file tree widget."""
import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton, QFrame,
    QLabel, QLineEdit, QTreeWidget, QTreeWidgetItem, QMenu, QMessageBox,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from lib.texture_loader import list_pak_files
from app.style import StyleManager
from app.theme import *
from app.constants import FILTER_TYPES

# ── PakFileTree ───────────────────────────────────────────────────────────────

class PakFileTree(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_filter = 'All'
        self._filter_text = ''
        self._setup_ui()
        self.file_data = {}

    def _setup_ui(self):
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(0)

        # ── Header (matches Sounds / other sidebars) ─────────────────────────
        hdr = QFrame()
        hdr.setObjectName("sidebarHeader")
        hdr.setFixedHeight(48)
        hdr.setStyleSheet(_sidebar_header_style())
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 0, 14, 0)
        title = QLabel("PAK Files")
        title.setStyleSheet(_sidebar_section_label_style())
        hint = QLabel("Browse archives")
        hint.setStyleSheet(_sidebar_hint_style())
        hl.addWidget(title)
        hl.addSpacing(10)
        hl.addWidget(hint)
        hl.addStretch()
        l.addWidget(hdr)

        # ── Type filters ────────────────────────────────────────────────────
        filter_frame = QFrame()
        filter_frame.setStyleSheet(
            f"background: {PANEL}; border: none; border-bottom: 1px solid {BORDER};"
        )
        filter_outer = QVBoxLayout(filter_frame)
        filter_outer.setContentsMargins(12, 8, 12, 10)
        filter_outer.setSpacing(6)

        filter_lbl = QLabel("FILE TYPE")
        filter_lbl.setStyleSheet(
            f"color: {TEXT2}; font-family: '{SIDEBAR_FONT}'; font-size: 10px;"
            " font-weight: 600; border: none; background: transparent;"
        )
        filter_outer.addWidget(filter_lbl)

        fl = QGridLayout()
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setHorizontalSpacing(5)
        fl.setVerticalSpacing(5)

        self._filter_btns = {}
        filter_cols = 4
        for i, label in enumerate(FILTER_TYPES):
            display = FILTER_DISPLAY_LABELS.get(label, label)
            btn = QPushButton(display)
            btn.setFixedHeight(28)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(label if display != label else "")
            btn.setStyleSheet(_filter_chip_style(label == "All"))
            btn.clicked.connect(lambda checked, lb=label: self._set_filter(lb))
            fl.addWidget(btn, i // filter_cols, i % filter_cols)
            self._filter_btns[label] = btn
        filter_outer.addLayout(fl)
        l.addWidget(filter_frame)

        # ── Search ──────────────────────────────────────────────────────────
        search_frame = QFrame()
        search_frame.setObjectName("sidebarSearchWrap")
        search_frame.setFixedHeight(48)
        search_frame.setStyleSheet(_sidebar_search_wrap_style())
        sl = QHBoxLayout(search_frame)
        sl.setContentsMargins(12, 8, 12, 8)
        sl.setSpacing(0)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search files…")
        self.search.setStyleSheet(_sidebar_search_field_style())
        self.search.textChanged.connect(self._on_search)
        sl.addWidget(self.search)
        l.addWidget(search_frame)

        # ── Tree widget ─────────────────────────────────────────────────────
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(1)
        self.tree.setStyleSheet(_sidebar_tree_style())
        self.tree.verticalScrollBar().setStyleSheet(StyleManager.SCROLLBAR_STYLE)
        self.tree.setMinimumWidth(220)
        self.tree.setMaximumWidth(400)
        self.tree.setIndentation(18)
        self.tree.setAnimated(True)
        self.tree.itemExpanded.connect(self._on_expand)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_tree_context)
        l.addWidget(self.tree, 1)

        # ── Footer info ─────────────────────────────────────────────────────
        self.info = QLabel()
        self.info.setStyleSheet(_sidebar_footer_style())
        l.addWidget(self.info)

    def _set_filter(self, label):
        self._current_filter = label
        for lbl, btn in self._filter_btns.items():
            btn.setStyleSheet(_filter_chip_style(lbl == label))
        self._rebuild()

    def _on_search(self, text):
        self._filter_text = text.lower().strip()
        self._rebuild()

    def load_data(self, data):
        self.file_data = data
        self.tree.clear()
        total = 0
        for pak_name in sorted(data.keys()):
            count = data[pak_name]
            display = pak_name.replace('default/', '').replace('resources.pak', 'resources')
            pak_item = QTreeWidgetItem([f"{display}  ({count})"])
            pak_item.setData(0, Qt.ItemDataRole.UserRole, ('pak', pak_name, ''))
            pak_item.setChildIndicatorPolicy(
                QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator
            )
            self.tree.addTopLevelItem(pak_item)
            total += count
        self.info.setText(f"{total:,} files  across  {len(data)} PAKs")

    def _rebuild(self):
        q = self._filter_text
        filter_exts = FILTER_TYPES.get(self._current_filter)
        is_all = self._current_filter == 'All'
        is_other = self._current_filter == 'Other'
        all_exts = set()
        for k, v in FILTER_TYPES.items():
            if k not in ('All', 'Other') and v:
                all_exts.update(v)
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()):
            pak_item = root.child(i)
            pak_name = pak_item.data(0, Qt.ItemDataRole.UserRole)[1]
            if not q and is_all:
                pak_item.setHidden(False)
                pak_item.takeChildren()
                orig_count = self.file_data.get(pak_name, 0)
                pak_item.setText(
                    0,
                    f"{pak_name.replace('default/', '').replace('resources.pak', 'resources')}  ({orig_count:,})"
                )
                continue
            pak_item.takeChildren()
            entries = list_pak_files(pak_name)
            total = 0
            for path, size, is_text in entries:
                ext = os.path.splitext(path)[1].lower()
                if '.texture.asset' in path:
                    ext = '.texture.asset'
                if q and q not in path.lower():
                    continue
                if not is_all:
                    if is_other:
                        if ext in all_exts:
                            continue
                    elif ext not in filter_exts:
                        continue
                total += 1
                if total > 500:
                    continue
                fname = path.split('/')[-1]
                item = QTreeWidgetItem([fname])
                item.setData(0, Qt.ItemDataRole.UserRole, ('file', pak_name, path, size, is_text))
                item.setToolTip(0, f"{path}  ({size:,} bytes)")
                pak_item.addChild(item)
            if total > 500:
                extra = QTreeWidgetItem([f"... and {total-500} more"])
                extra.setFlags(extra.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                pak_item.addChild(extra)
            pak_item.setHidden(total == 0)
            if total > 0:
                pak_item.setExpanded(True)
                pak_item.setText(
                    0,
                    f"{pak_name.replace('default/', '').replace('resources.pak', 'resources')}  ({total})"
                )

    def _on_expand(self, item):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data or data[0] not in ('pak', 'dir'):
            return
        if item.childCount() > 0:
            return
        pak_name = data[1]
        prefix = data[2] if len(data) > 2 else ''

        filter_exts = FILTER_TYPES.get(self._current_filter)
        is_all = self._current_filter == 'All'
        is_other = self._current_filter == 'Other'
        all_exts = set()
        if is_other:
            for k, v in FILTER_TYPES.items():
                if k not in ('All', 'Other') and v:
                    all_exts.update(v)

        all_entries = list_pak_files(pak_name)
        if not all_entries:
            return

        prefix_slash = prefix + '/' if prefix else ''
        dirs_seen = set()
        files_added = 0
        for path, size, is_text in all_entries:
            if prefix_slash and not path.startswith(prefix_slash):
                continue
            rel = path[len(prefix_slash):] if prefix_slash else path.lstrip('/')
            if not rel:
                continue
            ext = os.path.splitext(path)[1].lower()
            if '.texture.asset' in path:
                ext = '.texture.asset'
            if not is_all:
                if is_other:
                    if ext in all_exts:
                        continue
                elif ext not in filter_exts:
                    continue
            parts = rel.split('/')
            first_seg = parts[0]
            full_first = prefix + '/' + first_seg if prefix else first_seg
            if first_seg in dirs_seen:
                continue
            dirs_seen.add(first_seg)
            if len(parts) > 1:
                node = QTreeWidgetItem([first_seg])
                node.setData(0, Qt.ItemDataRole.UserRole, ('dir', pak_name, full_first))
                node.setToolTip(0, full_first)
                node.setChildIndicatorPolicy(
                    QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator
                )
                item.addChild(node)
            else:
                node = QTreeWidgetItem([first_seg])
                node.setData(
                    0, Qt.ItemDataRole.UserRole,
                    ('file', pak_name, path, size, is_text)
                )
                node.setToolTip(0, f"{path}  ({size:,} bytes)")
                item.addChild(node)
                files_added += 1
            if files_added > 5000:
                break
        if files_added > 100:
            item.setToolTip(0, f"{prefix} — first entries (expand subdirs for more)")

    def _on_tree_context(self, pos):
        item = self.tree.itemAt(pos)
        if not item: return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data or data[0] != 'file': return
        menu = QMenu(self)
        c = StyleManager.DARK_THEME
        menu.setStyleSheet(
            f"QMenu {{ background: {c['card_bg']}; border: 1px solid {c['border']}; padding: 4px; border-radius: 6px; }}"
            f"QMenu::item {{ padding: 6px 18px; border-radius: 4px; font-size: 12px; color: {c['text_secondary']}; }}"
            f"QMenu::item:selected {{ background: {_rgba(240, 184, 0, 24)}; color: {c['accent']}; }}"
        )
        menu.addAction("Preview").triggered.connect(lambda: self.window()._on_tree_item(item, None))
        def _export_item():
            self.window()._on_tree_item(item, None)
            self.window()._export_current()
        menu.addAction("Export").triggered.connect(_export_item)
        menu.addSeparator()
        menu.addAction("Replace File...").triggered.connect(lambda: self._request_replace(data))
        if '.texture.asset' in data[2]:
            menu.addAction("Replace Texture…").triggered.connect(
                lambda: self._request_replace_texture(data))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _request_replace_texture(self, data):
        pw = self.window()
        if hasattr(pw, '_replace_texture'):
            pw._replace_texture(data)

    def _request_replace(self, data):
        """Emit replace request to MainWindow via parent."""
        pw = self.window()
        if hasattr(pw, '_replace_any_file'):
            pw._replace_any_file(data)

    def current_item_data(self):
        item = self.tree.currentItem()
        if item:
            return item.data(0, Qt.ItemDataRole.UserRole)
        return None