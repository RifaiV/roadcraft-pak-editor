"""UI colour tokens, stylesheet helpers, toolbar icons, and button factories."""
import app._paths  # noqa: F401

__all__ = [
    "C", "BG", "PANEL", "CARD", "BORDER", "TEXT", "TEXT2", "ACCENT_C",
    "SIDEBAR_FONT", "FILTER_DISPLAY_LABELS",
    "_rgba", "_accent_a", "_THUMB_PLACEHOLDER_STYLE",
    "_icon_folder", "_icon_file", "_icon_chevron_right",
    "_icon_edit", "_icon_save", "_icon_restore", "_icon_music", "_icon_palette", "_icon_grid", "_icon_sliders",
    "_make_icon", "_vsep", "_filter_btn_style", "_filter_chip_style", "_action_btn", "_small_edit_btn",
    "_toolbar_game_path_stylesheet", "_game_path_stylesheet", "_nav_pill_style",
    "_sidebar_header_style", "_sidebar_section_label_style", "_sidebar_hint_style",
    "_sidebar_search_wrap_style", "_sidebar_search_field_style",
    "_sidebar_list_style", "_sidebar_tree_style", "_sidebar_footer_style",
]

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QFrame, QPushButton

from app.style import StyleManager
from app.widgets import ACCENT, _svg_icon, _STROKE

# Colour tokens (keep in sync with StyleManager)
C = StyleManager.DARK_THEME
BG = C['background']
PANEL = C['panel_bg']
CARD = C['card_bg']
BORDER = C['border']
TEXT = C['text']
TEXT2 = C['text_secondary']
ACCENT_C = C['accent']

# Sidebar typography — one scale, one family (matches Fusion + Windows UI).
SIDEBAR_FONT = "Segoe UI"

# Shorter chip labels so filters stay readable in a narrow sidebar.
FILTER_DISPLAY_LABELS = {
    "Texture Assets": "Tex Assets",
    "Icons (BSVG)": "BSVG",
    "Materials": "Materials",
    "Scripts": "Scripts",
    "Shaders": "Shaders",
    "Images": "Images",
    "Models": "Models",
    "Audio": "Audio",
    "Fonts": "Fonts",
    "Text": "Text",
    "PCT": "PCT",
    "Other": "Other",
    "All": "All",
}


def _rgba(r: int, g: int, b: int, a: int) -> str:
    """Qt 6.6+ stylesheet rgba() alpha must be 0.0–1.0 (not 0–255)."""
    return f"rgba({r}, {g}, {b}, {a / 255:.4f})"


def _accent_a(a: int) -> str:
    return _rgba(240, 184, 0, a)


_THUMB_PLACEHOLDER_STYLE = (
    "background: #121212; border: none; border-radius: 4px; min-width: {w}px; min-height: {h}px;"
)


def _icon_folder(size=14, color=TEXT2):
    body = (
        f'<path {_STROKE.replace("currentColor", color)} '
        f'd="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>'
    )
    return _svg_icon(body, size)


def _icon_file(size=14, color=TEXT2):
    body = (
        f'<path {_STROKE.replace("currentColor", color)} '
        f'd="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/>'
        f'<polyline {_STROKE.replace("currentColor", color)} points="13 2 13 9 20 9"/>'
    )
    return _svg_icon(body, size)


def _icon_chevron_right(size=12, color=TEXT2):
    body = f'<polyline {_STROKE.replace("currentColor", color)} points="9 18 15 12 9 6"/>'
    return _svg_icon(body, size)


def _icon_edit(size=14, color=ACCENT):
    body = (
        f'<path {_STROKE.replace("currentColor", color)} '
        f'd="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>'
        f'<path {_STROKE.replace("currentColor", color)} '
        f'd="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>'
    )
    return _svg_icon(body, size)


