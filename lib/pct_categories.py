"""Classify .pct.resource paths into Images-tab sidebar categories.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_PCT_SURFACE_PREFIXES = (
    "metal_", "concrete_", "asphalt_", "rock_", "bricks_", "wood_", "sand_",
    "grass_", "tree_", "desert_", "snow_", "mud_", "gravel_", "dirt_", "stone_",
    "clay_", "ice_", "rubber_", "plastic_", "fabric_", "leather_", "glass_",
    "water_", "lava_", "ground_", "terrain_", "forest_", "field_", "crop_",
)

_PCT_PROP_NATURE = frozenset({
    "bush", "conifer", "pine", "birch", "aspen", "heracleum", "tree", "stump",
    "grass", "plant", "fern", "reed", "moss", "flower", "crop", "corn", "wheat",
    "oak", "spruce", "cedar", "maple", "shrub", "weed", "leaf", "branch", "root",
    "log", "wood", "forest", "farplane", "rowan", "scorch", "mos",
})

_PCT_PROP_TERRAIN = frozenset({
    "cliff", "terr", "terrain", "ground", "hill", "rock", "sand", "snow", "mud",
    "swamp", "marsh", "beach", "coast", "river", "lake", "water",
})

_PCT_PROP_DECALS = frozenset({
    "decal", "decals", "nameplate", "sign", "banner", "flag", "sticker", "label",
})

_PCT_PROP_PARTS = frozenset({
    "part", "parts", "addon", "attachment", "module", "component",
})

_PCT_PROP_STRUCTURES = frozenset({
    "wall", "roof", "fence", "gate", "door", "window", "building", "house",
    "lattice", "pillar", "beam", "frame", "platform", "bridge", "tower", "pipe",
    "cable", "wire", "lamp",
})

# Truck / equipment brands that get their own sidebar group (15+ textures in game data).
_PCT_PROP_MAJOR_BRANDS = frozenset({
    "zikz", "vostok", "voron", "tayga", "aramatsu", "scout", "epec", "greenway",
    "mtk", "wayfarer", "tuz", "heavy", "car", "derry", "rb", "hollander",
    "light", "wheeled", "ge",
})

_PCT_PROP_VEHICLE_EXTRA = frozenset({
    "alces", "armiger", "arling", "azov", "baikal", "don", "dragline", "ds",
    "invictus", "khan", "kronenwerk", "minuteman", "mule", "nota", "n", "paver",
    "shp", "step", "warden", "cargo", "wheeled",
})


@lru_cache(maxsize=1)
def _vehicle_brand_tokens() -> frozenset[str]:
    brands: set[str] = set(_PCT_PROP_MAJOR_BRANDS) | set(_PCT_PROP_VEHICLE_EXTRA)
    import app._paths as _paths

    trucks_path = getattr(_paths, "TRUCKS_JSON", None)  # optional (Paint Editor has none)
    if trucks_path is None:
        return frozenset(brands)
    try:
        with trucks_path.open(encoding="utf-8") as fh:
            data = json.load(fh)
        for game_id in data.get("game_ids", {}):
            match = re.match(r"(?:base_)?([a-z]+)_", game_id)
            if match:
                brands.add(match.group(1))
    except (OSError, json.JSONDecodeError):
        pass
    return frozenset(brands)


def _pct_is_vehicle_texture(name: str) -> bool:
    low = name.lower()
    return (
        low.startswith("ai_")
        or low.startswith("auto_")
        or "_truck_" in low
        or "_trailer_" in low
        or "_vehicle_" in low
    )


def _pct_props_subcategory(vfs: str) -> str:
    name = vfs.split("/")[-1].replace(".pct.resource", "").lower()
    token = name.split("_")[0]

    if token in _PCT_PROP_NATURE:
        return "pct_prop_nature"
    if token in _PCT_PROP_TERRAIN:
        return "pct_prop_terrain"
    if token in _PCT_PROP_PARTS:
        return "pct_prop_parts"
    if token in _PCT_PROP_DECALS:
        return "pct_prop_decals"
    if token == "road" or name.startswith("road_"):
        return "pct_prop_roads"
    if token == "cargo":
        return "pct_prop_cargo"

    brands = _vehicle_brand_tokens()
    if token in brands:
        if token in _PCT_PROP_MAJOR_BRANDS:
            return f"pct_prop_{token}"
        return "pct_prop_trucks_other"

    if token in _PCT_PROP_STRUCTURES:
        return "pct_prop_structures"

    return "pct_prop_misc"


def pct_image_category(vfs: str) -> str:
    """Classify a .pct.resource VFS path into a browsable sidebar category."""
    low = vfs.lower()
    name = vfs.split("/")[-1]

    if "_livery_0" in low:
        return "pct_livery"
    if "ui_logos" in low:
        return "pct_logos"

    if low.startswith("textures/ui/") or "/textures/ui/" in low:
        return "pct_ui"
    if low.startswith("models/") or "/models/" in low:
        return "pct_models"
    if low.startswith("scenes/") or "/scenes/" in low:
        return "pct_scenes"

    if name.startswith("__"):
        return "pct_engine"
    if name.endswith("_nm.pct.resource"):
        return "pct_normals"
    if name.endswith("_spec.pct.resource"):
        return "pct_specular"
    if name.endswith("_em.pct.resource"):
        return "pct_emissive"
    if name.endswith("_hdetm.pct.resource"):
        return "pct_height"
    if name.endswith("_cc.pct.resource"):
        return "pct_color_cc"
    if _pct_is_vehicle_texture(name):
        return "pct_vehicles"
    if any(name.startswith(prefix) for prefix in _PCT_SURFACE_PREFIXES):
        return "pct_surfaces"
    if name.startswith("ui_"):
        return "pct_ui"

    return _pct_props_subcategory(vfs)
