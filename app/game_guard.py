"""Ask the user to close RoadCraft before a PAK is written or restored.

The game keeps its PAK files open, so a write fails (after a full backup, a rebuild
and several seconds of retries) or the game undoes it. Call
``confirm_game_closed(self)`` before starting any PAK write or restore.
"""
from __future__ import annotations

from PyQt6.QtWidgets import QMessageBox

from lib import game_process

GAME_RUNNING_MESSAGE = (
    "RoadCraft is running and keeps its PAK files open, so the write would fail "
    "or be undone. Close the game first. Continue anyway?"
)


def confirm_game_closed(parent) -> bool:
    """True if the game is not running, or the user chose to continue anyway (default No)."""
    if not game_process.is_game_running():
        return True
    return QMessageBox.question(
        parent, "RoadCraft is running", GAME_RUNNING_MESSAGE,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    ) == QMessageBox.StandardButton.Yes