def _icon_save(size=14, color="#0A0A0A"):
    body = (
        f'<path {_STROKE.replace("currentColor", color)} '
        f'd="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/>'
        f'<polyline {_STROKE.replace("currentColor", color)} points="17 21 17 13 7 13 7 21"/>'
        f'<polyline {_STROKE.replace("currentColor", color)} points="7 3 7 8 15 8"/>'
    )
    return _svg_icon(body, size)


def _icon_restore(size=14, color=TEXT2):
    body = (
        f'<path {_STROKE.replace("currentColor", color)} '
        f'd="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z"/>'
        f'<path fill="none" {_STROKE.replace("currentColor", color)} '
        f'd="M12 6v6l4 2"/>'
    )
    return _svg_icon(body, size)


def _icon_music(size=14, color=TEXT2):
    body = (
        f'<path {_STROKE.replace("currentColor", color)} '
        f'd="M9 18V5l12-2v13"/>'
        f'<circle {_STROKE.replace("currentColor", color)} cx="6" cy="18" r="3"/>'
        f'<circle {_STROKE.replace("currentColor", color)} cx="18" cy="16" r="3"/>'
    )
    return _svg_icon(body, size)


def _icon_palette(size=14, color=TEXT2):
    body = (
        f'<circle {_STROKE.replace("currentColor", color)} cx="12" cy="12" r="9"/>'
        f'<circle fill="{color}" cx="7.5" cy="10.5" r="1.5"/>'
        f'<circle fill="{color}" cx="12" cy="7.5" r="1.5"/>'
        f'<circle fill="{color}" cx="16.5" cy="10.5" r="1.5"/>'
        f'<circle fill="{color}" cx="16" cy="15" r="1.5"/>'
        f'<circle fill="{color}" cx="8" cy="15" r="1.5"/>'
    )
    return _svg_icon(body, size)


def _icon_grid(size=14, color=TEXT2):
    body = (
        f'<rect {_STROKE.replace("currentColor", color)} x="3" y="3" width="7" height="7"/>'
        f'<rect {_STROKE.replace("currentColor", color)} x="14" y="3" width="7" height="7"/>'
        f'<rect {_STROKE.replace("currentColor", color)} x="14" y="14" width="7" height="7"/>'
        f'<rect {_STROKE.replace("currentColor", color)} x="3" y="14" width="7" height="7"/>'
    )
    return _svg_icon(body, size)


def _icon_sliders(size=14, color=TEXT2):
    body = (
        f'<line {_STROKE.replace("currentColor", color)} x1="4" y1="6" x2="20" y2="6"/>'
        f'<line {_STROKE.replace("currentColor", color)} x1="4" y1="12" x2="20" y2="12"/>'
        f'<line {_STROKE.replace("currentColor", color)} x1="4" y1="18" x2="20" y2="18"/>'
        f'<circle fill="{color}" cx="9" cy="6" r="2.2"/>'
        f'<circle fill="{color}" cx="15" cy="12" r="2.2"/>'
        f'<circle fill="{color}" cx="11" cy="18" r="2.2"/>'
    )
    return _svg_icon(body, size)


def _make_icon(pm: QPixmap) -> QIcon:
    return QIcon(pm)


def _vsep():
    s = QFrame()
    s.setFrameShape(QFrame.Shape.VLine)
    s.setFixedWidth(1)
    s.setStyleSheet(f"background: {BORDER}; border: none;")
    s.setFixedHeight(24)
    return s


def _game_path_stylesheet(*, compact: bool = False) -> str:
    h = "28px" if compact else "34px"
    browse = "32px" if compact else "36px"
    return (
        f"QFrame#gamePathWrap {{ background: #1E1E1E; border: 1px solid #3A3A3A;"
        " border-radius: 6px; }"
        "QFrame#gamePathWrap:hover { border-color: #4A4A4A; background: #282828; }"
        f"QLineEdit#gamePathEdit {{ background: transparent; color: {TEXT}; border: none;"
        f" padding: 0 8px; font-size: 10px; min-height: {h}; }}"
        f"QPushButton#gamePathBrowse {{ background: transparent; color: {TEXT2};"
        " border: none; border-left: 1px solid #3A3A3A; border-radius: 0 5px 5px 0;"
        f" padding: 0; min-width: {browse}; max-width: {browse}; }}"
        f"QPushButton#gamePathBrowse:hover {{ color: {ACCENT_C}; background: #2A2A2A; }}"
    )


