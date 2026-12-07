"""Turn names that come from PAK archives into safe local file paths.

Entry names inside game or modded PAKs are untrusted: on Windows a name such as
``..\\..\\x.dll`` or ``C:\\x`` would escape the folder the user picked.
"""
from __future__ import annotations

import atexit
import re
import shutil
import tempfile
from pathlib import Path

_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
_BAD_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_TEMP_DIRS: list[str] = []


def safe_file_name(name: str, fallback: str = "file") -> str:
    """Last path component of ``name`` with characters Windows can't store replaced."""
    base = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    base = _BAD_CHARS.sub("_", base).strip().rstrip(". ")
    if not base or base in (".", ".."):
        base = fallback
    if base.split(".", 1)[0].upper() in _RESERVED:
        base = "_" + base
    return base


def safe_join(folder: str | Path, name: str) -> Path:
    """Path for ``name`` directly inside ``folder``. Raises ValueError if it would land elsewhere."""
    root = Path(folder).resolve()
    target = (root / safe_file_name(name)).resolve()
    if target.parent != root:
        raise ValueError(f"Refusing to write outside {root}: {name!r}")
    return target


def private_temp_path(name: str) -> Path:
    """Path inside a new private temp folder (unique per call, removed when the app exits)."""
    folder = tempfile.mkdtemp(prefix="rcpak_")
    _TEMP_DIRS.append(folder)
    return Path(folder) / safe_file_name(name)


@atexit.register
def _remove_private_temp_dirs() -> None:
    for folder in _TEMP_DIRS:
        shutil.rmtree(folder, ignore_errors=True)
    _TEMP_DIRS.clear()
