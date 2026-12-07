"""Load branding images from assets/.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap

from app._paths import APP_ICON_PATH, APP_LOGO_PATH


def app_icon() -> QIcon:
    if APP_ICON_PATH.is_file():
        return QIcon(str(APP_ICON_PATH))
    return QIcon()


def logo_pixmap(height: int = 44) -> QPixmap | None:
    if not APP_LOGO_PATH.is_file():
        return None
    pm = QPixmap(str(APP_LOGO_PATH))
    if pm.isNull():
        return None
    return pm.scaledToHeight(height, Qt.TransformationMode.SmoothTransformation)