def _toolbar_game_path_stylesheet() -> str:
    return _game_path_stylesheet(compact=False)


def _nav_pill_style(active: bool) -> str:
    if active:
        return (
            f"QPushButton {{ background: {_rgba(240, 184, 0, 18)}; color: {ACCENT_C};"
            f" border: 1px solid {_rgba(240, 184, 0, 60)}; border-radius: 8px;"
            " padding: 0 14px; font-size: 12px; font-weight: 700; }"
            f"QPushButton:hover {{ background: {_rgba(240, 184, 0, 28)}; }}"
        )
    return (
        f"QPushButton {{ background: transparent; color: {TEXT2};"
        " border: 1px solid transparent; border-radius: 8px;"
        " padding: 0 14px; font-size: 12px; font-weight: 600; }"
        f"QPushButton:hover {{ background: {_rgba(255, 255, 255, 6)}; color: {TEXT};"
        " border-color: #333; }"
    )


def _filter_btn_style(active: bool) -> str:
    """Legacy alias — prefer _filter_chip_style for sidebar filters."""
    return _filter_chip_style(active)


def _filter_chip_style(active: bool) -> str:
    if active:
        return (
            f"QPushButton {{ background: {_accent_a(20)}; color: {ACCENT_C};"
            f" border: 1px solid {_rgba(240, 184, 0, 90)}; border-radius: 6px;"
            f" padding: 4px 8px; font-family: '{SIDEBAR_FONT}'; font-size: 10px;"
            " font-weight: 600; }"
            f"QPushButton:hover {{ background: {_accent_a(28)}; }}"
        )
    return (
        f"QPushButton {{ background: {CARD}; color: {TEXT2};"
        f" border: 1px solid {BORDER}; border-radius: 6px;"
        f" padding: 4px 8px; font-family: '{SIDEBAR_FONT}'; font-size: 10px;"
        " font-weight: 500; }"
        f"QPushButton:hover {{ color: {TEXT}; border-color: #3A3A3A;"
        f" background: {PANEL}; }}"
    )


def _sidebar_header_style() -> str:
    return (
        f"QFrame#sidebarHeader {{ background: {PANEL};"
        f" border-bottom: 1px solid {BORDER}; }}"
    )


def _sidebar_section_label_style() -> str:
    return (
        f"color: {TEXT}; font-family: '{SIDEBAR_FONT}'; font-size: 13px;"
        " font-weight: 600; border: none; background: transparent;"
    )


def _sidebar_hint_style() -> str:
    return (
        f"color: {TEXT2}; font-family: '{SIDEBAR_FONT}'; font-size: 11px;"
        " border: none; background: transparent;"
    )


def _sidebar_search_wrap_style() -> str:
    return (
        f"QFrame#sidebarSearchWrap {{ background: {PANEL};"
        f" border-bottom: 1px solid {BORDER}; }}"
    )


def _sidebar_search_field_style() -> str:
    return (
        f"QLineEdit {{ background: {CARD}; color: {TEXT};"
        f" border: 1px solid {BORDER}; border-radius: 8px;"
        f" padding: 7px 10px; font-family: '{SIDEBAR_FONT}'; font-size: 11px; }}"
        f"QLineEdit:focus {{ border-color: {ACCENT_C}; }}"
        f"QLineEdit::placeholder {{ color: {TEXT2}; }}"
    )


def _sidebar_list_style() -> str:
    return (
        f"QListWidget {{ border: none; background: {BG}; outline: none;"
        " padding: 4px 2px; }"
        f"QListWidget::item {{ padding: 9px 12px; border: none; border-radius: 6px;"
        f" margin: 1px 6px; color: {TEXT2}; font-family: '{SIDEBAR_FONT}';"
        " font-size: 12px; font-weight: 500; }"
        f"QListWidget::item:selected {{ background: {_accent_a(15)}; color: {ACCENT_C};"
        f" border-left: 2px solid {ACCENT_C}; font-weight: 600; }}"
        f"QListWidget::item:hover:!selected {{ background: {_rgba(255, 255, 255, 5)};"
        f" color: {TEXT}; }}"
    )


