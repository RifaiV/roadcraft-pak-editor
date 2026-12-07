from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLayout,
    QScrollArea, QLabel, QPushButton, QFileDialog, QFrame, QMenu,
    QSizePolicy,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize, QRect, QPoint, QRectF
from PyQt6.QtGui import (
    QPixmap, QShortcut, QKeySequence, QPainter, QColor, QPainterPath,
    QLinearGradient, QFont, QPen,
)
from PyQt6.QtSvg import QSvgRenderer

from lib.texture_loader import get_texture_pixmap, get_font_bytes
from app.style import StyleManager


# ---------------------------------------------------------------------------
# Inline SVG icon helpers (no emoji, no external files)
# ---------------------------------------------------------------------------

def _svg_icon(svg_body: str, size: int = 16) -> QPixmap:
    """Render a tiny inline SVG string to a QPixmap at `size`x`size`."""
    xml = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'width="{size}" height="{size}">{svg_body}</svg>'
    ).encode()
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    r = QSvgRenderer(xml)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p)
    p.end()
    return pm


# Common SVG path shapes (stroke icons, no fill unless noted)
_STROKE = 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'


def icon_export(size=16, color="#F0B800") -> QPixmap:
    body = (
        f'<polyline {_STROKE.replace("currentColor", color)} points="8 17 12 21 16 17"/>'
        f'<line {_STROKE.replace("currentColor", color)} x1="12" y1="12" x2="12" y2="21"/>'
        f'<path {_STROKE.replace("currentColor", color)} d="M20.88 18.09A5 5 0 0 0 18 9h-1.26A8 8 0 1 0 3 16.29"/>'
    )
    return _svg_icon(body, size)


def icon_fullscreen(size=16, color="#999") -> QPixmap:
    body = (
        f'<polyline {_STROKE.replace("currentColor", color)} points="15 3 21 3 21 9"/>'
        f'<polyline {_STROKE.replace("currentColor", color)} points="9 21 3 21 3 15"/>'
        f'<line {_STROKE.replace("currentColor", color)} x1="21" y1="3" x2="14" y2="10"/>'
        f'<line {_STROKE.replace("currentColor", color)} x1="3" y1="21" x2="10" y2="14"/>'
    )
    return _svg_icon(body, size)


def icon_close(size=16, color="#999") -> QPixmap:
    body = (
        f'<line {_STROKE.replace("currentColor", color)} x1="18" y1="6" x2="6" y2="18"/>'
        f'<line {_STROKE.replace("currentColor", color)} x1="6" y1="6" x2="18" y2="18"/>'
    )
    return _svg_icon(body, size)


def icon_play(size=16, color="#0A0A0A") -> QPixmap:
    body = f'<polygon fill="{color}" points="5 3 19 12 5 21 5 3"/>'
    return _svg_icon(body, size)


def icon_pause(size=16, color="#0A0A0A") -> QPixmap:
    body = (
        f'<rect fill="{color}" x="6" y="4" width="4" height="16"/>'
        f'<rect fill="{color}" x="14" y="4" width="4" height="16"/>'
    )
    return _svg_icon(body, size)


def icon_stop(size=14, color="#999") -> QPixmap:
    body = f'<rect fill="{color}" x="4" y="4" width="16" height="16" rx="2"/>'
    return _svg_icon(body, size)


def icon_volume(size=16, color="#999") -> QPixmap:
    body = (
        f'<polygon {_STROKE.replace("currentColor", color)} fill="{color}" opacity="0.6" points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/>'
        f'<path {_STROKE.replace("currentColor", color)} d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"/>'
    )
    return _svg_icon(body, size)


# ---------------------------------------------------------------------------
# FlowLayout
# ---------------------------------------------------------------------------

class FlowLayout(QLayout):
    def __init__(self, parent=None, margin=12, spacing=8):
        super().__init__(parent)
        self.setContentsMargins(margin, margin, margin, margin)
        self.setSpacing(spacing)
        self._items = []

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return QSize(200, 200)

    def minimumSize(self):
        return QSize(100, 100)

    def addWidget(self, widget, *_args):
        super().addWidget(widget)

    def _do_layout(self, rect, only_height):
        m = self.contentsMargins()
        x = rect.x() + m.left()
        y = rect.y() + m.top()
        line_h = 0
        spacing = self.spacing()
        right_edge = rect.x() + rect.width() - m.right()

        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            sz = widget.minimumSize() if widget is not None else item.sizeHint()
            w = sz.width() if sz.width() > 0 else item.sizeHint().width()
            h = sz.height() if sz.height() > 0 else item.sizeHint().height()
            if x + w > right_edge and line_h > 0:
                x = rect.x() + m.left()
                y += line_h + spacing
                line_h = 0
            if not only_height:
                item.setGeometry(QRect(x, y, w, h))
            x += w + spacing
            line_h = max(line_h, h)
        return y + line_h + m.bottom() - rect.y()


