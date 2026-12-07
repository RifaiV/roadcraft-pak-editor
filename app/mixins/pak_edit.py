"""PAK replace, export, and backup."""
from __future__ import annotations

from app.mixins._common_imports import *  # noqa: F403
from app._paths import PAK_BACKUPS_DIR, pak_backup_dirs
from lib.texture_loader import copy_pak_backup, encode_text_bytes, restore_pak_from_backup
from lib.safe_paths import private_temp_path, safe_file_name, safe_join
from lib.texture_loader import get_texture_qimage
from app.tasks import run_task
from app.game_guard import confirm_game_closed


def _format_size(n: int) -> str:
    """Human-readable byte count (KB/MB/GB, 1024-based)."""
    if n < 1024:
        return f"{n:,} bytes"
    size = float(n)
    for unit in ("KB", "MB", "GB"):
        size /= 1024
        if size < 1024 or unit == "GB":
            break
    return f"{size:,.1f} {unit}"


def _backup_files_size(files) -> int:
    """Total size in bytes of the given backup files (missing files count as 0)."""
    total = 0
    for f in files:
        try:
            total += Path(f).stat().st_size
        except OSError:
            pass
    return total


def _rebuild_and_drop_cache(pak_path, replacements, *, validate_sizes):
    """Worker-thread body for one PAK write: rebuild, then drop the game's .pak.cache."""
    rebuild_pak(pak_path, replacements, validate_sizes=validate_sizes)
    remove_pak_sidecar_cache(pak_path)


def _restore_and_drop_cache(bak, pak_path):
    """Worker-thread body: restore a PAK from a backup known to be valid."""
    restore_pak_from_backup(bak, pak_path, validate=False)
    remove_pak_sidecar_cache(pak_path)


def _export_textures(jobs, report, canceled):
    """Worker-thread body for texture export. ``jobs`` is a list of (texture_path, folder).

    Uses only thread-safe, uncached decoders (QImage, not QPixmap), so memory stays flat
    even for "Export all". Existing files are skipped. Returns (ok, failed, canceled).
    """
    ok = fail = 0
    total = len(jobs)
    for i, (path, folder) in enumerate(jobs):
        if canceled():
            return ok, fail, True
        name = path.rstrip('/').split('/')[-1]
        report(f"Exporting {i + 1:,}/{total:,} — {name}", i, total)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            is_font = path.endswith('.ttf') or path.endswith('.otf')
            bsvg_result = (
                get_texture_svg(path)
                if (path.endswith('.bsvg') or path.startswith('svg/')) else None
            )
            if bsvg_result:
                out = safe_join(folder, bsvg_result[1])
            elif is_font:
                out = safe_join(folder, name)
            else:
                out = safe_join(folder, f"{name}.png")
            if out.exists():
                continue
            if bsvg_result:
                out.write_text(bsvg_result[0], encoding='utf-8')
                ok += 1
            elif is_font:
                fd = get_font_bytes(path)
                if fd:
                    out.write_bytes(fd)
                    ok += 1
                else:
                    fail += 1
            else:
                img = get_texture_qimage(path)
                if img is not None and not img.isNull() and img.save(str(out)):
                    ok += 1
                else:
                    fail += 1
        except (OSError, ValueError) as e:
            print(f"[export] {path}: {e}", file=sys.stderr)
            fail += 1
    report("Done", total, total)
    return ok, fail, False


def _backup_ts() -> str:
    """Backup-name timestamp; microseconds avoid collisions within one second."""
    return datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')


