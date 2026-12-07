"""Read company logo entries from RoadCraft graffiti_material_library.sso.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

GRAFFITI_SSO_VFS = "ssl/game/graffiti_material_library.sso"


def read_graffiti_sso(game_root: Path) -> str:
    pak = game_root / "paks/client/default/default_other.pak"
    with zipfile.ZipFile(pak) as z:
        return z.read(GRAFFITI_SSO_VFS).decode("utf-8", "replace")


def parse_graffiti_layers(raw: str) -> dict[str, dict]:
    """Return {LAYER_0: {regionName, items: [{save_key, textureName, uiIcon, ...}]}, ...}."""
    lines = raw.split("\n")
    layers: dict[str, dict] = {}
    current_layer: str | None = None
    current_item: dict | None = None
    for line in lines:
        stripped = line.strip()
        layer_match = re.match(r"(LAYER_\d+)\s*=\s*\{", stripped)
        if layer_match:
            current_layer = layer_match.group(1)
            layers[current_layer] = {"regionName": "", "items": []}
            continue
        if not current_layer:
            continue
        region = re.match(r'regionName\s*=\s*"([^"]+)"', stripped)
        if region:
            layers[current_layer]["regionName"] = region.group(1)
            continue
        item_match = re.match(r"(\w+)\s*=\s*\{", stripped)
        if item_match and item_match.group(1) != "__type":
            current_item = {"save_key": item_match.group(1)}
            continue
        if not current_item:
            continue
        if stripped == "}":
            layers[current_layer]["items"].append(current_item)
            current_item = None
            continue
        field = re.match(r"(\w+)\s*=\s*\"([^\"]+)\"", stripped)
        if field:
            current_item[field.group(1)] = field.group(2)
    return layers


def layers_to_logo_lists(layers: dict) -> tuple[list[dict], list[dict]]:
    icons: list[dict] = []
    bgs: list[dict] = []
    for item in layers.get("LAYER_1", {}).get("items", []):
        sk = item.get("save_key", "")
        tn = item.get("textureName", "")
        if not sk or not tn or sk.lower() == "empty" or tn == "empty":
            continue
        icons.append(_logo_item_dict(sk, tn, item.get("uiIcon", ""), "icon"))
    for item in layers.get("LAYER_0", {}).get("items", []):
        sk = item.get("save_key", "")
        tn = item.get("textureName", "")
        if not sk or not tn or sk.lower() == "empty" or tn == "empty":
            continue
        bgs.append(_logo_item_dict(sk, tn, item.get("uiIcon", ""), "bg"))
    return icons, bgs


def _logo_item_dict(save_key: str, texture: str, ui_icon: str, kind: str) -> dict:
    custom = save_key.startswith("custom_") or texture.startswith("custom_")
    return {
        "texture": texture,
        "save_key": save_key,
        "label": save_key.replace("_", " "),
        "ui_icon": ui_icon,
        "kind": kind,
        "pct_vfs": f"pct/ui_logos_{texture}.pct.resource",
        "custom": custom,
    }