# ---------------------------------------------------------------------------
# ThumbLoader
# ---------------------------------------------------------------------------

class ThumbLoader(QThread):
    thumb_ready = pyqtSignal(str, object)
    progress = pyqtSignal(int, int)

    def __init__(self, items, thumb_limit: int = 0, preview_max_dim: int = 0):
        super().__init__()
        self.items = items
        self.thumb_limit = thumb_limit
        self.preview_max_dim = preview_max_dim
        self._stop = False

    def run(self):
        from lib.texture_loader import get_texture_thumb_qimage, get_texture_qimage
        total = len(self.items)
        decode_cap = min(total, self.thumb_limit) if self.thumb_limit > 0 else total
        for i, (name, path) in enumerate(self.items):
            if self._stop:
                return
            if i < decode_cap:
                if self.preview_max_dim > 0:
                    qimg = get_texture_thumb_qimage(path, self.preview_max_dim)
                else:
                    qimg = get_texture_qimage(path)
                self.thumb_ready.emit(path, qimg)
            if (i + 1) % 8 == 0 or (i + 1) == total:
                self.progress.emit(i + 1, total)

    def quit_now(self):
        self._stop = True


# ---------------------------------------------------------------------------
# ThumbCard
# ---------------------------------------------------------------------------

CARD_RADIUS = 8
CARD_IMG_RADIUS = 6
ACCENT = "#F0B800"

from app.theme import _accent_a, _rgba  # noqa: E402

CARD_BG = "#181B20"
CARD_BORDER = "#262A32"
CARD_BORDER_SEL = "#F0B800"
TEXT_SEC = "#9499A3"