class PakEditMixin:
        def _stop_background_workers(self):
            """Block until every background thread that reads PAKs has finished.

            Call before any PAK write/restore (and before close_all_pak_handles).
            """
            loaders = list(getattr(self, "_retired_loaders", None) or [])
            current = getattr(self, "_loader", None)
            if current is not None:
                loaders.append(current)
            for ld in loaders:
                try:
                    ld.quit_now()
                    ld.wait()  # no timeout: the PAK must not be read during the write
                except RuntimeError:
                    pass  # underlying QThread already deleted
            stop_colors = getattr(self, "_stop_color_thumb_worker", None)
            if callable(stop_colors):
                stop_colors()

        def _recover_pak_after_failure(self, pak_path, bak, before):
            """After a failed write, restore ``pak_path`` from ``bak`` if it changed.

            ``before`` is (size, mtime_ns) taken just before the write. Returns a
            note for the error dialog.
            """
            if bak is None:
                return "\n\nNo backup was created; the PAK was not modified."
            try:
                st = Path(pak_path).stat()
                unchanged = before is not None and (st.st_size, st.st_mtime_ns) == before
            except OSError:
                unchanged = False
            if unchanged:
                return f"\n\nThe PAK was not modified.\nBackup: {bak.name}"
            try:
                run_task(self, "Restoring", f"Restoring {Path(pak_path).name} from backup…",
                         _restore_and_drop_cache, bak, pak_path)
                return f"\n\nThe PAK was restored from backup {bak.name}."
            except Exception as e:
                return (
                    f"\n\nAutomatic restore FAILED: {e}\n"
                    f"Restore it with the Backups button before launching the game:\n{bak}"
                )

        def _open_backup_manager(self):
            """Show backup management dialog with restore capability."""
            backup_files: list[Path] = []
            for backup_dir in pak_backup_dirs():
                backup_dir.mkdir(parents=True, exist_ok=True)
                backup_files.extend(sorted(backup_dir.glob("*.bak"), reverse=True))
            if not backup_files:
                QMessageBox.information(self, "Backups", "No backups found.")
                return
            from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout,
                                         QListWidget, QPushButton, QLabel)
            dlg = QDialog(self)
            dlg.setWindowTitle("PAK Backups")
            dlg.setMinimumSize(700, 450)
            dlg.setStyleSheet(f"background: {BG}; color: {TEXT};")
            lo = QVBoxLayout(dlg)
            lo.setContentsMargins(16, 16, 16, 16)
            lo.setSpacing(12)
            title = QLabel("Restore original PAK files from backup")
            title.setStyleSheet(f"color: {TEXT}; font-size: 14px; font-weight: 700; border: none;")
            lo.addWidget(title)
            desc = QLabel("Select a backup and click Restore. Caches refresh automatically — no restart needed.")
            desc.setStyleSheet(f"color: {TEXT2}; font-size: 11px; border: none;")
            lo.addWidget(desc)
            size_lbl = QLabel()
            size_lbl.setWordWrap(True)
            size_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            size_lbl.setStyleSheet(f"color: {TEXT2}; font-size: 11px; border: none;")
            lo.addWidget(size_lbl)
            self._update_backup_size_label(size_lbl)
            bak_list = QListWidget()
            bak_list.setStyleSheet(
                f"QListWidget {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 6px; }}"
                f"QListWidget::item {{ padding: 10px 14px; border-bottom: 1px solid {BORDER}; color: {TEXT2}; font-size: 11px; }}"
                f"QListWidget::item:hover {{ background: {_rgba(240, 184, 0, 8)}; color: {TEXT}; }}"
                f"QListWidget::item:selected {{ background: {_rgba(240, 184, 0, 18)}; color: {ACCENT}; }}"
            )
            seen: set[str] = set()
            for f in backup_files:
                key = str(f.resolve())
                if key in seen:
                    continue
                seen.add(key)
                sz = f.stat().st_size // 1024
                modified = datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime('%Y-%m-%d %H:%M')
                resolved = resolve_backup_file(f)
                if resolved:
                    pak_label, _ = resolved
                else:
                    pak_label = f.stem.split('@')[0].replace('--', '/').replace('_', '/', 1)
                ts = f.stem.split('@')[1] if '@' in f.stem else ''
                name = f"{pak_label}  [{ts}]"
                item = QListWidgetItem(f"{name}  ({sz} KB)  — {modified}")
                item.setData(Qt.ItemDataRole.UserRole, str(f))
                if not resolved:
                    item.setForeground(QColor("#E74C3C"))
                    item.setToolTip("Original PAK not found — check Game Folder path")
                bak_list.addItem(item)
            lo.addWidget(bak_list, 1)
            btn_lo = QHBoxLayout()
            restore_btn = QPushButton("Restore Selected")
            restore_btn.setStyleSheet(
                f"QPushButton {{ background: #C0392B; color: white; border: none; border-radius: 6px; "
                f"padding: 8px 20px; font-weight: 700; font-size: 12px; }}"
                f"QPushButton:hover {{ background: #E74C3C; }}"
            )
            restore_btn.clicked.connect(lambda: self._do_restore_backup(dlg, bak_list))
            btn_lo.addWidget(restore_btn)
            delete_btn = QPushButton("Delete Selected")
            delete_btn.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {TEXT2}; border: 1px solid {BORDER}; "
                f"border-radius: 6px; padding: 8px 20px; font-size: 12px; }}"
                f"QPushButton:hover {{ color: #E74C3C; border-color: #E74C3C; }}"
            )
            delete_btn.clicked.connect(lambda: self._do_delete_backup(dlg, bak_list, size_lbl))
            btn_lo.addWidget(delete_btn)
            btn_lo.addStretch()
            close_btn = QPushButton("Close")
            close_btn.setStyleSheet(
                f"QPushButton {{ background: transparent; color: {TEXT2}; border: 1px solid {BORDER}; "
                f"border-radius: 6px; padding: 8px 20px; font-size: 12px; }}"
                f"QPushButton:hover {{ color: {TEXT}; }}"
            )
            close_btn.clicked.connect(dlg.reject)
            btn_lo.addWidget(close_btn)
            lo.addLayout(btn_lo)
            dlg.exec()

        @staticmethod
        def _all_backup_files() -> list[Path]:
            """Every *.bak in the backup folder(s), without duplicates."""
            files: list[Path] = []
            seen: set[str] = set()
            for backup_dir in pak_backup_dirs():
                if not backup_dir.is_dir():
                    continue
                for f in backup_dir.glob("*.bak"):
                    key = str(f.resolve())
                    if key not in seen:
                        seen.add(key)
                        files.append(f)
            return files

        def _update_backup_size_label(self, label) -> None:
            dirs = [d for d in pak_backup_dirs() if d.is_dir()]
            files = self._all_backup_files()
            label.setText(
                f"{len(files)} backup(s) using {_format_size(_backup_files_size(files))} in:\n"
                + "\n".join(str(d) for d in dirs)
            )

        def _do_delete_backup(self, dlg, bak_list, size_lbl=None):
            """Delete the selected backup file after confirmation (never automatic)."""
            item = bak_list.currentItem()
            if not item:
                return
            bak_path = Path(item.data(Qt.ItemDataRole.UserRole))
            try:
                size = bak_path.stat().st_size
            except OSError:
                size = 0
            if QMessageBox.question(
                dlg, "Delete Backup",
                f"Delete this backup permanently?\n\n{bak_path.name}  ({_format_size(size)})\n\n"
                "This cannot be undone.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return
            tag = bak_path.stem.split("@")[0]
            same_pak = [p for p in self._all_backup_files() if p.stem.split("@")[0] == tag]
            oldest = min(same_pak, key=self._colors_backup_sort_key) if same_pak else None
            if oldest is not None and oldest.resolve() == bak_path.resolve():
                resolved = resolve_backup_file(bak_path)
                pak_label = resolved[0] if resolved else tag.replace("--", "/")
                if QMessageBox.warning(
                    dlg, "Delete Oldest Backup",
                    f"This is the oldest backup of {pak_label}, usually the original game file.\n\n"
                    "Without it you may not be able to undo your changes "
                    "(other than by verifying the game files in Steam / Epic).\n\n"
                    "Delete it anyway?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
            try:
                bak_path.unlink()
            except FileNotFoundError:
                pass
            except OSError as e:
                QMessageBox.critical(dlg, "Delete Backup", f"Could not delete {bak_path.name}:\n{e}")
                return
            bak_list.takeItem(bak_list.row(item))
            if size_lbl is not None:
                self._update_backup_size_label(size_lbl)
            self.statusBar().showMessage(f"Deleted backup {bak_path.name}")

        def _do_restore_backup(self, dlg, bak_list):
            item = bak_list.currentItem()
            if not item:
                return
            bak_path = Path(item.data(Qt.ItemDataRole.UserRole))
            resolved = resolve_backup_file(bak_path)
            if not resolved:
                tag = bak_path.stem.split('@')[0]
                QMessageBox.warning(
                    dlg, "Error",
                    f"Cannot find original PAK for:\n{tag.replace('--', '/')}\n\n"
                    "Make sure the Game Folder points to the same RoadCraft install "
                    "where this backup was created.",
                )
                return
            pak_name, pak_path = resolved
            ts = bak_path.stem.split("@", 1)[-1] if "@" in bak_path.stem else ""
            backup_dir = bak_path.parent
            related = sorted(
                p for p in backup_dir.glob(f"*@{ts}.bak")
                if p != bak_path and p.is_file()
            ) if ts else []
            extra = ""
            if related:
                extra = (
                    "\n\nAlso restore backups from the same session?\n"
                    + "\n".join(f"  • {p.name}" for p in related)
                )
            if QMessageBox.warning(
                dlg, "Restore Backup",
                f"Overwrite {pak_path.name} with backup?\n\n{bak_path.name}{extra}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return
            if not confirm_game_closed(dlg):
                return
            from lib.texture_loader import close_all_pak_handles
            self._stop_background_workers()
            close_all_pak_handles()
            to_restore = [bak_path]
            if related and QMessageBox.question(
                dlg, "Restore Related Backups",
                "Restore all PAK backups from this replace session?\n"
                "(Recommended after a minimap edit — needs resources.pak + default_pct_*.pak)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            ) == QMessageBox.StandardButton.Yes:
                to_restore.extend(related)
            restored_names: list[str] = []
            failed: list[str] = []
            jobs: list[tuple[Path, Path]] = []
            for bp in to_restore:
                res = resolve_backup_file(bp)
                if not res:
                    failed.append(bp.name)
                    continue
                jobs.append((bp, res[1]))

            def _restore_all(report):
                # Worker thread: testzip-validates each backup, copies it to a temp file
                # next to the PAK and swaps it in with os.replace (never in place).
                for bp, dest in jobs:
                    report(f"Validating and restoring {dest.name}…")
                    try:
                        restore_pak_from_backup(bp, dest)
                        remove_pak_sidecar_cache(dest)
                        restored_names.append(dest.name)
                    except Exception as e:
                        failed.append(f"{dest.name}: {e}")

            if jobs:
                run_task(dlg, "Restore Backup", "Validating backups…", _restore_all,
                         progress_arg="report")
            if not restored_names:
                QMessageBox.critical(
                    dlg, "Restore Failed",
                    "Could not restore any PAK.\n\nClose RoadCraft and try again.\n\n"
                    + "\n".join(failed),
                )
                return
            self._refresh_after_pak_change()
            msg = "Restored:\n" + "\n".join(f"  • {n}" for n in restored_names)
            if failed:
                msg += "\n\nFailed:\n" + "\n".join(f"  • {x}" for x in failed)
            QMessageBox.information(dlg, "Restored", msg + "\n\nPreviews and file tree were refreshed.")
            dlg.accept()

        def _refresh_after_pak_change(self):
            """Reload from disk after a PAK was replaced or restored (stay open)."""
            self._clear_texture_caches()
            self._load_file_tree()
            if getattr(self, "current_items", None):
                self._apply_filter()
            cur = self.file_tree.tree.currentItem()
            if cur:
                self._on_tree_item(cur, None)
            self.statusBar().showMessage("PAK updated — reloaded from disk")

        def _clear_texture_caches(self):
            from lib.texture_loader import clear_game_pak_caches, close_all_pak_handles
            import gc
            close_all_pak_handles()
            gc.collect()
            root = self._get_game_root()
            if root:
                clear_game_pak_caches(root)

        def _run_texture_replace(self, *, linkpct_vfs=None, package_path=None, image_path=None, title="Replace Texture"):
            """Single safe PCT replace path (BC1/BC3/BC7/RGBA + all mips)."""
            game_root = self._get_game_root()
            if not game_root:
                QMessageBox.warning(
                    self, "Game Path Required",
                    "Set the RoadCraft game folder first (contains paks/).\n"
                    "Use Settings or restart the viewer with the game installed.",
                )
                return False
            if not confirm_game_closed(self):
                return False

            if image_path is None:
                image_path, _ = QFileDialog.getOpenFileName(
                    self, title,
                    "", "Images (*.png *.jpg *.jpeg *.tga *.bmp *.webp);;All files (*)",
                )
                if not image_path:
                    return False

            from lib.pak_textures import replace_texture, replace_texture_by_package_path

            # Stop thumbnail threads, then close ALL cached ZIP handles before the
            # replace and keep them closed.
            # Do NOT call processEvents() during the replace — it causes the viewer to
            # reopen ZIP handles mid-write which triggers WinError 5 (file locked).
            self._stop_background_workers()
            self._clear_texture_caches()
            self._replacing = True

            self.media_bar.setFixedHeight(52)
            self.statusBar().showMessage("Encoding and patching texture mips...")

            from app.tasks import run_task

            try:
                # Encoding + PAK rewrite run on a worker thread; the window keeps painting
                # and a modal dialog shows progress (no processEvents re-entrancy).
                if linkpct_vfs:
                    ok, msg = run_task(
                        self, title, "Encoding and patching texture mips…",
                        replace_texture, linkpct_vfs, image_path, game_root,
                        progress_arg="progress_cb",
                    )
                elif package_path:
                    ok, msg = run_task(
                        self, title, "Encoding and patching texture mips…",
                        replace_texture_by_package_path, package_path, image_path, game_root,
                        progress_arg="progress_cb",
                    )
                else:
                    self._replacing = False
                    self.media_bar.setFixedHeight(0)
                    return False
            except Exception as e:
                self._replacing = False
                self.media_bar.setFixedHeight(0)
                self.statusBar().showMessage("Texture replace failed")
                QMessageBox.critical(self, "Texture Replacement Failed", str(e))
                return False

            self._replacing = False
            self.media_bar.setFixedHeight(0)
            self._clear_texture_caches()
            if ok:
                self.statusBar().showMessage("Texture replaced")
                QMessageBox.information(self, "Texture Replaced", msg)
            else:
                self.statusBar().showMessage("Texture replace failed")
                QMessageBox.critical(self, "Texture Replacement Failed", msg)
            return ok

        def _replace_texture(self, data):
            """Replace GPU mip data for a .texture.asset entry (Textures / Files tree)."""
            if not data or data[0] != 'file':
                return
            fp = data[2]
            if not fp.endswith('.texture.asset'):
                QMessageBox.warning(self, "Error", "Not a .texture.asset file.")
                return

            parts = fp.split('/')
            package_path = '/'.join(parts[:-1]).replace('.asset', '')
            display = fp.split('/')[-1]

            minimap_warn = ""
            if "/minimaps/" in package_path.replace("\\", "/").lower():
                minimap_warn = (
                    "\n\nMinimap (BC7): the game may crash when you open that map in the hub. "
                    "Do not convert minimaps to RGBA — that crashes on startup. "
                    "Restore both related backups (resources.pak + default_pct_*.pak) if needed."
                )
            reply = QMessageBox.warning(
                self, "Replace Texture",
                "Your image will be resized to the game's resolution and encoded to "
                "match the original BC1/BC3/BC7 format.\n\n"
                "Close RoadCraft before replacing.\n\n"
                f"Package: {package_path}\n"
                "A backup is created before any change."
                + minimap_warn,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

            self._run_texture_replace(
                package_path=package_path,
                title=f"Replacement image for {display}",
            )

        def _replace_any_file(self, data, pick=None):
            """Replace any file in any PAK (from file tree context menu)."""
            if not data or data[0] != 'file': return
            pak_name, fp = data[1], data[2]
            display = fp.split('/')[-1]

            # .texture.asset — never raw-replace with a PNG
            if fp.endswith('.texture.asset'):
                raw_meta = read_file(pak_name, fp)
                if raw_meta:
                    self._replace_texture_asset(pak_name, fp, raw_meta.decode('utf-8', errors='replace'))
                else:
                    QMessageBox.warning(self, "Error", "Cannot read .texture.asset descriptor.")
                return

            # .pct.resource is a text header — redirect to sibling .texture.asset
            if fp.endswith('.pct.resource') and pick is None:
                folder = fp.rsplit('/', 1)[0]
                pkg = folder.rsplit('/', 1)[-1]
                if pkg.endswith('.asset'):
                    tex_fp = f"{folder}/{pkg[:-6]}.texture.asset"
                    raw_meta = read_file(pak_name, tex_fp)
                    if raw_meta and b'res_desc_texture' in raw_meta:
                        self._replace_texture_asset(
                            pak_name, tex_fp, raw_meta.decode('utf-8', errors='replace'),
                        )
                        return
                QMessageBox.warning(
                    self, "Not an Image File",
                    f"{display} is the texture format descriptor (text), not pixels.\n\n"
                    "Find the matching .texture.asset and use Replace Texture…",
                )
                return

            if pick is None and display.endswith('.asset'):
                raw_meta = read_file(pak_name, fp)
                if raw_meta:
                    meta_text = raw_meta.decode('utf-8', errors='replace')
                    import re as _re
                    # Case 1 – BSVG-backed icon: redirect to the real .bsvg file
                    bsvg_match = _re.search(r'bytecodeBlob:\s*(\S+\.bsvg)', meta_text)
                    if bsvg_match:
                        bsvg_name = bsvg_match.group(1)
                        from lib.texture_loader import list_pak_files
                        for other_pak in ['default/default_other.pak']:
                            for fpath, fsz, _ in list_pak_files(other_pak):
                                if fpath.endswith(bsvg_name):
                                    QMessageBox.information(self, "Redirecting",
                                        f"Replacing the actual BSVG file:\n"
                                        f"{other_pak} → {bsvg_name}")
                                    self._replace_any_file(('file', other_pak, fpath))
                                    return
                        QMessageBox.warning(self, "Error",
                            f"Cannot find {bsvg_name}.\n"
                            f"Replace the .bsvg file directly from the Files tab.")
                        return

                    # Case 2 – standard texture descriptor: use the PCT pipeline
                    if '__type: res_desc_texture' in meta_text:
                        self._replace_texture_asset(pak_name, fp, meta_text)
                        return

            # Block raw .pct_mip replacement — must use the texture encode pipeline
            if fp.endswith('.pct_mip') or display.endswith('.pct_mip'):
                QMessageBox.warning(
                    self, "Use Texture Replace",
                    f"{display} is GPU-compressed pixel data, not a PNG.\n\n"
                    "Do NOT replace it with a raw image file — that corrupts the PAK "
                    "and the game will hang on shader load.\n\n"
                    "Instead, find the matching .texture.asset in resources.pak and use "
                    "Replace Texture (PNG→PCT) or Replace File on a res_desc_texture .asset.",
                )
                return

            if pick is None:
                pick = QFileDialog.getOpenFileName(self, f"Replace {display}", "", "All files (*)")[0]
                if not pick: return
            p = Path(pick)
            if p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.bmp', '.tga', '.webp'):
                orig = read_file(pak_name, fp) or b''
                if (
                    fp.endswith(('.pct.resource', '.texture.asset'))
                    or orig.lstrip().startswith(b'__type:')
                ):
                    QMessageBox.warning(
                        self, "Use Replace Texture",
                        f"{display} is a text/binary game descriptor, not a PNG slot.\n\n"
                        "Use Replace Texture… on the .texture.asset in resources.pak.",
                    )
                    return
            # Auto-convert SVG → BSVG
            if display.endswith('.bsvg') and p.suffix.lower() == '.svg':
                from lib.bsvg import convert_to_bsvg
                from lib.texture_loader import bsvg_get_size

                # Read original BSVG from PAK to get its coordinate dimensions so the
                # replacement icon is scaled to the exact same size as the original.
                orig_data = read_file(pak_name, fp)
                orig_w, orig_h = bsvg_get_size(orig_data) if orig_data else (None, None)
                target_size = (orig_w, orig_h) if orig_w else None

                if target_size:
                    self.m_name.setText(
                        f"Converting {p.name} -> BSVG "
                        f"(resizing to {orig_w:.0f}x{orig_h:.0f})")
                else:
                    self.m_name.setText(f"Converting {p.name} to BSVG...")
                self.media_bar.setFixedHeight(52)
                from PyQt6.QtCore import QCoreApplication
                QCoreApplication.processEvents()
                out = private_temp_path(display)
                result = convert_to_bsvg(str(p), str(out), target_size=target_size)
                if result and Path(result).exists():
                    pick = result
                    size_info = (f" [{orig_w:.0f}x{orig_h:.0f}]" if target_size else "")
                    self.m_name.setText(f"Converted: {Path(pick).name}{size_info}")
                    QCoreApplication.processEvents()
                else:
                    QMessageBox.warning(self, "Error", f"Cannot convert {p.name} to BSVG.")
                    self.media_bar.setFixedHeight(0)
                    return
            if QMessageBox.warning(self, "Replace File",
                f"Replace {display} in {pak_name}?\n\nBackup will be saved.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                self.media_bar.setFixedHeight(0)
                return
            self._do_replace_in_pak(pak_name, fp, pick, display)
            self.media_bar.setFixedHeight(0)

        def _replace_texture_asset(self, pak_name: str, fp: str, meta_text: str):
            """Handle replacement of a .texture.asset (res_desc_texture) file.

            .texture.asset files are PLAIN-TEXT DESCRIPTORS — not images.
            Replacing them with a raw PNG/JPG immediately crashes the game because
            the engine tries to parse PNG bytes as a YAML-like config file.

            Real pixel data lives in default_pct_N.pak as raw compressed mip files.
            This method reads the proper descriptor chain to find those files and
            offers to replace them correctly.
            """
            import re as _re
            from lib.pak_textures import (
                load_pct_resource, build_mip_index, find_mip_in_paks,
                resolve_mip_pak_entries, _FORMAT_INFO,
            )

            game_root = self._get_game_root()

            link_match = _re.search(r'linkPct:\s*res://(\S+)', meta_text)
            linkpct_vfs = link_match.group(1) if link_match else None

            fname = fp.split('/')[-1]

            pct_info = None
            if linkpct_vfs and game_root:
                pct_info = load_pct_resource(linkpct_vfs, game_root)

            # Build info lines for the dialog
            info_lines = [
                f"<b>{fname}</b> is a plain-text pointer, not the actual image.",
                "",
                "What you see in the viewer comes from a 3-step chain:",
                "&nbsp;&nbsp;1. <b>.texture.asset</b> &rarr; points to .pct.resource",
                "&nbsp;&nbsp;2. <b>.pct.resource</b> &rarr; holds dimensions, format, mip list",
                "&nbsp;&nbsp;3. <b>.pct_mip</b> in default_pct_N.pak &rarr; the real pixel data",
                "",
                "Replacing the .texture.asset with a PNG puts raw PNG bytes where",
                "the game expects plain text — it crashes trying to parse them.",
                "<br>This tool will replace the actual <b>.pct_mip</b> pixel data instead.",
            ]

            can_replace = False
            if pct_info:
                sx, sy = pct_info.get('sx'), pct_info.get('sy')
                fmt = pct_info.get('format', 50)
                fmt_label = _FORMAT_INFO.get(fmt, (f'unknown({fmt})', 16))[0]
                mip_names = pct_info.get('mipMaps', [])
                mip_entries = resolve_mip_pak_entries(pct_info)
                pct_vfs = pct_info.get('_vfs_path', linkpct_vfs or '')
                mip_index = build_mip_index(game_root) if game_root else {}

                pak_set = set()
                for _, mip_name in mip_entries:
                    pak, _ = find_mip_in_paks(mip_name, pct_vfs, game_root, mip_index)
                    if pak:
                        pak_set.add(pak.name)

                info_lines += [
                    "",
                    f"<b>Texture name:</b> {pct_info.get('texName', fname)}",
                    f"<b>Resolution:</b> {sx}×{sy} px",
                    f"<b>Format:</b> {fmt_label}",
                    f"<b>Mip levels:</b> {len(mip_names)}",
                ]
                if pak_set:
                    info_lines.append(f"<b>PCT data in:</b> {', '.join(sorted(pak_set))}")
                    can_replace = True
                else:
                    info_lines.append(
                        "<br><i>PCT mip files not found — cannot replace automatically.</i>")
            elif not game_root:
                info_lines.append("<br><i>Game root directory not configured.</i>")
            elif not linkpct_vfs:
                info_lines.append("<br><i>Could not parse linkPct field.</i>")
            else:
                info_lines.append("<br><i>Could not read .pct.resource descriptor.</i>")

            # Show dialog
            from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QDialogButtonBox
            dlg = QDialog(self)
            dlg.setWindowTitle("Texture Descriptor — Not an Image File")
            dlg.setMinimumWidth(500)
            lay = QVBoxLayout(dlg)

            lbl = QLabel('<br>'.join(info_lines))
            lbl.setWordWrap(True)
            lbl.setTextFormat(Qt.TextFormat.RichText)
            lay.addWidget(lbl)

            btns = QDialogButtonBox()
            replace_btn = None
            if can_replace:
                replace_btn = btns.addButton("Replace Texture Image…",
                                             QDialogButtonBox.ButtonRole.AcceptRole)
            btns.addButton(QDialogButtonBox.StandardButton.Close)
            btns.rejected.connect(dlg.reject)
            if replace_btn:
                replace_btn.clicked.connect(dlg.accept)
            lay.addWidget(btns)

            if dlg.exec() != QDialog.DialogCode.Accepted or not can_replace:
                return

            tex_name_display = pct_info.get('texName', fname) if pct_info else fname
            self._run_texture_replace(
                linkpct_vfs=linkpct_vfs,
                title=f"Replacement image for {tex_name_display}",
            )

        def _get_game_root(self):
            """Return the game's root directory (contains paks/) as a Path, or None."""
            from lib.texture_loader import get_game_root
            return get_game_root()

        def _close_pak_cache(self, pak_name):
            """Close any cached PAK handles so the file can be modified."""
            close_all_pak_handles()
            import lib.texture_loader as tl
            if pak_name == 'resources.pak':
                tl._resources_zip = None
                tl._cache.clear()
                tl._meta_cache.clear()
            elif 'default_other' in pak_name:
                tl._OTHER_PAK = None
                tl._cache.clear()
            elif 'default_pct_' in pak_name:
                m = re.search(r'default_pct_(\d+)', pak_name)
                if m:
                    zf = tl._open_pct.pop(int(m.group(1)), None)
                    if zf:
                        try:
                            zf.close()
                        except OSError:
                            pass
                tl._cache.clear()
                tl._meta_cache.clear()
            elif 'default.pak' in pak_name and 'other' not in pak_name:
                tl._DEFAULT_PAK = None
                tl._cache.clear()

        def _do_replace_in_pak(self, pak_name, fp_in_pak, replacement_path, display_name):
            """Core PAK replacement logic — backup, rebuild, swap. Returns True on success."""
            if not confirm_game_closed(self):
                return False
            self._stop_background_workers()
            self._close_pak_cache(pak_name)
            pak_path = self._get_pak_path(pak_name)
            if not pak_path:
                QMessageBox.warning(self, "Error", f"Cannot locate PAK: {pak_name}")
                return False
            bak = PAK_BACKUPS_DIR / f"{pak_name_to_backup_tag(pak_name)}@{_backup_ts()}.bak"
            made_bak = None
            before = None
            try:
                if isinstance(replacement_path, (bytes, bytearray)):
                    new_data = bytes(replacement_path)
                else:
                    new_data = Path(replacement_path).read_bytes()
                run_task(self, "Replace File", f"Backing up {pak_path.name}…",
                         copy_pak_backup, pak_path, bak)
                made_bak = bak
                st = pak_path.stat()
                before = (st.st_size, st.st_mtime_ns)
                run_task(self, "Replace File", f"Writing {display_name} into {pak_path.name}…",
                         _rebuild_and_drop_cache, pak_path, {fp_in_pak: new_data},
                         validate_sizes=fp_in_pak.endswith('.pct_mip'))
            except Exception as e:
                msg = str(e) if isinstance(e, PakRebuildError) else f"Failed: {e}"
                QMessageBox.critical(
                    self, "Error", msg + self._recover_pak_after_failure(pak_path, made_bak, before),
                )
                return False
            QMessageBox.information(self, "Done", f"Replaced {display_name}\nBackup: {bak}")
            return True

        def _get_pak_path(self, pak_name):
            return resolve_pak_path(pak_name)

        def _toggle_edit(self):
            if self.preview_text.isReadOnly():
                reply = QMessageBox.warning(
                    self, "Edit File",
                    "Editing game files directly can break your game!\n\n"
                    "A backup will be saved before any changes.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if reply != QMessageBox.StandardButton.Yes:
                    return
                self.preview_text.setReadOnly(False)
                self.edit_btn.setText("View")
                self.save_btn.show()
                self.edit_status.setText("Edit mode  —  backup will be created on save")
            else:
                self.preview_text.setReadOnly(True)
                self.edit_btn.setText("Edit")
                self.save_btn.hide()
                self.edit_status.setText("")

        def _save_file(self):
            if not hasattr(self, '_current_edit_data'):
                return
            pak_name, file_path, raw_original = self._current_edit_data[:3]
            encoding = (
                self._current_edit_data[3]
                if len(self._current_edit_data) > 3
                else "utf-8"
            )
            pak_path = resolve_pak_path(pak_name)
            if not pak_path:
                QMessageBox.warning(self, "Error", f"Cannot locate PAK: {pak_name}")
                return
            text = self.preview_text.toPlainText()
            try:
                # Keeps CRLF line endings and the UTF-16 BOM of the original file.
                new_data = encode_text_bytes(text, encoding, raw_original)
            except UnicodeEncodeError as e:
                QMessageBox.critical(self, "Error", f"Cannot encode as {encoding}:\n{e}")
                return
            if new_data == raw_original:
                QMessageBox.information(
                    self, "No changes",
                    "No changes — the file is identical to the version in the PAK.\n"
                    "Nothing was written.",
                )
                return
            reply = QMessageBox.warning(
                self, "Confirm Save",
                f"Save edited file into the game PAK?\n\nPAK: {pak_name}\nFile: {file_path}\n\n"
                "A full PAK backup will be created first.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            if not confirm_game_closed(self):
                return
            self._stop_background_workers()
            self._close_pak_cache(pak_name)
            bak = PAK_BACKUPS_DIR / f"{pak_name_to_backup_tag(pak_name)}@{_backup_ts()}.bak"
            made_bak = None
            before = None
            try:
                run_task(self, "Save File", f"Backing up {pak_path.name}…",
                         copy_pak_backup, pak_path, bak)
                made_bak = bak
                st = pak_path.stat()
                before = (st.st_size, st.st_mtime_ns)
                run_task(self, "Save File", f"Writing {file_path.rsplit('/', 1)[-1]} into {pak_path.name}…",
                         _rebuild_and_drop_cache, pak_path, {file_path: new_data},
                         validate_sizes=False)
            except Exception as e:
                msg = str(e) if isinstance(e, PakRebuildError) else f"Failed: {e}"
                QMessageBox.critical(
                    self, "Error", msg + self._recover_pak_after_failure(pak_path, made_bak, before),
                )
                return
            self._current_view_raw = new_data
            self._current_edit_data = (pak_name, file_path, new_data, encoding)
            QMessageBox.information(
                self, "Saved",
                f"Updated {file_path} in {pak_name}\n\nBackup: {bak.name}",
            )
            self._toggle_edit()
            self.edit_status.setText("Saved  —  read-only")

        def _export_current(self):
            if not hasattr(self, '_current_view_path'):
                return
            name = self._current_view_path.split('/')[-1]
            folder = QFileDialog.getExistingDirectory(self, f"Export  {name}  to...")
            if not folder:
                return
            if self.preview_stack.currentIndex() == 0:
                pm = self.preview_label.pixmap()
                if pm and not pm.isNull():
                    pm.save(str(safe_join(folder, f"{name}.png")))
                    QMessageBox.information(self, "Exported", f"Saved  {name}.png")
                    return
            if hasattr(self, '_current_view_raw'):
                safe_join(folder, name).write_bytes(self._current_view_raw)
                sz = len(self._current_view_raw)
                QMessageBox.information(self, "Exported", f"Saved  {name}  ({sz:,} bytes)")
                return
            QMessageBox.information(self, "Error", f"Cannot export  {name}")

        def _export_single(self, path, name):
            folder = QFileDialog.getExistingDirectory(self, f"Export  {name}  to...")
            if not folder:
                return
            if path.endswith('.bsvg') or path.startswith('svg/'):
                result = get_texture_svg(path)
                if result:
                    svg, svg_name = result
                    with open(safe_join(folder, svg_name), 'w', encoding='utf-8') as f:
                        f.write(svg)
                    QMessageBox.information(self, "Exported", f"Saved  {svg_name}")
                else:
                    QMessageBox.warning(self, "Error", "Cannot decode BSVG")
                return
            if path.endswith('.ttf') or path.endswith('.otf'):
                data = get_font_bytes(path)
                if data:
                    fname = path.split('/')[-1]
                    with open(safe_join(folder, fname), 'wb') as f:
                        f.write(data)
                    QMessageBox.information(self, "Exported", f"Saved  {fname}")
                else:
                    QMessageBox.warning(self, "Error", "Cannot read font")
                return
            pm = get_texture_pixmap(path)
            if pm:
                pm.save(str(safe_join(folder, f"{name}.png")))
                QMessageBox.information(self, "Exported", f"Saved  {name}.png")
            else:
                QMessageBox.warning(self, "Error", "Cannot decode texture")

        def export_selected(self):
            if self._view_mode == 'sounds':
                items = self.sound_tree.selectedItems()
                if not items:
                    self.statusBar().showMessage("No audio selected")
                    return
                folder = QFileDialog.getExistingDirectory(self, "Export selected audio to...")
                if not folder: return
                failed: list[str] = []
                for it in items:
                    d = it.data(0, Qt.ItemDataRole.UserRole)
                    if not d: continue
                    pak_name, fp, ext = d
                    if ext == '.wem':
                        # .wem is inside a .zip
                        zip_fp = fp.rsplit('/', 1)[0]
                        wem_name = fp.rsplit('/', 1)[-1]
                        raw_zip = read_file(pak_name, zip_fp)
                        if raw_zip:
                            try:
                                with zipfile.ZipFile(BytesIO(raw_zip)) as z:
                                    wem_data = z.read(wem_name)
                            except (KeyError, zipfile.BadZipFile) as e:
                                failed.append(f"{wem_name}: {e}")
                                continue
                            safe_join(folder, wem_name).write_bytes(wem_data)
                        else:
                            failed.append(f"{wem_name}: cannot read {zip_fp}")
                    else:
                        raw = read_file(pak_name, fp)
                        if raw:
                            safe_join(folder, fp.split('/')[-1]).write_bytes(raw)
                        else:
                            failed.append(f"{fp.split('/')[-1]}: cannot read")
                self.statusBar().showMessage(
                    f"Exported {len(items) - len(failed)} file(s)"
                    + (f", {len(failed)} failed" if failed else "")
                )
                if failed:
                    QMessageBox.warning(
                        self, "Export",
                        "Some files could not be exported:\n" + "\n".join(failed[:20]),
                    )
                return
            # Textures/Files mode: use grid
            paths = self.grid.get_selected_paths()
            if not paths:
                self.statusBar().showMessage("No items selected")
                return
            folder = QFileDialog.getExistingDirectory(self, "Export selected textures to...")
            if not folder:
                return
            self._do_export(paths, Path(folder))

        def export_all(self):
            if not self.index:
                self.statusBar().showMessage("No textures loaded")
                return
            folder = QFileDialog.getExistingDirectory(self, "Export all textures to...")
            if not folder:
                return
            base_path = Path(folder)
            jobs = []
            for cat_name, items in self.index.items():
                sub = base_path / safe_file_name(cat_name.replace('package_', '').replace('_', ' '), 'misc')
                jobs.extend((path, sub) for _, path in items)
            self._run_export(jobs, "Export all textures")

        def _do_export(self, paths, folder):
            self._run_export([(path, Path(folder)) for path in paths], "Export textures")

        def _run_export(self, jobs, title):
            """Decode and write textures on a worker thread (progress + Cancel dialog)."""
            if not jobs:
                return
            ok, fail, canceled = run_task(
                self, title, f"Exporting {len(jobs):,} item(s)…", _export_textures, jobs,
                progress_arg="report", cancel_arg="canceled",
            )
            msg = f"Exported {ok:,} textures"
            if fail:
                msg += f",  {fail} failed"
            if canceled:
                msg += "  (canceled)"
            self.statusBar().showMessage(msg)
