"""Pak Editor side of the shared Colors code. App-specific (not shared).

Lists the app's own Colors mixins and implements the small hooks the shared modules call.
_colors_set_load_progress / _colors_hide_load_progress live in page.py (header progress bar).
"""
from app.mixins.colors.page import ColorsPageMixin
from app.mixins.colors.cards import ColorsCardsMixin
from app.mixins.colors.color_dialog import ColorsColorDialogMixin
from app.mixins.colors.livery_kit import ColorsLiveryKitMixin
from app.mixins.colors.livery_editor import ColorsLiveryEditorMixin


class ColorsAppHooksMixin:
    # Label of the save button, used in "<n> unsaved change(s) — click Save Changes".
    _COLORS_SAVE_BUTTON = "Save Changes"
    # Where logo tints are edited, shown in the Replace Company Logo prompt.
    _COLORS_LOGO_TINT_HINT = "Logo / Graffiti Colors swatches above"
    # Let the card layout finish painting before thumbnails start decoding.
    _COLORS_THUMB_START_DELAY_MS = 25

    def _colors_set_status(self, text: str) -> None:
        """Status text goes to the label in the Colors page header."""
        self._colors_status.setText(text)

    def _colors_show_summary(self, text: str = "") -> None:
        self._colors_status.setText(text)

    def _colors_backup_search_dirs(self) -> list:
        """PAK backup folder plus the legacy folders from before path unification."""
        from app._paths import pak_backup_dirs

        return pak_backup_dirs()


APP_COLORS_MIXINS = (
    ColorsAppHooksMixin,
    ColorsPageMixin,
    ColorsCardsMixin,
    ColorsColorDialogMixin,
    ColorsLiveryKitMixin,
    ColorsLiveryEditorMixin,
)