def _sidebar_tree_style() -> str:
    return (
        f"QTreeWidget {{ border: none; background: {BG}; outline: none;"
        f" padding: 4px 2px; font-family: '{SIDEBAR_FONT}'; font-size: 12px; }}"
        f"QTreeWidget::item {{ padding: 7px 10px; border: none; border-radius: 6px;"
        f" margin: 1px 4px; color: {TEXT2}; min-height: 20px; }}"
        f"QTreeWidget::item:selected {{ background: {_accent_a(18)}; color: {ACCENT_C};"
        " font-weight: 600; }"
        f"QTreeWidget::item:hover:!selected {{ background: {_rgba(255, 255, 255, 5)};"
        f" color: {TEXT}; }}"
        "QTreeWidget::branch:has-children:!has-siblings:closed,"
        "QTreeWidget::branch:closed:has-children:has-siblings { border-image: none; image: none; }"
        "QTreeWidget::branch:open:has-children:!has-siblings,"
        "QTreeWidget::branch:open:has-children:has-siblings { border-image: none; image: none; }"
    )


def _sidebar_footer_style() -> str:
    return (
        f"color: {TEXT2}; font-family: '{SIDEBAR_FONT}'; font-size: 11px;"
        f" padding: 8px 12px; background: {PANEL};"
        f" border-top: 1px solid {BORDER}; border: none;"
        f" border-top: 1px solid {BORDER};"
    )


def _action_btn(label, icon_pm=None, primary=False):
    btn = QPushButton(label)
    if icon_pm:
        btn.setIcon(QIcon(icon_pm))
        btn.setIconSize(QSize(13, 13))
    btn.setFixedHeight(32)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        btn.setStyleSheet(
            f"QPushButton {{ background: {ACCENT_C}; color: #0A0A0A;"
            " border: none; border-radius: 8px; padding: 0 16px;"
            " font-weight: 800; font-size: 11px; }"
            " QPushButton:hover { background: #FFD633; }"
            " QPushButton:pressed { background: #C89600; }"
        )
    else:
        btn.setStyleSheet(
            "QPushButton { background: #1a1a1a; color: #999;"
            " border: 1px solid #2E2E2E; border-radius: 8px; padding: 0 14px; font-size: 11px; }"
            f" QPushButton:hover {{ color: {TEXT}; border-color: #444;"
            f" background: #222; }}"
            " QPushButton:pressed { background: #161616; }"
        )
    return btn


def _small_edit_btn(label, icon_pm=None, style='ghost'):
    btn = QPushButton(label)
    if icon_pm:
        btn.setIcon(QIcon(icon_pm))
        btn.setIconSize(QSize(13, 13))
    btn.setFixedHeight(26)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if style == 'primary':
        btn.setStyleSheet(
            f"QPushButton {{ background: {ACCENT_C}; color: #0A0A0A;"
            "border: none; border-radius: 5px; padding: 0 12px;"
            "font-weight: 700; font-size: 10px; }"
            "QPushButton:hover { background: #FFD633; }"
        )
    elif style == 'accent-outline':
        btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {ACCENT_C};"
            f"border: 1px solid {ACCENT_C}; border-radius: 5px; padding: 0 12px; font-size: 10px; }}"
            f"QPushButton:hover {{ background: {_accent_a(12)}; }}"
        )
    else:
        btn.setStyleSheet(
            "QPushButton { background: transparent; color: #888;"
            "border: 1px solid #333; border-radius: 5px; padding: 0 12px; font-size: 10px; }"
            f"QPushButton:hover {{ color: {ACCENT_C}; border-color: #555; }}"
        )
    return btn
