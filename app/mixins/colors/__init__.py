"""Colors / livery / logo page — composed from focused mixins.


Each app lists its own Colors mixins (page layout, cards, dialogs and the small hooks
the shared code calls) in app/mixins/colors/app_hooks.py as APP_COLORS_MIXINS.
"""
from app.mixins.colors.app_hooks import APP_COLORS_MIXINS
from app.mixins.colors.build import ColorsBuildMixin
from app.mixins.colors.thumbs import ColorsThumbsMixin
from app.mixins.colors.logos import ColorsLogosMixin
from app.mixins.colors.sso import ColorsSsoMixin
from app.mixins.colors.paint import ColorsPaintMixin


class ColorsMixin(
    *APP_COLORS_MIXINS,
    ColorsBuildMixin,
    ColorsThumbsMixin,
    ColorsLogosMixin,
    ColorsSsoMixin,
    ColorsPaintMixin,
):
    """Everything on the Colors page; the app's own mixins come first in the MRO."""
