"""Background thumbnail loader for Colors page.
app's ``app.constants.COLOR_THUMB_SIZES``.
"""
import app._paths  # noqa: F401

from PyQt6.QtCore import QThread, pyqtSignal

from lib.texture_loader import load_pct_vfs_pil, load_texture_pil
import app.constants as _constants
from app.constants import _THUMB_UI_BATCH

_THUMB_SIZES = getattr(_constants, "COLOR_THUMB_SIZES", {"logo": (88, 88), "livery": (88, 88)})


def _colors_thumb_cache_key(kind: str, payload) -> str:
    if kind == "logo":
        return f"logo:{payload['pct_vfs']}"
    return f"livery:{payload}"


def _decode_color_thumb_job(job, game, livery_thumb_path):
    """Decode + downscale one preview (runs off the UI thread; sequential only)."""
    kind, _lbl, payload, _cache_key = job
    try:
        from PIL import Image
        if kind == "logo":
            max_w, max_h = _THUMB_SIZES["logo"]
            pil = load_pct_vfs_pil(payload["pct_vfs"], game, max_dim=128)
        elif kind == "livery":
            max_w, max_h = _THUMB_SIZES["livery"]
            # A mip about twice the thumbnail size is enough; mip 0 can be 2048 px or more.
            pil = load_texture_pil(livery_thumb_path(payload), max_dim=2 * max(max_w, max_h))
        else:
            return None
        if not pil:
            return None
        pil = pil.convert("RGBA")
        pil.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        return (job, pil, max_w, max_h)
    except Exception:
        return None


class _ColorsThumbWorker(QThread):
    """Decode logo/livery previews off the UI thread (one at a time — PAK reads are not thread-safe)."""
    thumb_batch_ready = pyqtSignal(list)

    def __init__(self, jobs: list, game, livery_thumb_path, parent=None):
        super().__init__(parent)
        self._jobs = jobs
        self._game = game
        self._livery_thumb_path = livery_thumb_path

    def run(self):
        pending: list = []
        for job in self._jobs:
            if self.isInterruptionRequested():
                break
            row = _decode_color_thumb_job(job, self._game, self._livery_thumb_path)
            if row:
                pending.append(row)
                if len(pending) >= _THUMB_UI_BATCH:
                    self.thumb_batch_ready.emit(pending)
                    pending = []
        if pending and not self.isInterruptionRequested():
            self.thumb_batch_ready.emit(pending)
