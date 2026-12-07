"""Resolve bundled read-only resources and persistent user data paths."""
import os
import sys
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))
VIEWER_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))

if IS_FROZEN:
    _appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    USER_DATA_ROOT = Path(_appdata) / "RoadCraftPakEditor"
else:
    USER_DATA_ROOT = VIEWER_ROOT

DATA_DIR = VIEWER_ROOT / "data"
TRUCKS_JSON = DATA_DIR / "trucks.json"
ASSETS_DIR = VIEWER_ROOT / "assets"
APP_ICON_PATH = ASSETS_DIR / "app.ico"
APP_LOGO_PATH = ASSETS_DIR / "logo.png"
PAK_BACKUPS_DIR = USER_DATA_ROOT / "pak_backups"
TOOLS_DIR = USER_DATA_ROOT / "tools"


def pak_backup_dirs() -> list[Path]:
    """Configured backup folder plus canonical and legacy locations."""
    dirs: list[Path] = []
    try:
        from app.settings import get_backup_dir
        configured = get_backup_dir()
    except Exception:
        configured = PAK_BACKUPS_DIR
    for candidate in (
        configured,
        PAK_BACKUPS_DIR,
        VIEWER_ROOT / "app" / "mixins" / "pak_backups",
        VIEWER_ROOT / "app" / "mixins" / "colors" / "pak_backups",
    ):
        if candidate.is_dir() and candidate not in dirs:
            dirs.append(candidate)
    if configured not in dirs:
        dirs.insert(0, configured)
    return dirs

if str(VIEWER_ROOT) not in sys.path:
    sys.path.insert(0, str(VIEWER_ROOT))
