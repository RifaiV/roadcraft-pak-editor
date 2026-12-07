"""Building blocks for both apps' colour dialogs: clickable swatch, picker handle, hex parsing.

"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QWidget

from app.theme import BORDER


class _ClickablePreview(QFrame):
    """Large swatch — click opens the color dialog."""

    def __init__(self, on_click: Callable[[], None], parent: QWidget | None = None):
        super().__init__(parent)
        self._on_click = on_click
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to open color picker")

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_click()
        super().mousePressEvent(event)


@dataclass
class RgbColorPicker:
    widget: QWidget
    preview: QFrame
    get_rgb: Callable[[], tuple[int, int, int]]
    set_rgb: Callable[[int, int, int], None]


def _preview_style(r: int, g: int, b: int, *, height: int) -> str:
    return (
        f"QFrame {{ background: rgb({r},{g},{b}); border-radius: 10px;"
        f" border: 2px solid {BORDER}; min-height: {height}px; max-height: {height}px; }}"
    )


def parse_hex_rgb(text: str) -> tuple[int, int, int] | None:
    """Parse "#rrggbb" or "rrggbb"; None unless it is exactly six hex digits."""
    raw = text.strip().lstrip("#")
    # Exactly six hex digits: int(x, 16) alone would accept signs like "-1".
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
        return None
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
