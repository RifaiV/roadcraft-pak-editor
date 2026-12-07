"""Edit, add, save and restore paint, logo tint and livery tint colours.


Hooks each app provides (app_hooks.py, cards.py, color_dialog.py, livery_editor.py):
    _paint_color_dialog(...), _livery_tint_dialog(key, entry)   the app's own dialogs
    _colors_set_status(text), _COLORS_SAVE_BUTTON               where status text goes
    _colors_backup_search_dirs()                                folders searched on restore
    _colors_swatch_style(r, g, b), _colors_layer_swatch_style(r, g, b)   card swatch looks
"""
from __future__ import annotations

import datetime
import re
import zipfile
from pathlib import Path

from PyQt6.QtWidgets import QFrame, QMessageBox

from lib.texture_loader import rebuild_pak
from app.game_guard import confirm_game_closed
from app.tasks import run_task


class ColorsPaintMixin:
            def _colors_report_unsaved(self) -> None:
                """Show '<n> unsaved change(s) — click <Save button>' where the app shows status."""
                self._colors_set_status(
                    f"{len(self._colors_modified)} unsaved change(s) — click {self._COLORS_SAVE_BUTTON}"
                )

            def _open_color_editor(self, key: str, entry: dict) -> None:
                result = self._paint_color_dialog(
                    title=f"Edit — {key.replace('customization_material_', '')}",
                    key=key,
                    r=entry["r"],
                    g=entry["g"],
                    b=entry["b"],
                    material=entry.get("material", "default_cc"),
                    is_logo=entry.get("is_logo", False),
                )
                if not result:
                    return

                r, g, b = result["r"], result["g"], result["b"]
                mat_n = result["material"]
                entry["r"], entry["g"], entry["b"] = r, g, b
                entry["material"] = mat_n
                prev = self._colors_modified.get(key)
                if isinstance(prev, tuple) and prev and prev[0] == "new":
                    # Still unsaved: keep it a "new" block so _save_colors inserts it.
                    is_logo = prev[5] if len(prev) > 5 else bool(entry.get("is_logo"))
                    self._colors_modified[key] = ("new", r, g, b, mat_n, is_logo)
                else:
                    self._colors_modified[key] = (r, g, b, mat_n)
                swatch = self._colors_scroll_inner.findChild(QFrame, f"swatch_{key}")
                if swatch:
                    swatch.setStyleSheet(self._colors_swatch_style(r, g, b))
                self._colors_report_unsaved()

            def _add_new_color_dialog(self, preset_logo: bool = False) -> None:
                is_logo = preset_logo
                suggested = self._next_customization_key(is_logo)
                result = self._paint_color_dialog(
                    title="Add logo tint" if is_logo else "Add solid paint",
                    key=suggested,
                    r=180,
                    g=60,
                    b=40,
                    material="default_cc",
                    is_logo=is_logo,
                    allow_key_edit=True,
                    allow_type_toggle=True,
                )
                if not result:
                    return

                key = result["key"]
                if not key:
                    QMessageBox.warning(self, "Add color", "Key cannot be empty.")
                    return
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                    QMessageBox.warning(
                        self, "Add color",
                        f"Invalid key '{key}'.\n\nUse only letters, digits and underscores, "
                        "and do not start with a digit.",
                    )
                    return
                pending = getattr(self, "_colors_modified", {}) or {}
                raw = getattr(self, "_colors_raw", "") or ""
                if (
                    key in self._colors_entries
                    or key in pending
                    or re.search(rf"^\s*{re.escape(key)}\s*=", raw, re.M)
                ):
                    QMessageBox.warning(self, "Add color", f"Key '{key}' already exists.")
                    return

                self._colors_entries[key] = {
                    "r": result["r"],
                    "g": result["g"],
                    "b": result["b"],
                    "material": result["material"],
                    "icon": "",
                    "is_livery": False,
                    "is_logo": result["is_logo"],
                }
                self._colors_modified[key] = (
                    "new", result["r"], result["g"], result["b"],
                    result["material"], result["is_logo"],
                )
                self._reload_colors_page(force=True, skip_pak_read=True)

            def _open_livery_tint_editor(self, key: str, entry: dict) -> None:
                """Edit the 3 default tint colours (layer0/1/2) and the finish of a livery."""
                cur_mat = entry.get("material", "default_cc")
                result = self._livery_tint_dialog(key, entry)
                if result is None:
                    return
                new_layers, new_mat = result
                entry["layers"] = new_layers
                entry["r"], entry["g"], entry["b"] = new_layers[0]
                entry["material"] = new_mat
                prev = self._colors_modified.get(key)
                prev_has_mat = isinstance(prev, tuple) and bool(prev) and prev[0] == "layers_mat"
                # cur_mat already reflects an earlier unsaved finish change; keep that change pending.
                if new_mat != cur_mat or prev_has_mat:
                    self._colors_modified[key] = ("layers_mat", new_layers, new_mat)
                else:
                    self._colors_modified[key] = ("layers", new_layers)

                for i, (r, g, b) in enumerate(new_layers):
                    sw = self._colors_scroll_inner.findChild(QFrame, f"livery_{key}_layer{i}")
                    if sw:
                        sw.setStyleSheet(self._colors_layer_swatch_style(r, g, b))
                self._colors_report_unsaved()

            def _save_colors(self) -> None:
                if not getattr(self, "_colors_modified", None):
                    QMessageBox.information(self, "No Changes", "No unsaved color changes.")
                    return
                if not confirm_game_closed(self):
                    return
                game = self._get_game_root()
                if not game:
                    QMessageBox.warning(self, "Error", "Game folder not set.")
                    return

                import re, shutil, datetime, zipfile as _zf
                pak = game / "paks/client/default/default_other.pak"
                if getattr(self, "_colors_raw_lossy", False):
                    QMessageBox.critical(
                        self, "Save Refused",
                        "auto_materials_library.sso in default_other.pak is not valid UTF-8.\n\n"
                        "Saving would permanently corrupt the non-UTF-8 bytes, so nothing was written.",
                    )
                    return
                if not getattr(self, "_colors_raw", None):
                    QMessageBox.warning(self, "Error", "Color data is not loaded yet.")
                    return
                if not self._colors_sso_unchanged_on_disk(pak):
                    return

                changes = dict(self._colors_modified)
                try:
                    raw, failed = self._colors_apply_sso_changes(self._colors_raw, changes)
                    if failed:
                        failed_keys = {k for k, _ in failed}
                        ok_keys = [k for k in changes if k not in failed_keys]
                        lines = "\n".join(f"• {k}: {why}" for k, why in failed[:15])
                        if len(failed) > 15:
                            lines += f"\n… and {len(failed) - 15} more"
                        if not ok_keys:
                            QMessageBox.critical(
                                self, "Save Failed",
                                f"These change(s) could not be applied:\n{lines}\n\nNothing was saved.",
                            )
                            return
                        if QMessageBox.question(
                            self, "Some Changes Failed",
                            f"These change(s) could not be applied:\n{lines}\n\n"
                            f"Save the other {len(ok_keys)} change(s) anyway?\n"
                            "The failed change(s) stay unsaved.",
                            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        ) != QMessageBox.StandardButton.Yes:
                            return
                        changes = {k: changes[k] for k in ok_keys}
                        raw, failed = self._colors_apply_sso_changes(self._colors_raw, changes)
                        if failed:
                            QMessageBox.critical(
                                self, "Save Failed",
                                "Could not apply the remaining changes:\n"
                                + "\n".join(f"• {k}: {why}" for k, why in failed[:15])
                                + "\n\nNothing was saved.",
                            )
                            return
                except ValueError as e:
                    QMessageBox.critical(self, "Save Failed", f"{e}\n\nNothing was saved.")
                    return

                from app.settings import ensure_backup_dir
                from lib.texture_loader import copy_pak_backup, remove_pak_sidecar_cache

                ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                self._colors_quiesce_pak_readers()
                bak = None
                try:
                    bak_dir = ensure_backup_dir()
                    bak = bak_dir / f"default--default_other.pak@{ts}.bak"
                    run_task(self, "Saving colors", "Backing up default_other.pak…", copy_pak_backup, pak, bak)
                except OSError as e:
                    QMessageBox.critical(
                        self, "Save Failed",
                        "Could not back up default_other.pak"
                        + (f" to:\n{bak}" if bak else "")
                        + f"\n\n{e}\n\nNothing was saved.",
                    )
                    return
                try:
                    run_task(
                        self, "Saving colors", "Writing default_other.pak…",
                        rebuild_pak, pak,
                        {"ssl/autogen_designer_wizard/materials/auto_materials_library.sso": raw.encode("utf-8")},
                        validate_sizes=False,
                    )
                except Exception as e:
                    QMessageBox.critical(self, "Save Failed", str(e))
                    return
                remove_pak_sidecar_cache(pak)

                self._colors_raw = raw
                for key in changes:
                    self._colors_modified.pop(key, None)
                self._colors_entries = self._parse_colors_sso(raw)
                try:
                    self._colors_pak_mtime = pak.stat().st_mtime
                except OSError:
                    pass
                left = len(self._colors_modified)
                self._colors_set_status(
                    f"Saved — {left} change(s) still unsaved." if left
                    else "Saved — launch the game to see your colors."
                )
                QMessageBox.information(
                    self, "Saved",
                    f"Colors saved to default_other.pak\nBackup: {bak.name}\n\n"
                    "Launch RoadCraft and go to truck customization to see the new color(s).",
                )
                self._reload_colors_page(force=True, skip_pak_read=True)

            def _colors_sso_unchanged_on_disk(self, pak) -> bool:
                """True if the .sso in the PAK still matches what was loaded.

                Otherwise saving would silently undo changes made since loading (a game
                update, the other RoadCraft editor, ...). Offers to reload; pending edits
                are re-applied on reload.
                """
                import zipfile as _zf_check

                sso_vfs = "ssl/autogen_designer_wizard/materials/auto_materials_library.sso"
                try:
                    with _zf_check.ZipFile(pak) as z:
                        on_disk = z.read(sso_vfs)
                except Exception as e:
                    QMessageBox.critical(
                        self, "Save Failed",
                        f"Could not read default_other.pak:\n{e}\n\nNothing was saved.",
                    )
                    return False
                if on_disk == self._colors_raw.encode("utf-8"):
                    return True
                if QMessageBox.question(
                    self, "File Changed",
                    "default_other.pak changed after the colors were loaded\n"
                    "(for example by a game update or another editor).\n\n"
                    "Saving now would undo those changes, so nothing was saved.\n\n"
                    "Reload the current file and keep your unsaved edits?\n"
                    "Then click Save again.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                ) == QMessageBox.StandardButton.Yes:
                    self._reload_colors_page(force=True)
                return False

            def _colors_confirm_discard(self) -> bool:
                """True if there are no unsaved color changes or the user agrees to discard them."""
                pending = getattr(self, "_colors_modified", None) or {}
                n = len(pending)
                if not n:
                    return True
                return QMessageBox.question(
                    self, "Unsaved Changes",
                    f"You have {n} unsaved color change(s). Discard them?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) == QMessageBox.StandardButton.Yes

            @staticmethod
            def _colors_backup_sort_key(path: Path) -> float:
                """Newest-first key for old (@YYYYmmdd-HHMMSS) and new (@YYYYmmdd-HHMMSS-ffffff) backups.

                copy2-era backups kept the PAK's old mtime, so the timestamp in the name wins when later.
                """
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    mtime = 0.0
                m = re.search(r"@(\d{8}-\d{6})(?:-(\d{1,6}))?\.bak$", path.name)
                if m:
                    try:
                        ts = datetime.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")
                        if m.group(2):
                            ts = ts.replace(microsecond=int(m.group(2).ljust(6, "0")))
                        return max(mtime, ts.timestamp())
                    except (ValueError, OverflowError, OSError):
                        pass
                return mtime

            def _colors_pick_backup(self, baks: list) -> "Path | None":
                """Let the user choose which default_other.pak backup to restore (newest first)."""
                from PyQt6.QtWidgets import QInputDialog

                labels = []
                for i, bak in enumerate(baks):
                    when = datetime.datetime.fromtimestamp(self._colors_backup_sort_key(bak))
                    tag = "  (newest)" if i == 0 else ("  (oldest)" if i == len(baks) - 1 else "")
                    labels.append(f"{when:%Y-%m-%d %H:%M:%S}{tag}   {bak.name}")
                choice, ok = QInputDialog.getItem(
                    self, "Restore colors",
                    "Choose a backup of default_other.pak to restore.\n"
                    "The oldest backup is usually the original game file.",
                    labels, 0, False,
                )
                if not ok or choice not in labels:
                    return None
                return baks[labels.index(choice)]

            def _restore_colors_backup(self) -> None:
                import shutil
                from lib.texture_loader import remove_pak_sidecar_cache

                baks: list[Path] = []
                for bak_dir in self._colors_backup_search_dirs():
                    baks.extend(bak_dir.glob("default--default_other.pak@*.bak"))
                baks = sorted(baks, key=self._colors_backup_sort_key, reverse=True)
                if not baks:
                    QMessageBox.information(self, "No Backup", "No backup found for default_other.pak.")
                    return
                if not confirm_game_closed(self):
                    return
                latest = self._colors_pick_backup(baks)
                if latest is None:
                    return
                if QMessageBox.question(
                    self, "Restore", f"Restore default_other.pak from:\n{latest.name}?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
                if not self._colors_confirm_discard():
                    return
                game = self._get_game_root()
                if not game:
                    QMessageBox.warning(self, "Restore", "Game folder not set.")
                    return
                pak = game / "paks/client/default/default_other.pak"
                sso_vfs = "ssl/autogen_designer_wizard/materials/auto_materials_library.sso"
                def _check_backup(path):
                    # testzip() reads every entry of a ~250 MB PAK: run it off the UI thread.
                    with zipfile.ZipFile(path) as z:
                        return z.testzip(), sso_vfs in z.namelist()

                try:
                    bad, has_sso = run_task(
                        self, "Restore colors", "Checking backup…", _check_backup, latest,
                    )
                except Exception as e:
                    QMessageBox.critical(
                        self, "Restore Failed",
                        f"Backup is not a readable PAK:\n{latest}\n\n{e}\n\nNothing was restored.",
                    )
                    return
                if bad or not has_sso:
                    QMessageBox.critical(
                        self, "Restore Failed",
                        f"Backup failed validation:\n{latest}\n\n"
                        + (f"Corrupt entry: {bad}" if bad else f"Missing {sso_vfs}")
                        + "\n\nNothing was restored.",
                    )
                    return
                self._colors_quiesce_pak_readers()
                try:
                    from lib.texture_loader import PakRebuildError, restore_pak_from_backup
                    # The backup was already checked with testzip() above.
                    run_task(
                        self, "Restore colors", "Restoring default_other.pak…",
                        restore_pak_from_backup, latest, pak, validate=False,
                    )
                except (OSError, PakRebuildError) as e:
                    QMessageBox.critical(
                        self, "Restore Failed",
                        f"Could not restore default_other.pak (is RoadCraft running?):\n\n{e}",
                    )
                    return
                remove_pak_sidecar_cache(pak)
                self._colors_modified = {}
                self._invalidate_colors_cache()
                self._reload_colors_page(force=True)
                self._colors_set_status(f"Restored from {latest.name}")
