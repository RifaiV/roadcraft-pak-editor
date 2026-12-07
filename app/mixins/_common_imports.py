"""Shared imports for Browser, PakEdit, Sound, and Colors mixins."""
from __future__ import annotations

import app._paths  # noqa: F401

import datetime
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QSplitter, QListWidget, QListWidgetItem, QScrollArea,
    QLabel, QPushButton, QLineEdit, QFileDialog, QMessageBox, QProgressDialog,
    QFrame, QStatusBar, QProgressBar, QTreeWidget, QTreeWidgetItem,
    QStackedWidget, QPlainTextEdit, QTabWidget, QComboBox, QToolButton,
    QMenu, QCheckBox, QTextEdit, QSlider, QSizePolicy, QButtonGroup, QColorDialog,
    QDialog, QDialogButtonBox, QFormLayout, QSpinBox, QDoubleSpinBox,
)
from PyQt6.QtCore import (
    Qt, QTimer, QSize, QRectF, QPropertyAnimation, QEasingCurve,
    QThread, pyqtSignal, QEvent, QObject,
)
from PyQt6.QtGui import (
    QIcon, QPixmap, QFont, QAction, QKeySequence, QImage, QPainter, QColor,
    QPen, QLinearGradient, QPainterPath,
)
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtSvg import QSvgRenderer

from lib.texture_loader import (
    set_game_dir, get_game_root, build_index, get_texture_pixmap, get_texture_svg,
    get_font_bytes, scan_all_files, list_pak_files, read_file, read_text_file,
    is_text_file, file_exists, detect_file_type, is_binary_data, pil_to_pixmap,
    bsvg_to_qimage, pak_name_to_backup_tag, resolve_backup_file, resolve_pak_path,
    remove_pak_sidecar_cache, rebuild_pak, PakRebuildError, close_all_pak_handles,
    load_pct_vfs_pil, load_texture_pil,
)
from app.widgets import (
    ThumbGrid, PreviewWindow, ThumbLoader,
    icon_play, icon_pause, icon_stop, icon_volume, icon_export,
    ACCENT, _svg_icon, _STROKE,
)
from app.theme import *  # noqa: F403
from app.constants import *  # noqa: F403
from app.livery_utils import *  # noqa: F403
from app.pak_file_tree import PakFileTree
from app.style import StyleManager

__all__ = [n for n in globals() if not n.startswith("__")]
