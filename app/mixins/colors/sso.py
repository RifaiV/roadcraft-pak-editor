"""Parse and patch auto_materials_library.sso (paint, logo tint and livery colours).


Pure text handling: no widgets, no file access.
"""
from __future__ import annotations

import re


class ColorsSsoMixin:
            @staticmethod
            def _parse_layer_rgb(body: str, layer: str) -> tuple[int, int, int]:
                """Read tint RGB for one layer (layer0 / layer1 / layer2)."""
                m = re.search(
                    rf"{layer}\s*=\s*\{{(.+?)\}}\s*\n\s*(?:layer\d|__type)",
                    body,
                    re.DOTALL,
                )
                if not m:
                    return (128, 128, 128)
                chunk = m.group(1)
                r_m = re.search(r"\br\s*=\s*(\d+)", chunk)
                g_m = re.search(r"\bg\s*=\s*(\d+)", chunk)
                b_m = re.search(r"\bb\s*=\s*(\d+)", chunk)
                return (
                    int(r_m.group(1)) if r_m else 128,
                    int(g_m.group(1)) if g_m else 128,
                    int(b_m.group(1)) if b_m else 128,
                )

            def _parse_colors_sso(self, raw: str) -> dict:
                entries = {}
                block_pat = re.compile(
                    r"^   (\w+)\s*=\s*\{(.+?)__type\s*=\s*.MaterialDesc.",
                    re.MULTILINE | re.DOTALL,
                )
                for bm in block_pat.finditer(raw):
                    key = bm.group(1)
                    body = bm.group(2)
                    mat_m = re.search(r'materialName\s*=\s*"([^"]+)"', body)
                    icon_m = re.search(r'uiLiveryIconKey\s*=\s*"([^"]+)"', body)
                    layers = [
                        self._parse_layer_rgb(body, "layer0"),
                        self._parse_layer_rgb(body, "layer1"),
                        self._parse_layer_rgb(body, "layer2"),
                    ]
                    r, g, b = layers[0]
                    entries[key] = {
                        "material": mat_m.group(1) if mat_m else "default_cc",
                        "icon": icon_m.group(1) if icon_m else "",
                        "r": r,
                        "g": g,
                        "b": b,
                        "layers": layers,
                        "is_livery": bool(re.search(r"isLivery\s*=\s*True", body, re.I)),
                        "is_logo": bool(re.search(r"isLogo\s*=\s*True", body, re.I))
                        or "_logo_" in key.lower(),
                    }
                return entries

            def _apply_pending_color_changes(self) -> None:
                """Keep unsaved new/edited colors in _colors_entries after pak reload."""
                pending = getattr(self, "_colors_modified", None) or {}
                for key, change in pending.items():
                    if not isinstance(change, tuple) or not change:
                        continue
                    if change[0] == "new":
                        _, r, g, b, mat_n, is_logo = change[:6]
                        tint = (r, g, b)
                        self._colors_entries[key] = {
                            "r": r,
                            "g": g,
                            "b": b,
                            "material": mat_n,
                            "icon": "",
                            "is_livery": False,
                            "is_logo": is_logo,
                            "layers": [tint, tint, tint],
                        }
                    elif change[0] == "layers":
                        layers = list(change[1])
                        if key not in self._colors_entries:
                            continue
                        entry = self._colors_entries[key]
                        entry["layers"] = layers
                        if layers:
                            entry["r"], entry["g"], entry["b"] = layers[0]
                    elif change[0] == "layers_mat":
                        layers = list(change[1])
                        mat_n = change[2]
                        if key not in self._colors_entries:
                            continue
                        entry = self._colors_entries[key]
                        entry["layers"] = layers
                        entry["material"] = mat_n
                        if layers:
                            entry["r"], entry["g"], entry["b"] = layers[0]
                    elif change[0] == "material":
                        mat_n = change[1]
                        if key not in self._colors_entries:
                            continue
                        self._colors_entries[key]["material"] = mat_n
                    elif len(change) == 4:
                        r, g, b, mat_n = change
                        if key not in self._colors_entries:
                            continue
                        entry = self._colors_entries[key]
                        entry["r"], entry["g"], entry["b"] = r, g, b
                        entry["material"] = mat_n
                        if not entry.get("is_livery"):
                            entry["layers"] = [(r, g, b)] * 3
                    elif len(change) >= 3:
                        r, g, b = change[0], change[1], change[2]
                        if key not in self._colors_entries:
                            continue
                        entry = self._colors_entries[key]
                        entry["r"], entry["g"], entry["b"] = r, g, b
                        if not entry.get("is_livery"):
                            entry["layers"] = [(r, g, b)] * 3

            def _next_customization_key(self, is_logo: bool) -> str:
                """Suggest next free customization_material_XX or customization_material_logo_XX key."""
                if is_logo:
                    prefix = "customization_material_logo_"
                    nums = [
                        int(k[len(prefix):])
                        for k in self._colors_entries
                        if k.startswith(prefix) and k[len(prefix):].isdigit()
                    ]
                else:
                    prefix = "customization_material_"
                    nums = [
                        int(k[len(prefix):])
                        for k in self._colors_entries
                        if k.startswith(prefix)
                        and not k.startswith("customization_material_logo_")
                        and k[len(prefix):].isdigit()
                    ]
                n = (max(nums) + 1) if nums else 0
                return f"{prefix}{n:02d}"

            @staticmethod
            def _patch_sso_entry_layers(block: str, layers: list[tuple[int, int, int]]) -> str:
                """Update layer0/1/2 tint RGB inside one material block without merging colors."""
                out = block
                for i, (r, g, b) in enumerate(layers):
                    layer = f"layer{i}"
                    m = re.search(
                        rf"({layer}\s*=\s*\{{)(.+?)(\n\s*(?:layer\d|__type))",
                        out,
                        re.DOTALL,
                    )
                    if not m:
                        continue
                    chunk = m.group(2)
                    chunk = re.sub(r"(\br\s*=\s*)\d+", rf"\g<1>{r}", chunk, count=1)
                    chunk = re.sub(r"(\bg\s*=\s*)\d+", rf"\g<1>{g}", chunk, count=1)
                    chunk = re.sub(r"(\bb\s*=\s*)\d+", rf"\g<1>{b}", chunk, count=1)
                    out = out[: m.start(2)] + chunk + out[m.end(2) :]
                return out

            @staticmethod
            def _patch_sso_material_name(block: str, material: str) -> str:
                if re.search(r'materialName\s*=\s*"[^"]+"', block):
                    return re.sub(
                        r'(materialName\s*=\s*")[^"]+(")',
                        rf"\g<1>{material}\2",
                        block,
                        count=1,
                    )
                return block

            def _colors_apply_sso_changes(self, raw: str, changes: dict) -> tuple[str, list[tuple[str, str]]]:
                """Apply pending changes to SSO text; return (new_raw, [(key, reason), ...]).

                Raises ValueError when a new block cannot be inserted (file structure not recognised).
                """
                nl = self._sso_newline(raw)
                failed: list[tuple[str, str]] = []
                for key, change in changes.items():
                    if not isinstance(change, tuple) or not change:
                        failed.append((key, "unrecognised pending change"))
                        continue
                    if change[0] == "new":
                        _, r, g, b, mat_n, is_logo = change[:6]
                        if re.search(rf"^\s*{re.escape(key)}\s*=", raw, re.M):
                            failed.append((key, "key already exists in the .sso"))
                            continue
                        block = self._build_sso_color_block(
                            key, r, g, b, mat_n, is_logo=is_logo, nl=nl,
                        )
                        new_raw = self._insert_sso_block(raw, block)
                        if new_raw is None:
                            raise ValueError(
                                "Could not find the closing brace of auto_materials_library.sso "
                                "(unexpected file structure), so new colors cannot be added."
                            )
                        raw = new_raw
                        continue
                    pat = re.compile(
                        r"^   " + re.escape(key) + r"\s*=\s*\{(.+?)__type\s*=\s*.MaterialDesc.",
                        re.MULTILINE | re.DOTALL,
                    )
                    m = pat.search(raw)
                    if not m:
                        failed.append((key, "entry not found in the .sso"))
                        continue
                    old = m.group(0)
                    if len(change) == 2 and change[0] == "layers":
                        new = self._patch_sso_entry_layers(old, list(change[1]))
                    elif len(change) == 3 and change[0] == "layers_mat":
                        new = self._patch_sso_entry_layers(old, list(change[1]))
                        new = self._patch_sso_material_name(new, change[2])
                    elif len(change) == 2 and change[0] == "material":
                        new = self._patch_sso_material_name(old, change[1])
                    elif len(change) == 4:
                        r, g, b, mat_n = change
                        new = self._patch_sso_entry_layers(old, [(r, g, b)] * 3)
                        new = self._patch_sso_material_name(new, mat_n)
                    elif len(change) == 3:
                        r, g, b = change
                        new = self._patch_sso_entry_layers(old, [(r, g, b)] * 3)
                    else:
                        failed.append((key, "unrecognised pending change"))
                        continue
                    raw = raw[: m.start()] + new + raw[m.end():]

                failed_keys = {k for k, _ in failed}
                check = self._parse_colors_sso(raw)
                for key, change in changes.items():
                    if key in failed_keys:
                        continue
                    if not self._colors_change_applied(check.get(key), change):
                        failed.append((key, "values could not be patched (unexpected block layout)"))
                return raw, failed

            @staticmethod
            def _colors_change_applied(entry: dict | None, change) -> bool:
                """True when the re-parsed entry shows the pending change (all layer RGBs + finish)."""
                if not entry:
                    return False
                rgb = (entry["r"], entry["g"], entry["b"])
                kind = change[0]
                if kind == "new":
                    return rgb == tuple(change[1:4]) and entry["material"] == change[4]
                if kind in ("layers", "layers_mat"):
                    expected = [tuple(c) for c in change[1]]
                    actual = [tuple(c) for c in entry.get("layers", [rgb])]
                    for idx, exp_rgb in enumerate(expected):
                        if idx >= len(actual) or actual[idx] != exp_rgb:
                            return False
                    return kind == "layers" or entry["material"] == change[2]
                if kind == "material":
                    return entry["material"] == change[1]
                if len(change) == 4:
                    return rgb == tuple(change[:3]) and entry["material"] == change[3]
                return rgb == tuple(change[:3])

            @staticmethod
            def _sso_tint_layer(r: int, g: int, b: int) -> str:
                return (
                    "               tint   =   {\r\n"
                    "                  value   =   {\r\n"
                    f"                     a   =   255\r\n"
                    f"                     r   =   {r}\r\n"
                    f"                     g   =   {g}\r\n"
                    f"                     b   =   {b}\r\n"
                    '                     __type   =   "Color"\r\n'
                    "                  }\r\n"
                    '                  __type   =   "CustomizationParamWrapperColor"\r\n'
                    "               }\r\n"
                    '               __type   =   "MaterialsCustomizationLayerParamsWrapper"\r\n'
                )

            @staticmethod
            def _sso_newline(raw: str) -> str:
                return "\r\n" if "\r\n" in raw else "\n"

            @staticmethod
            def _insert_sso_block(raw: str, block: str) -> str | None:
                """Insert a block (ending in a newline) before the root MaterialsLibrary closing '}'.

                Handles both the standard tail (`}\\r\\n__type   =   "MaterialsLibrary"\\r\\n`)
                and a bare trailing `}`.
                """
                m = re.search(
                    r'(?m)^\}\s*(?:\r?\n\s*__type\s*=\s*"MaterialsLibrary"\s*)?\Z',
                    raw,
                )
                if not m:
                    return None
                line_start = m.start()
                return raw[:line_start] + block + raw[line_start:]

            @classmethod
            def _build_sso_color_block(
                cls, key: str, r: int, g: int, b: int,
                mat: str = "default_cc", is_logo: bool = False, nl: str = "\r\n",
            ) -> str:
                layer = cls._sso_tint_layer(r, g, b)
                logo_line = "      isLogo   =   True\r\n" if is_logo else ""
                block = (
                    f"   {key}   =   {{\r\n"
                    f"{logo_line}"
                    f'      materialName   =   "{mat}"\r\n'
                    "      customizationParamsWrappers   =   {\r\n"
                    "         default   =   {\r\n"
                    "            layer0   =   {\r\n" + layer + "            }\r\n"
                    "            layer1   =   {\r\n" + layer + "            }\r\n"
                    "            layer2   =   {\r\n" + layer + "            }\r\n"
                    '            __type   =   "MaterialsCustomizationParamsWrapper"\r\n'
                    "         }\r\n"
                    "      }\r\n"
                    '      __type   =   "MaterialDesc"\r\n'
                    "   }\r\n"
                )
                # Match the file's newline style (the game ships CRLF; keep CRLF unless the file is LF).
                return block if nl == "\r\n" else block.replace("\r\n", nl)