class ThumbCard(QFrame):
    clicked = pyqtSignal()
    double_clicked = pyqtSignal()
    export_requested = pyqtSignal(str, str)
    locate_requested = pyqtSignal(str, str)

    def __init__(self, name, path, size):
        super().__init__()
        self.path = path
        self.card_name = name
        self._card_size = size
        self._selected = False
        self._hovered = False
        self.setFixedSize(size + 4, size + 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(path)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._build()

    def _build(self):
        v = QVBoxLayout(self)
        v.setSpacing(0)
        v.setContentsMargins(4, 4, 4, 4)

        # Image container
        img_container = QFrame()
        img_container.setFixedSize(self._card_size - 4, self._card_size - 4)
        img_container.setStyleSheet(
            f"background: #111; border-radius: {CARD_IMG_RADIUS}px; border: none;"
        )
        img_lo = QVBoxLayout(img_container)
        img_lo.setContentsMargins(0, 0, 0, 0)

        self.lbl_img = QLabel()
        self.lbl_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_img.setStyleSheet("background: transparent; border: none;")
        img_lo.addWidget(self.lbl_img)

        # BSVG badge
        if self.path.endswith('.bsvg'):
            badge = QLabel("SVG")
            badge.setStyleSheet(
                f"color: {ACCENT}; font-size: 8px; font-weight: 700;"
                f"background: {_rgba(0, 0, 0, 180)}; border: 1px solid {ACCENT};"
                "border-radius: 3px; padding: 0 4px;"
            )
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setFixedHeight(14)
            badge.setParent(img_container)
            badge.move(4, 4)
            badge.raise_()

        v.addWidget(img_container)

        # Name label
        name_display = self.card_name
        if len(name_display) > 22:
            name_display = name_display[:19] + "..."
        self.lbl_name = QLabel(name_display)
        self.lbl_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_name.setStyleSheet(
            f"color: {TEXT_SEC}; font-size: 9px; border: none;"
            "background: transparent; padding: 2px 0;"
        )
        self.lbl_name.setFixedWidth(self._card_size - 4)
        v.addWidget(self.lbl_name)

    def sizeHint(self):
        return QSize(self._card_size + 4, self._card_size + 32)

    def set_pixmap(self, pm):
        if pm:
            s = self._card_size - 12
            scaled = pm.scaled(
                s, s,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.lbl_img.setPixmap(scaled)
        else:
            self.lbl_img.setText("N/A")
            self.lbl_img.setStyleSheet(
                f"color: {TEXT_SEC}; font-size: 9px; background: transparent; border: none;"
            )

    def set_selected(self, sel):
        self._selected = sel
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        # Background
        bg = QColor("#222222") if self._hovered and not self._selected else QColor(CARD_BG)
        if self._selected:
            bg = QColor(30, 26, 10)
        p.setBrush(bg)

        # Border
        border_color = QColor(CARD_BORDER_SEL) if self._selected else (
            QColor("#3A3A3A") if self._hovered else QColor(CARD_BORDER)
        )
        pen = QPen(border_color, 1.5 if self._selected else 1.0)
        p.setPen(pen)
        p.drawRoundedRect(r, CARD_RADIUS, CARD_RADIUS)

        # Selection glow strip at top
        if self._selected:
            glow_r = QRectF(r.x() + 8, r.y(), r.width() - 16, 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(glow_r, 1, 1)

        p.end()

    def enterEvent(self, e):
        self._hovered = True
        self.update()

    def leaveEvent(self, e):
        self._hovered = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            menu.setStyleSheet(
                f"QMenu {{ background: #1E1E1E; border: 1px solid #333; padding: 4px;"
                f"border-radius: 8px; }}"
                f"QMenu::item {{ padding: 7px 20px; border-radius: 4px; font-size: 11px;"
                f"color: #CCC; }}"
                f"QMenu::item:selected {{ background: {_accent_a(20)}; color: {ACCENT}; }}"
                f"QMenu::separator {{ background: #2A2A2A; height: 1px; margin: 3px 10px; }}"
            )
            act_view = menu.addAction("View full size")
            act_view.triggered.connect(self.double_clicked)
            menu.addSeparator()
            act_export = menu.addAction(f'Export  "{self.card_name}"')
            act_export.triggered.connect(
                lambda: self.export_requested.emit(self.path, self.card_name)
            )
            menu.addSeparator()
            act_locate = menu.addAction(f'Locate in Files')
            act_locate.triggered.connect(
                lambda: self.locate_requested.emit(self.path, self.card_name)
            )
            menu.exec(e.globalPosition().toPoint())
            return
        self.clicked.emit()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit()


# ---------------------------------------------------------------------------
# ThumbGrid
# ---------------------------------------------------------------------------

class ThumbGrid(QWidget):
    selection_changed = pyqtSignal(list)
    preview_requested = pyqtSignal(str, str)
    export_requested = pyqtSignal(str, str)
    locate_requested = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        self.cards = {}
        self.selected = set()
        self.cell_size = 148
        self.setLayout(FlowLayout(self, margin=12, spacing=8))
        self.setStyleSheet("background: transparent;")

    def clear(self):
        while self.layout().count():
            item = self.layout().takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()
        self.cards.clear()
        self.selected.clear()

    def populate(self, items):
        self.cell_size = 148
        self.clear()
        for name, path in items:
            card = ThumbCard(name, path, self.cell_size)
            card.clicked.connect(lambda p=path, n=name: self._on_card_click(p, n))
            card.double_clicked.connect(
                lambda p=path, n=name: self.preview_requested.emit(p, n)
            )
            card.export_requested.connect(self.export_requested.emit)
            card.locate_requested.connect(self.locate_requested.emit)
            self.cards[path] = card
            self.layout().addWidget(card)

    def _on_card_click(self, path, name):
        if path in self.selected:
            self.selected.remove(path)
        else:
            self.selected.add(path)
        for p, card in self.cards.items():
            card.set_selected(p in self.selected)
        self.selection_changed.emit(list(self.selected))

    def set_thumb(self, path, pixmap):
        if path in self.cards:
            self.cards[path].set_pixmap(pixmap)

    def get_selected_paths(self):
        return list(self.selected)

    def select_all(self):
        self.selected = set(self.cards.keys())
        for p, card in self.cards.items():
            card.set_selected(True)
        self.selection_changed.emit(list(self.selected))

    def clear_selection(self):
        self.selected.clear()
        for p, card in self.cards.items():
            card.set_selected(False)
        self.selection_changed.emit([])

    def show_preview(self, path, name):
        """Show a single file as a large preview card."""
        self.clear()
        self.cell_size = 300
        card = ThumbCard(name, path, self.cell_size)
        card.clicked.connect(lambda p=path, n=name: self._on_card_click(p, n))
        card.double_clicked.connect(
            lambda p=path, n=name: self.preview_requested.emit(p, n)
        )
        card.export_requested.connect(self.export_requested.emit)
        self.cards[path] = card
        self.layout().addWidget(card)


# ---------------------------------------------------------------------------
# IconButton — small square button with a QPixmap icon
# ---------------------------------------------------------------------------

class IconButton(QPushButton):
    def __init__(self, pixmap: QPixmap, tooltip: str = "", size: int = 32):
        super().__init__()
        self.setIcon(pixmap)  # type: ignore[arg-type]
        from PyQt6.QtGui import QIcon
        self.setIcon(QIcon(pixmap))
        self.setIconSize(QSize(16, 16))
        self.setFixedSize(size, size)
        if tooltip:
            self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 6px; }"
            f"QPushButton:hover {{ background: {_rgba(255, 255, 255, 8)}; }}"
            f"QPushButton:pressed {{ background: {_rgba(255, 255, 255, 14)}; }}"
        )


# ---------------------------------------------------------------------------
# PreviewWindow
# ---------------------------------------------------------------------------

class PreviewWindow(QWidget):
    def __init__(self):
        super().__init__(None)
        c = StyleManager.DARK_THEME
        from app.branding import APP_TITLE
        self.setWindowTitle(f"Preview — {APP_TITLE}")
        self.setStyleSheet(f"background: {c['background']};")
        self.setMinimumSize(900, 650)
        self.resize(1200, 800)
        self._fullscreen = False
        self._saved_geo = None
        self.current_path = None

        self._build()
        QShortcut(QKeySequence(Qt.Key.Key_F11), self, self.toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self._handle_esc)

    def _build(self):
        c = StyleManager.DARK_THEME
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Header bar ──────────────────────────────────────────────────────
        header = QFrame()
        header.setFixedHeight(52)
        header.setStyleSheet(
            f"QFrame {{ background: {c['panel_bg']};"
            f"border-bottom: 1px solid {c['border']}; }}"
        )
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 0, 12, 0)
        hl.setSpacing(8)

        self.title_label = QLabel("Preview")
        self.title_label.setStyleSheet(
            f"color: {c['accent']}; font-size: 13px; font-weight: 700;"
            "border: none; background: transparent; letter-spacing: 0.3px;"
        )
        hl.addWidget(self.title_label)
        hl.addStretch()

        self._btn_export = self._hdr_btn("Export", icon_export(15, ACCENT), primary=True)
        self._btn_export.clicked.connect(self._export)
        hl.addWidget(self._btn_export)

        self._btn_fs = self._hdr_btn("Fullscreen", icon_fullscreen(15, "#999"))
        self._btn_fs.clicked.connect(self.toggle_fullscreen)
        hl.addWidget(self._btn_fs)

        self._btn_close = self._hdr_btn("Close", icon_close(15, "#999"))
        self._btn_close.clicked.connect(self.hide)
        hl.addWidget(self._btn_close)

        layout.addWidget(header)

        # ── Image scroll area ────────────────────────────────────────────────
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setStyleSheet(
            f"QScrollArea {{ background: {c['background']}; border: none; }}"
            + StyleManager.SCROLLBAR_STYLE
        )
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet(
            f"background: {c['background']}; border: none;"
        )
        self.image_label.setMinimumSize(200, 200)
        self.scroll.setWidget(self.image_label)
        layout.addWidget(self.scroll)

        # ── Footer info bar ──────────────────────────────────────────────────
        self._footer = QFrame()
        self._footer.setFixedHeight(28)
        self._footer.setStyleSheet(
            f"QFrame {{ background: {c['panel_bg']};"
            f"border-top: 1px solid {c['border']}; }}"
        )
        fl = QHBoxLayout(self._footer)
        fl.setContentsMargins(16, 0, 16, 0)
        self._footer_label = QLabel()
        self._footer_label.setStyleSheet(
            f"color: {c['text_secondary']}; font-size: 10px;"
            "border: none; background: transparent;"
        )
        fl.addWidget(self._footer_label)
        fl.addStretch()
        layout.addWidget(self._footer)

    def _hdr_btn(self, text, icon_pm=None, primary=False):
        from PyQt6.QtGui import QIcon
        btn = QPushButton(text)
        if icon_pm:
            btn.setIcon(QIcon(icon_pm))
            btn.setIconSize(QSize(14, 14))
        btn.setFixedHeight(30)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if primary:
            btn.setStyleSheet(
                f"QPushButton {{ background: {ACCENT}; color: #0A0A0A;"
                "border: none; border-radius: 6px; padding: 0 14px;"
                "font-weight: 700; font-size: 11px; }"
                f"QPushButton:hover {{ background: #FFD633; }}"
            )
        else:
            btn.setStyleSheet(
                "QPushButton { background: transparent; color: #888;"
                "border: 1px solid #333; border-radius: 6px; padding: 0 12px;"
                "font-size: 11px; }"
                f"QPushButton:hover {{ color: {ACCENT}; border-color: {ACCENT};"
                f"background: {_accent_a(10)}; }}"
            )
        return btn

    def _handle_esc(self):
        if self._fullscreen:
            self.toggle_fullscreen()
        else:
            self.hide()

    def toggle_fullscreen(self):
        self._fullscreen = not self._fullscreen
        if self._fullscreen:
            self._saved_geo = self.geometry()
            self.showFullScreen()
            self._btn_fs.setText("Exit Fullscreen")
        else:
            self.showNormal()
            if self._saved_geo:
                self.setGeometry(self._saved_geo)
            self._btn_fs.setText("Fullscreen")

    def show_image(self, path, name):
        self.current_path = path
        self.title_label.setText(name)
        if path.endswith('.ttf') or path.endswith('.otf'):
            self._show_font(path, name)
        else:
            pm = get_texture_pixmap(path)
            if pm:
                max_d = 2000
                if pm.width() > max_d or pm.height() > max_d:
                    pm = pm.scaled(
                        max_d, max_d,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                self.image_label.setPixmap(pm)
                self._footer_label.setText(
                    f"{path}   |   {pm.width()} x {pm.height()} px"
                )
            else:
                self.image_label.setText("Cannot decode texture")
                self._footer_label.setText(path)
        self.show()
        self.activateWindow()
        self.raise_()

    def _show_font(self, path, name):
        import tempfile, os
        from PyQt6.QtGui import QFontDatabase, QImage
        data = get_font_bytes(path)
        if not data:
            self.image_label.setText("Cannot load font")
            return
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.ttf')
        tmp_path = tmp.name
        tmp.write(data)
        tmp.close()
        fid = -1
        try:
            fid = QFontDatabase.addApplicationFont(tmp_path)
            if fid < 0:
                self.image_label.setText("Cannot register font")
                return
            families = QFontDatabase.applicationFontFamilies(fid)
            if not families:
                self.image_label.setText("No font family found")
                return
            family = families[0]
            lines = [
                ("The quick brown fox jumps over the lazy dog", 18),
                ("THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG", 15),
                ("0123456789  !@#$%^&*()  ?><", 15),
                (f"Family: {family}   |   File: {name}", 11),
            ]
            lh = 40
            th = len(lines) * lh + 32
            img = QImage(920, th, QImage.Format.Format_ARGB32)
            img.fill(QColor(14, 14, 14, 255))
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            y = 16
            for text, size in lines:
                f = QFont(family, size)
                p.setFont(f)
                p.setPen(QColor(ACCENT) if size >= 15 else QColor("#888888"))
                p.drawText(16, y + size + 2, text)
                y += lh
            p.end()
            self.image_label.setPixmap(QPixmap.fromImage(img))
            self._footer_label.setText(f"{path}   |   Font: {family}")
        finally:
            if fid >= 0:
                QFontDatabase.removeApplicationFont(fid)
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    def _export(self):
        if not self.current_path:
            return
        name = self.current_path.rstrip("/").split("/")[-1]
        if self.current_path.endswith('.ttf') or self.current_path.endswith('.otf'):
            path, _ = QFileDialog.getSaveFileName(
                self, "Save Font", name, "Font (*.ttf *.otf)"
            )
            if path:
                data = get_font_bytes(self.current_path)
                if data:
                    with open(path, 'wb') as f:
                        f.write(data)
        else:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save PNG", f"{name}.png", "PNG (*.png)"
            )
            if path:
                pm = get_texture_pixmap(self.current_path)
                if pm:
                    pm.save(path)

    def mouseDoubleClickEvent(self, e):
        self.toggle_fullscreen()
