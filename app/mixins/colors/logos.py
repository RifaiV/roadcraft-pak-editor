"""Company logos on the Colors page: list them from the game files, replace one texture.


Hooks each app provides: _make_logo_card(item) (cards.py), _COLORS_LOGO_TINT_HINT
(app_hooks.py: where the user picks logo tints), _run_texture_replace(...), _get_game_root().
"""
from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtWidgets import QFileDialog, QMessageBox


class ColorsLogosMixin:
            def _company_logos_cache_token(self, game: Path) -> str:
                parts = [str(Path(game).resolve())]
                for rel in (
                    "paks/client/default/default_other.pak",
                    "paks/client/resources.pak",
                ):
                    p = game / rel
                    try:
                        parts.append(f"{rel}:{p.stat().st_mtime_ns}")
                    except OSError:
                        parts.append(f"{rel}:missing")
                return "|".join(parts)

            def _load_company_logos(self, game: Path) -> tuple[list[dict], list[dict]]:
                """Logo graffiti textures from live graffiti_material_library.sso + resources.pak."""
                import zipfile as _zf

                cache_key = self._company_logos_cache_token(game)
                if getattr(self, "_company_logos_cache_key", None) == cache_key:
                    return self._company_logos_cache

                icons: list[dict] = []
                bgs: list[dict] = []

                try:
                    from lib.logos import (
                        layers_to_logo_lists,
                        parse_graffiti_layers,
                        read_graffiti_sso,
                    )
                    raw = read_graffiti_sso(game)
                    icons, bgs = layers_to_logo_lists(parse_graffiti_layers(raw))
                except Exception as exc:
                    print(
                        f"Company logos: could not read graffiti_material_library.sso: {exc!r}",
                        file=sys.stderr,
                    )
                    icons, bgs = [], []

                res_pak = game / "paks/client/resources.pak"
                if not icons and not bgs and res_pak.is_file():
                    try:
                        with _zf.ZipFile(res_pak) as z:
                            names = {
                                n for n in z.namelist()
                                if n.startswith("pct/ui_logos_") and n.endswith(".pct.resource")
                            }
                        for vfs in sorted(names):
                            tn = vfs.split("ui_logos_")[-1].replace(".pct.resource", "")
                            if tn.startswith("bg_"):
                                bgs.append({
                                    "texture": tn,
                                    "save_key": tn,
                                    "label": tn.replace("_", " "),
                                    "kind": "bg",
                                    "pct_vfs": vfs,
                                })
                            else:
                                icons.append({
                                    "texture": tn,
                                    "save_key": tn,
                                    "label": tn.replace("_", " "),
                                    "kind": "icon",
                                    "pct_vfs": vfs,
                                })
                    except OSError:
                        pass

                self._company_logos_cache_key = cache_key
                self._company_logos_cache = (icons, bgs)
                return icons, bgs

            def _change_company_logo(self, item: dict) -> None:
                """Replace one company logo/background texture (single pct file — seconds, not minutes)."""
                game = self._get_game_root()
                if not game:
                    QMessageBox.warning(self, "Company Logo", "Set the game folder first.")
                    return

                pct_vfs = item.get("pct_vfs", "")
                label = item.get("label", item.get("texture", "logo"))
                save_key = item.get("save_key", "")
                kind = item.get("kind", "icon")

                import zipfile as _zf
                res_pak = game / "paks/client/resources.pak"
                try:
                    with _zf.ZipFile(res_pak) as z:
                        if pct_vfs not in z.namelist():
                            QMessageBox.warning(
                                self, "Company Logo",
                                f"Texture not found in resources.pak:\n{pct_vfs}",
                            )
                            return
                except OSError as exc:
                    QMessageBox.critical(self, "Company Logo", str(exc))
                    return

                kind_label = "logo background" if kind == "bg" else "logo icon"
                pick_hint = (
                    f"In your save / company profile, set the logo id to "
                    f"<code>{save_key}</code>."
                    if save_key and kind == "icon"
                    else "Pick this background style in your company profile."
                    if kind == "bg"
                    else "Select this logo in your company profile in-game."
                )

                if QMessageBox.question(
                    self, "Replace Company Logo",
                    f"<b>{label}</b>  ({kind_label})\n\n"
                    f"Replaces <b>one</b> texture:\n<code>{pct_vfs}</code>\n\n"
                    "• Close <b>RoadCraft</b> first\n"
                    "• PNG with transparent background works best for icons\n"
                    "• Image is auto-resized to the game's logo size\n"
                    f"• {pick_hint}\n"
                    f"• Tint color = {self._COLORS_LOGO_TINT_HINT}\n\n"
                    "Continue?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return

                image_path, _ = QFileDialog.getOpenFileName(
                    self, f"Logo image — {label}",
                    "", "Images (*.png *.jpg *.jpeg *.tga *.bmp *.webp);;All files (*)",
                )
                if not image_path:
                    return

                self._colors_quiesce_pak_readers()
                ok = self._run_texture_replace(
                    linkpct_vfs=pct_vfs,
                    image_path=image_path,
                    title=f"Replace logo — {label}",
                )
                if ok:
                    self._invalidate_company_logos_cache()
                    self._reload_colors_page(force=True)

            def _invalidate_company_logos_cache(self) -> None:
                self._company_logos_cache_key = None
                self._company_logos_cache = ([], [])
