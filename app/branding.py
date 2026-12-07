"""User-facing app name and navigation labels."""

APP_TITLE = "RoadCraft Pak Editor"
APP_SHORT = "RC PAK"
APP_VERSION = "2.0.0"
APP_TAGLINE = "textures · audio · truck customization"

# (internal mode id, toolbar label)
NAV_ITEMS: tuple[tuple[str, str], ...] = (
    ("Textures", "Images"),
    ("Files", "PAK Files"),
    ("Sounds", "Audio"),
    ("Customize", "Paint Studio"),
)

DEFAULT_NAV = "Textures"
