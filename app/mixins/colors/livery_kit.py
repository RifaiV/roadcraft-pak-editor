"""Livery UV kit export, truck catalog, and sound hints."""
from app.mixins.colors._imports import *  # noqa: F403


class ColorsLiveryKitMixin:
            def _livery_ui_thumb_vfs(self, icon: str) -> str:
                """Garage palette icon texture (40×40) — must match truck livery or picker looks unchanged."""
                return (
                    f"textures/ui/packages/package_ui_customization/"
                    f"{icon}.asset/{icon}.pct.resource"
                )

            def _collect_livery_replace_targets(self, icon: str, game) -> tuple[int, str, list[str], str]:
                """Return (design, suffix, vfs_paths, design_name) for a livery palette entry."""
                import re
                import zipfile as _zf

                num_m = re.search(r"_livery_(\d+)$", icon or "")
                if not num_m:
                    raise ValueError(f"Cannot detect livery design from icon: {icon or '(empty)'}")

                design = int(num_m.group(1))
                if design > 4:
                    # Game only ships truck artwork for designs 1–4 (_livery_01_cc … _livery_04_cc).
                    tex_num = 4
                    shared_note = (
                        f"\n\n<b>Note:</b> Livery #{design} has no separate truck files — "
                        f"it shares design #4 textures (<code>_livery_04_cc</code>)."
                    )
                else:
                    tex_num = design
                    shared_note = ""

                suffix = f"_livery_0{tex_num}_cc"
                design_name = icon.replace("ui_customization_", "").replace("_", " ") if icon else f"#{design}"

                res_pak = game / "paks/client/resources.pak"
                with _zf.ZipFile(res_pak) as z:
                    names = set(z.namelist())
                    truck_parts = sorted(
                        n for n in names
                        if n.startswith("pct/") and suffix in n and n.endswith(".pct.resource")
                    )
                    ui_thumb = self._livery_ui_thumb_vfs(icon)
                    targets = list(truck_parts)
                    if ui_thumb in names:
                        targets.append(ui_thumb)

                if not truck_parts:
                    raise ValueError(f"No truck textures found for {suffix}")

                return design, suffix, targets, design_name + shared_note

            @staticmethod
            def _livery_part_label(vfs: str) -> str:
                fn = vfs.split("/")[-1].replace(".pct.resource", "")
                return re.sub(r"_livery_0\d+_cc$", "", fn).replace("_", " ")

            @staticmethod
            def _livery_part_short_name(vfs: str, truck_key: str) -> str:
                fn = vfs.split("/")[-1].replace(".pct.resource", "")
                fn = re.sub(r"_livery_0\d+_cc$", "", fn)
                prefix = truck_key + "_"
                if fn.startswith(prefix):
                    return fn[len(prefix):].replace("_", " ")
                return fn.replace("_", " ")

            @staticmethod
            def _livery_group_by_truck(vfs_list: list[str]) -> dict[str, list[str]]:
                groups: dict[str, list[str]] = {}
                for vfs in vfs_list:
                    key = _livery_truck_key_from_vfs(vfs)
                    groups.setdefault(key, []).append(vfs)
                return dict(sorted(groups.items(), key=lambda kv: kv[0].replace("_", " ")))

            def _export_livery_part_png(self, vfs: str, dest: Path, game) -> bool:
                pil = load_pct_vfs_pil(vfs, game)
                if not pil:
                    return False
                dest.parent.mkdir(parents=True, exist_ok=True)
                pil.save(dest)
                return True

            def _export_livery_truck_uv_overview(
                self, vfs_list: list[str], truck_key: str, dest: Path, game,
            ) -> bool:
                """One reference image showing every UV sheet for the selected truck."""
                try:
                    from PIL import Image, ImageDraw, ImageFont
                except ImportError:
                    return False

                thumbs: list[tuple[str, object]] = []
                for vfs in vfs_list:
                    pil = load_pct_vfs_pil(vfs, game)
                    if pil:
                        label = self._livery_part_short_name(vfs, truck_key)
                        thumbs.append((label, pil.convert("RGBA")))

                if not thumbs:
                    return False

                cols = min(3, len(thumbs))
                rows = (len(thumbs) + cols - 1) // cols
                cell, pad, label_h = 420, 16, 36
                sheet = Image.new(
                    "RGBA",
                    (cols * cell + (cols + 1) * pad, rows * (cell + label_h) + (rows + 1) * pad),
                    (18, 18, 18, 255),
                )
                draw = ImageDraw.Draw(sheet)
                try:
                    font = ImageFont.truetype("segoeui.ttf", 15)
                except OSError:
                    font = ImageFont.load_default()

                for idx, (label, pil) in enumerate(thumbs):
                    c, r = idx % cols, idx // cols
                    x0 = pad + c * (cell + pad)
                    y0 = pad + r * (cell + label_h + pad)
                    preview = pil.copy()
                    preview.thumbnail((cell, cell), Image.Resampling.LANCZOS)
                    px = x0 + (cell - preview.width) // 2
                    py = y0 + (cell - preview.height) // 2
                    sheet.paste(preview, (px, py), preview)
                    draw.rectangle([x0, y0, x0 + cell, y0 + cell], outline=(60, 60, 60, 255), width=2)
                    draw.text((x0 + 6, y0 + cell + 6), label, fill=(220, 220, 220, 255), font=font)

                dest.parent.mkdir(parents=True, exist_ok=True)
                sheet.save(dest)
                return True

            def _export_livery_truck_kit(
                self, truck_key: str, vfs_list: list[str], out_dir: Path, design: int, game,
            ) -> tuple[int, int]:
                import json

                out_dir.mkdir(parents=True, exist_ok=True)
                catalog = self._load_truck_catalog()
                meta = self._resolve_livery_truck_meta(truck_key, catalog)
                manifest = {
                    "design": design,
                    "truck_key": truck_key,
                    "truck_id": meta.get("truck_id"),
                    "display_name": meta.get("display_name"),
                    "parts": [],
                }
                ok, fail = 0, 0
                for vfs in vfs_list:
                    png_name = vfs.split("/")[-1].replace(".pct.resource", ".png")
                    part = self._livery_part_short_name(vfs, truck_key)
                    if self._export_livery_part_png(vfs, out_dir / png_name, game):
                        ok += 1
                        manifest["parts"].append({
                            "file": png_name,
                            "part": part,
                            "vfs": vfs,
                        })
                    else:
                        fail += 1

                self._export_livery_truck_uv_overview(
                    vfs_list, truck_key, out_dir / "UV_OVERVIEW.png", game,
                )
                readme = self._draft_livery_kit_readme(truck_key, vfs_list, design, catalog)
                readme += (
                    "\n\nWorkflow:\n"
                    "  1. Edit the PNG files in this folder (or only the parts you need).\n"
                    "  2. In Pak Editor → Customize → UV Kit → Import truck kit.\n"
                    "  3. Pick this same folder. Close RoadCraft first.\n"
                )
                (out_dir / "README.txt").write_text(readme, encoding="utf-8")
                (out_dir / "manifest.json").write_text(
                    json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8",
                )
                return ok, fail

            def _truck_catalog_path(self) -> Path:
                from app._paths import TRUCKS_JSON
                return TRUCKS_JSON

            def _load_truck_catalog(self) -> dict:
                import json

                path = self._truck_catalog_path()
                if not path.is_file():
                    return {"display_names": {}, "game_ids": {}}
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    return {"display_names": {}, "game_ids": {}}

            @staticmethod
            def _livery_family_key(
                raw_key: str, vfs_list: list[str], catalog: dict,
            ) -> str:
                """Map a texture group to the real vehicle id stem (not a body-part suffix)."""
                names: dict = catalog.get("display_names", {})
                stems = sorted({
                    re.sub(r"_(new|res|old|ai)$", "", tid.lower())
                    for tid in names
                }, key=len, reverse=True)

                stem_votes: dict[str, int] = {}
                probes: list[str] = [raw_key.lower()]
                for vfs in vfs_list:
                    fn = vfs.split("/")[-1].replace(".pct.resource", "")
                    fn = re.sub(r"_livery_0\d+_cc$", "", fn)
                    probes.append(fn.lower())

                for probe in probes:
                    for stem in stems:
                        if probe == stem or probe.startswith(stem + "_"):
                            stem_votes[stem] = stem_votes.get(stem, 0) + 1
                if stem_votes:
                    return max(stem_votes, key=lambda s: (stem_votes[s], len(s)))

                best_stem = ""
                for probe in probes:
                    for stem in stems:
                        if stem.startswith(probe + "_") or probe.startswith(stem + "_"):
                            if len(stem) > len(best_stem):
                                best_stem = stem
                if best_stem:
                    return best_stem

                cleaned = raw_key.lower()
                for hint in sorted(_LIVERY_PART_SUFFIXES, key=len, reverse=True):
                    token = f"_{hint}"
                    if cleaned.endswith(token):
                        cleaned = cleaned[: -len(token)]
                        break
                return cleaned

            def _resolve_livery_truck_meta(self, truck_key: str, catalog: dict) -> dict:
                names: dict = catalog.get("display_names", {})
                gids: dict = catalog.get("game_ids", {})
                brand = truck_key.split("_")[0].lower()
                candidates = [
                    tid for tid in names
                    if tid == truck_key or tid.startswith(truck_key + "_")
                ]
                if not candidates:
                    candidates = [
                        tid for tid in names
                        if tid.startswith(brand + "_")
                        and (
                            truck_key.startswith(re.sub(r"_(new|res|old|ai)$", "", tid.lower()))
                            or re.sub(r"_(new|res|old|ai)$", "", tid.lower()).startswith(truck_key)
                        )
                    ]
                if not candidates:
                    scored = [
                        (_score_livery_key_to_truck_id(truck_key, tid), tid)
                        for tid in names
                        if tid.lower().startswith(brand + "_")
                    ]
                    scored = [(s, tid) for s, tid in scored if s >= 55]
                    scored.sort(key=lambda x: (-x[0], x[1]))
                    candidates = [tid for _, tid in scored[:5]]
                if not candidates:
                    return {
                        "display_name": truck_key.replace("_", " ").title(),
                        "truck_id": None,
                        "icon_key": None,
                        "variants": [],
                    }
                best = sorted(candidates, key=lambda t: (not t.endswith("_new"), -len(t)))[0]
                variants = sorted({names[c] for c in candidates})
                return {
                    "display_name": names[best],
                    "truck_id": best,
                    "icon_key": gids.get(best),
                    "variants": variants,
                }

            def _fuzzy_truck_icon_key(
                self, truck_id: str, gids: dict, names: dict | None = None,
            ) -> str | None:
                """Pick the best UI vehicle icon when trucks.json mapping fails to load."""
                if truck_id in gids and self._truck_icon_pixmap(gids[truck_id]):
                    return gids[truck_id]
                scored: list[tuple[int, str]] = []
                for tid, icon in gids.items():
                    score = _score_livery_key_to_truck_id(truck_id, tid)
                    if score >= 35:
                        scored.append((score, icon))
                scored.sort(key=lambda x: (-x[0], x[1]))
                for _, icon in scored[:6]:
                    if self._truck_icon_pixmap(icon):
                        return icon
                return None

            def _truck_icon_pixmap(self, icon_key: str | None) -> QPixmap | None:
                if not icon_key:
                    return None
                variants = [icon_key]
                low = icon_key.lower()
                if low.startswith("ui_veh_") and not low.startswith("ui_veh_icon_"):
                    variants.append("ui_veh_icon_" + low[7:])
                elif low.startswith("ui_veh_icon_"):
                    variants.append("ui_veh_" + low[12:])
                for key in variants:
                    path = f"textures/ui/packages/package_ui_vehicles_icons/{key}"
                    pm = get_texture_pixmap(path)
                    if pm and not pm.isNull():
                        return pm
                return None

            def _truck_display_icon(self, meta: dict, catalog: dict) -> QPixmap | None:
                pm = self._truck_icon_pixmap(meta.get("icon_key"))
                if pm and not pm.isNull():
                    return pm
                truck_id = meta.get("truck_id")
                if truck_id:
                    alt = self._fuzzy_truck_icon_key(truck_id, catalog.get("game_ids", {}))
                    if alt:
                        return self._truck_icon_pixmap(alt)
                return None

            def _merge_livery_groups_by_vehicle(
                self, raw_groups: dict[str, list[str]], catalog: dict,
            ) -> dict[str, dict]:
                """Merge part-level texture groups that belong to the same vehicle family."""
                merged: dict[str, dict] = {}
                for raw_key, parts in raw_groups.items():
                    family = self._livery_family_key(raw_key, parts, catalog)
                    meta = self._resolve_livery_truck_meta(family, catalog)
                    if family not in merged:
                        merged[family] = {
                            "truck_key": family,
                            "parts": [],
                            **meta,
                        }
                    bucket = merged[family]["parts"]
                    seen = set(bucket)
                    for vfs in parts:
                        if vfs not in seen:
                            bucket.append(vfs)
                            seen.add(vfs)
                return dict(sorted(
                    merged.items(),
                    key=lambda kv: (kv[1].get("display_name") or kv[0]).lower(),
                ))

            def _draft_livery_kit_manifest(
                self, truck_key: str, vfs_list: list[str], design: int, catalog: dict,
            ) -> str:
                import json

                meta = self._resolve_livery_truck_meta(truck_key, catalog)
                payload = {
                    "design": design,
                    "truck_key": truck_key,
                    "truck_id": meta.get("truck_id"),
                    "display_name": meta.get("display_name"),
                    "uv_sheets": len(vfs_list),
                    "parts": [
                        {
                            "file": vfs.split("/")[-1].replace(".pct.resource", ".png"),
                            "part": self._livery_part_short_name(vfs, truck_key),
                            "vfs": vfs,
                        }
                        for vfs in vfs_list
                    ],
                }
                return json.dumps(payload, indent=2, ensure_ascii=False)

            def _draft_livery_kit_readme(
                self, truck_key: str, vfs_list: list[str], design: int, catalog: dict,
            ) -> str:
                meta = self._resolve_livery_truck_meta(truck_key, catalog)
                name = meta.get("display_name") or truck_key.replace("_", " ")
                lines = [
                    f"Livery UV kit — design #{design}",
                    f"Vehicle: {name}",
                    f"Internal key: {truck_key}",
                    "=" * 56,
                    "",
                    f"This kit contains {len(vfs_list)} UV paint sheet(s) at 2048×2048.",
                    "Paint ON TOP of each PNG (keep stripe positions).",
                    "",
                    "Files in this kit:",
                ]
                for vfs in vfs_list:
                    part = self._livery_part_short_name(vfs, truck_key)
                    fname = vfs.split("/")[-1].replace(".pct.resource", ".png")
                    lines.append(f"  • {fname}  —  {part}")
                lines += [
                    "",
                    "Also included after export:",
                    "  • UV_OVERVIEW.png — visual map of all parts",
                    "  • manifest.json — machine-readable file list",
                    "",
                    "Import: Pak Editor → Customize → UV Kit → Import truck kit",
                ]
                return "\n".join(lines)

            def _get_vehicle_sound_index(self) -> dict[str, list[dict]]:
                """Scan sound PAKs for vhc_* engine banks (cached)."""
                if getattr(self, "_vehicle_sound_index", None) is not None:
                    return self._vehicle_sound_index
                index: dict[str, list[dict]] = {}
                if not hasattr(self, "file_tree_data") or not self.file_tree_data:
                    self.file_tree_data = scan_all_files()
                for pak_name in sorted(k for k in self.file_tree_data if "sound" in k.lower()):
                    for fp, sz, _ in list_pak_files(pak_name):
                        base = fp.split("/")[-1].lower()
                        if not base.startswith("vhc_"):
                            continue
                        if base.endswith(".header"):
                            continue
                        if base.endswith(".bnk"):
                            sound_key = base[4:-4]
                            ext = ".bnk"
                        elif base.endswith(".zip"):
                            sound_key = base[4:-4]
                            if sound_key.endswith("_streamed"):
                                sound_key = sound_key[:-9]
                            ext = ".zip"
                        else:
                            continue
                        index.setdefault(sound_key, []).append({
                            "pak": pak_name,
                            "path": fp,
                            "ext": ext,
                            "size": sz,
                        })
                self._vehicle_sound_index = index
                return index

            def _resolve_truck_sounds(self, truck_key: str, truck_id: str | None = None) -> list[dict]:
                """Match game vhc_* sound banks to a livery truck key / game id."""
                index = self._get_vehicle_sound_index()
                lookup = _sound_lookup_keys(truck_key, truck_id)
                norm_lookup = [_normalize_vhc_match_key(k) for k in lookup]
                matches: list[dict] = []
                for sound_key, entries in index.items():
                    sk = sound_key.lower()
                    sk_norm = _normalize_vhc_match_key(sk)
                    score = 0
                    direct = False
                    shared = False
                    for key, nkey in zip(lookup, norm_lookup):
                        base = re.sub(r"_(new|res|old|ai)$", "", key)
                        if sk == key or sk == base:
                            score = max(score, 100)
                            direct = True
                        elif nkey.startswith(sk_norm) or sk_norm.startswith(nkey):
                            score = max(score, 90)
                            direct = True
                        elif sk_norm in nkey or nkey in sk_norm:
                            score = max(score, 82)
                            direct = True
                        alias = _SOUND_BANK_ALIASES.get(base) or _SOUND_BANK_ALIASES.get(key)
                        if not alias and base.startswith("base_"):
                            alias = _SOUND_BANK_ALIASES.get(base[5:])
                        if alias == sk:
                            score = max(score, 72)
                            shared = True
                        sk_t = set(sk_norm.split("_"))
                        nk_t = set(nkey.split("_"))
                        overlap = len(sk_t & nk_t)
                        if overlap >= 2:
                            score = max(score, 35 + overlap * 8)
                    if score <= 0:
                        continue
                    for entry in entries:
                        matches.append({
                            **entry,
                            "sound_key": sound_key,
                            "score": score,
                            "shared_audio": shared and not direct,
                        })
                seen: set[str] = set()
                out: list[dict] = []
                for item in sorted(matches, key=lambda x: (-x["score"], x["path"])):
                    if item["path"] in seen:
                        continue
                    seen.add(item["path"])
                    out.append(item)
                return out

            def _play_audio_ref(self, pak_name: str, fp: str, ext: str) -> None:
                """Play one sound entry (bnk, zip, or wem inside zip) using the media bar."""
                if ext == ".wem":
                    zip_fp, wem_name = fp.rsplit("/", 1)
                    raw_zip = read_file(pak_name, zip_fp)
                    if not raw_zip:
                        QMessageBox.warning(self, "Error", f"Cannot read: {zip_fp}")
                        return
                    with zipfile.ZipFile(BytesIO(raw_zip)) as z:
                        wem_data = z.read(wem_name)
                    self._os_play_raw(wem_data, wem_name)
                    return
                raw = read_file(pak_name, fp)
                if not raw:
                    QMessageBox.warning(self, "Error", f"Cannot read: {fp}")
                    return
                if ext == ".zip":
                    self._play_zip(raw, fp)
                else:
                    self._os_play_raw(raw, fp)

            def _import_livery_truck_kit(self, folder: Path, vfs_list: list[str], game) -> tuple[int, int, list[str]]:
                from lib.pak_textures import replace_texture

                folder = Path(folder)
                ok, skip = 0, 0
                errors: list[str] = []
                self._colors_quiesce_pak_readers()
                self._clear_texture_caches()
                self._replacing = True

                def _import_all(report):
                    # Worker thread: encode + patch each texture; no widget access here.
                    nonlocal ok, skip
                    for i, vfs in enumerate(vfs_list):
                        png_name = vfs.split("/")[-1].replace(".pct.resource", ".png")
                        png_path = folder / png_name
                        if not png_path.is_file():
                            skip += 1
                            continue
                        report(f"Replacing {png_name}…", i, len(vfs_list))
                        try:
                            success, msg = replace_texture(vfs, str(png_path), game)
                            if success:
                                ok += 1
                            else:
                                errors.append(f"{png_name}: {msg}")
                        except Exception as exc:
                            errors.append(f"{png_name}: {exc}")

                try:
                    run_task(self, "Import Truck Kit", "Preparing…", _import_all, progress_arg="report")
                finally:
                    self._replacing = False
                    self._clear_texture_caches()
                return ok, skip, errors
