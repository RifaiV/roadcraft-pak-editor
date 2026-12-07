"""Persist viewer settings (game path) between launches."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from app._paths import USER_DATA_ROOT

_SETTINGS_PATH = USER_DATA_ROOT / "viewer_settings.json"


def _read() -> dict:
    if not _SETTINGS_PATH.exists():
        return {}
    try:
        data = json.loads(_SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # ValueError covers JSONDecodeError and UnicodeDecodeError
        return {}
    return data if isinstance(data, dict) else {}


def _write(data: dict) -> bool:
    """Atomically replace the settings file; warn on stderr (never raise) if it cannot be written."""
    tmp_path = None
    try:
        _SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            prefix=f".{_SETTINGS_PATH.name}.", suffix=".tmp", dir=str(_SETTINGS_PATH.parent),
        )
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp_path, _SETTINGS_PATH)
        return True
    except OSError as exc:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        print(f"Warning: could not save settings to {_SETTINGS_PATH}: {exc}", file=sys.stderr)
        return False


def get_cached_game_path() -> Path | None:
    """Return saved game root if it still exists and looks valid."""
    raw = _read().get("game_root")
    if not raw or not isinstance(raw, str):
        return None
    path = Path(raw)
    if path.is_dir() and (path / "paks" / "client").exists():
        return path.resolve()
    return None


def set_cached_game_path(path: Path) -> None:
    """Save game root for next launch (creates viewer_settings.json on first call)."""
    data = _read()
    data["game_root"] = str(Path(path).resolve())
    _write(data)


def settings_file_path() -> Path:
    return _SETTINGS_PATH


def default_backup_dir() -> Path:
    from app._paths import PAK_BACKUPS_DIR
    return PAK_BACKUPS_DIR


def get_backup_dir() -> Path:
    """Return configured backup folder (falls back to default pak_backups/)."""
    raw = _read().get("backup_dir")
    if raw and isinstance(raw, str):
        path = Path(raw)
        if path.is_absolute():
            return path
    return default_backup_dir()


def set_backup_dir(path: Path) -> None:
    data = _read()
    data["backup_dir"] = str(Path(path).resolve())
    _write(data)


def reset_backup_dir() -> Path:
    data = _read()
    data.pop("backup_dir", None)
    _write(data)
    return default_backup_dir()


def ensure_backup_dir() -> Path:
    path = get_backup_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def open_folder(path: Path) -> None:
    import subprocess
    folder = Path(path)
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(folder)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", folder], check=False)
    else:
        subprocess.run(["xdg-open", folder], check=False)
