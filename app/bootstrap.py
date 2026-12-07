"""Locate the RoadCraft game folder (the folder that contains ``paks/client``).

Lookup order:
  1. The folder saved from the last run (if it still exists).
  2. The ``ROADCRAFT_ROOT`` environment variable.
  3. Steam: every library listed by the Steam client (registry + libraryfolders.vdf).
  4. Epic Games Launcher install manifests.
  5. Otherwise the user is asked to pick the folder.

No drive letters or folder names are guessed.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from PyQt6.QtWidgets import QFileDialog, QMessageBox, QWidget

from app.settings import get_cached_game_path, set_cached_game_path

GAME_ROOT_ENV = "ROADCRAFT_ROOT"
_DIALOG_TITLE = "RoadCraft game folder"


def normalize_game_root(path: str | Path) -> Path | None:
    """Return the game root for ``path``, or None if it is not a RoadCraft install.

    Accepts the ``root`` folder itself or the install folder above it
    (e.g. ``…/steamapps/common/RoadCraft``).
    """
    base = Path(path)
    for candidate in (base, base / "root"):
        try:
            if (candidate / "paks" / "client").is_dir():
                return candidate.resolve()
        except OSError:
            continue
    return None


def _steam_dirs() -> list[Path]:
    dirs: list[Path] = []
    if sys.platform == "win32":
        try:
            import winreg
        except ImportError:
            winreg = None
        if winreg is not None:
            for hive, key, value in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ):
                try:
                    with winreg.OpenKey(hive, key) as handle:
                        dirs.append(Path(winreg.QueryValueEx(handle, value)[0]))
                except OSError:
                    pass
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env)
        if base:
            dirs.append(Path(base) / "Steam")
    return dirs


def _steam_candidates() -> list[Path]:
    out: list[Path] = []
    for steam in _steam_dirs():
        out.append(steam / "steamapps" / "common" / "RoadCraft")
        try:
            text = (steam / "steamapps" / "libraryfolders.vdf").read_text("utf-8", errors="replace")
        except OSError:
            continue
        for match in re.finditer(r'"path"\s*"([^"]+)"', text):
            library = Path(match.group(1).replace("\\\\", "\\"))
            out.append(library / "steamapps" / "common" / "RoadCraft")
    return out


def _epic_candidates() -> list[Path]:
    program_data = Path(os.environ.get("ProgramData", r"C:\ProgramData"))
    manifests = program_data / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    out: list[Path] = []
    if not manifests.is_dir():
        return out
    for item in sorted(manifests.glob("*.item")):
        try:
            info = json.loads(item.read_text("utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        if not isinstance(info, dict):
            continue
        name = f"{info.get('DisplayName', '')} {info.get('AppName', '')}".lower()
        location = info.get("InstallLocation")
        if "roadcraft" in name and isinstance(location, str) and location:
            out.append(Path(location))
    return out


def find_game_dir() -> Path | None:
    """Auto-detect the game root. Returns None when nothing is found."""
    candidates: list[Path] = []
    env_root = os.environ.get(GAME_ROOT_ENV, "").strip()
    if env_root:
        candidates.append(Path(env_root))
    candidates.extend(_steam_candidates())
    candidates.extend(_epic_candidates())
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        root = normalize_game_root(candidate)
        if root:
            return root
    return None


def pick_game_dir(parent: QWidget | None = None, start: str | Path = "") -> Path | None:
    """Ask the user for the game folder until a valid one is chosen. None if cancelled."""
    start_dir = str(start or "")
    while True:
        raw = QFileDialog.getExistingDirectory(
            parent, "Select the folder where RoadCraft is installed", start_dir,
        )
        if not raw:
            return None
        root = normalize_game_root(raw)
        if root:
            return root
        start_dir = raw
        QMessageBox.warning(
            parent, "Wrong Folder",
            "This folder is not a RoadCraft installation.\n\n"
            "Select the RoadCraft folder (or its 'root' subfolder).\n"
            "It must contain paks\\client.\n\n"
            "Steam example:  …\\steamapps\\common\\RoadCraft",
        )


def resolve_game_dir() -> Path:
    """Game root for startup: saved folder, then auto-detect, then ask the user."""
    cached = get_cached_game_path()
    if cached:
        return cached
    auto = find_game_dir()
    if auto:
        set_cached_game_path(auto)
        return auto
    QMessageBox.information(
        None, _DIALOG_TITLE,
        "RoadCraft was not found automatically.\n\n"
        "Select the folder where RoadCraft is installed in the next window.\n"
        "In Steam: right-click RoadCraft > Manage > Browse local files.",
    )
    picked = pick_game_dir()
    if not picked:
        QMessageBox.information(
            None, _DIALOG_TITLE,
            "No RoadCraft folder was selected. The editor will now close.",
        )
        sys.exit(0)
    set_cached_game_path(picked)
    return picked
