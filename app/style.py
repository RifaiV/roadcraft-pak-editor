"""Dark theme for RoadCraft Pak Editor."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication, QStyleFactory


class StyleManager:
    DARK_THEME = {
        "background": "#0C0D10",
        "secondary_bg": "#131519",
        "tertiary_bg": "#1A1D23",
        "text": "#EDEDEF",
        "text_secondary": "#9499A3",
        "accent": "#F0B800",
        "accent_glow": "#FFD940",
        "disabled": "#484D56",
        "border": "#262A32",
        "selection_bg": "#262A32",
        "card_bg": "#181B20",
        "panel_bg": "#121418",
    }

    SCROLL_TRACK_WIDTH = 8
    SCROLL_TRACK_BG = "#111317"
    SCROLL_THUMB_COLOR = "#3A3F4A"
    SCROLL_THUMB_HOVER = "#525866"
    SCROLL_THUMB_MIN = 36
    SCROLL_TRACK_RADIUS = 4
    SCROLLBAR_STYLE = (
        "QScrollBar:vertical {"
        f"  width: {SCROLL_TRACK_WIDTH}px;"
        f"  background: {SCROLL_TRACK_BG};"
        f"  border-radius: {SCROLL_TRACK_RADIUS}px;"
        "  margin: 0;"
        "}"
        "QScrollBar::handle:vertical {"
        f"  background: {SCROLL_THUMB_COLOR};"
        f"  min-height: {SCROLL_THUMB_MIN}px;"
        f"  border-radius: {SCROLL_TRACK_RADIUS}px;"
        "}"
        "QScrollBar::handle:vertical:hover {"
        f"  background: {SCROLL_THUMB_HOVER};"
        "}"
        "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {"
        "  height: 0;"
        "}"
        "QScrollBar:horizontal {"
        f"  height: {SCROLL_TRACK_WIDTH}px;"
        f"  background: {SCROLL_TRACK_BG};"
        f"  border-radius: {SCROLL_TRACK_RADIUS}px;"
        "  margin: 0;"
        "}"
        "QScrollBar::handle:horizontal {"
        f"  background: {SCROLL_THUMB_COLOR};"
        f"  min-width: {SCROLL_THUMB_MIN}px;"
        f"  border-radius: {SCROLL_TRACK_RADIUS}px;"
        "}"
        "QScrollBar::handle:horizontal:hover {"
        f"  background: {SCROLL_THUMB_HOVER};"
        "}"
        "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {"
        "  width: 0;"
        "}"
    )

    @classmethod
    def apply_dark_theme(cls, app: QApplication) -> None:
        try:
            app.setStyle(QStyleFactory.create("Fusion"))
            palette = QPalette()
            c = cls.DARK_THEME
            palette.setColor(QPalette.ColorRole.Window, QColor(c["background"]))
            palette.setColor(QPalette.ColorRole.WindowText, QColor(c["text"]))
            palette.setColor(QPalette.ColorRole.Base, QColor(c["secondary_bg"]))
            palette.setColor(QPalette.ColorRole.AlternateBase, QColor(c["tertiary_bg"]))
            palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(c["background"]))
            palette.setColor(QPalette.ColorRole.ToolTipText, QColor(c["accent"]))
            palette.setColor(QPalette.ColorRole.Text, QColor(c["text"]))
            palette.setColor(QPalette.ColorRole.Button, QColor(c["secondary_bg"]))
            palette.setColor(QPalette.ColorRole.ButtonText, QColor(c["text"]))
            palette.setColor(QPalette.ColorRole.BrightText, QColor(c["accent"]))
            palette.setColor(QPalette.ColorRole.Link, QColor(c["accent"]))
            palette.setColor(QPalette.ColorRole.Highlight, QColor(c["accent"]))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor(c["background"]))
            palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["text_secondary"]))
            for role in (
                QPalette.ColorRole.WindowText,
                QPalette.ColorRole.Text,
                QPalette.ColorRole.ButtonText,
            ):
                palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(c["disabled"]))
            app.setPalette(palette)
            app.setStyleSheet(
                "QToolTip {"
                f" background-color: {c['background']}; color: {c['accent']};"
                f" border: 1px solid {c['border']}; padding: 5px; border-radius: 4px;"
                " font-size: 11px; }"
            )
        except Exception:
            pass
