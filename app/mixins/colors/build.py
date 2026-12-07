"""Colors page build: read the .sso, then add the cards a few at a time on a timer.

Layout hooks each app's page.py provides:
    _colors_compute_columns() -> {"color": n, "logo": n, "livery": n}
    _colors_page_defs(solid=, liveries=, logo_e=, logo_icons=, logo_bgs=, cols=)
        -> [(page_id, [section, ...]), ...]      (Paint: one tab per section; Pak: one page)
    _colors_prepare_pages(page_defs) -> (pages, loading_label)
    _colors_page_is_built() -> bool
    _colors_build_chunk(plan) -> int             cards added per timer tick
    _colors_intro_panel(title, hint), _colors_section_panel(), _colors_begin_grid(lo, cols, kind),
    _colors_add_tile(action, height, caption, tooltip)
    _colors_register_grid(entry), _colors_on_build_finished()
Status hooks: _colors_set_status(text), _colors_show_summary(text),
    _colors_set_load_progress(percent, status), _colors_hide_load_progress().
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from lib.texture_loader import close_all_pak_handles, get_game_root, set_game_dir
from app.constants import _COLORS_GRID
from app.theme import ACCENT_C, TEXT, TEXT2, _rgba


def _same_game_root(a, b) -> bool:
    """True if both game roots are set and resolve to the same folder."""
    if a is None or b is None:
        return False
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


class ColorsBuildMixin:
            def _colors_section_label(self, title: str) -> QLabel:
                lbl = QLabel(title)
                lbl.setStyleSheet(
                    f"color: {TEXT}; font-size: 13px; font-weight: 700;"
                    " border: none; background: transparent;"
                )
                return lbl

            def _colors_run_add_action(self, action: str) -> None:
                handlers = {
                    "solid_paint": lambda: self._add_new_color_dialog(False),
                    "logo_tint": lambda: self._add_new_color_dialog(True),
                }
                fn = handlers.get(action)
                if fn:
                    fn()

            def _colors_header_add_btn(self, action: str, tooltip: str) -> QPushButton:
                btn = QPushButton("Add")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setFixedHeight(28)
                btn.setToolTip(tooltip)
                btn.setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {ACCENT_C};"
                    f" border: 1px solid {ACCENT_C}; border-radius: 8px;"
                    " font-size: 10px; font-weight: 700; padding: 0 12px; }"
                    f"QPushButton:hover {{ background: {_rgba(240, 184, 0, 20)}; }}"
                )
                btn.clicked.connect(lambda: self._colors_run_add_action(action))
                return btn

            def _colors_section_header(
                self, title: str, *, add_action: str = "", add_tooltip: str = "",
            ) -> QWidget:
                row = QWidget()
                row.setStyleSheet("background: transparent; border: none;")
                h = QHBoxLayout(row)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(12)
                h.addWidget(self._colors_section_label(title), 1)
                if add_action:
                    h.addWidget(self._colors_header_add_btn(add_action, add_tooltip or "Add"))
                return row

            def _advance_colors_build_page(self, plan: dict) -> bool:
                """Move to the next page of the plan; return True when every page is built."""
                plan["page_idx"] += 1
                if plan["page_idx"] >= len(plan["pages"]):
                    return True  # _colors_finish_build adds the last page's stretch
                plan["lo"].addStretch()
                nxt = plan["pages"][plan["page_idx"]]
                plan["lo"] = nxt["lo"]
                plan["sections"] = nxt["sections"]
                plan["sec_idx"] = 0
                plan["item_idx"] = 0
                plan["grid"] = None
                plan["grid_count"] = 0
                plan.pop("section_lo", None)
                return False

            def _colors_build_step(self) -> None:
                plan = self._colors_build_plan
                if not plan:
                    self._colors_build_timer.stop()
                    self._colors_building = False
                    return

                lo = plan["lo"]
                built = 0
                chunk = self._colors_build_chunk(plan)

                while built < chunk and plan["sec_idx"] < len(plan["sections"]):
                    sec = plan["sections"][plan["sec_idx"]]
                    kind = sec["kind"]

                    if plan["item_idx"] == 0:
                        loading_lbl = plan.pop("loading_lbl", None)
                        if loading_lbl:
                            loading_lbl.deleteLater()
                        if kind == "intro":
                            if sec.get("title"):
                                intro_w = self._colors_intro_panel(sec["title"], sec.get("hint", ""))
                                if sec.get("filter_key"):
                                    intro_w.setProperty("filter_key", sec["filter_key"])
                                lo.addWidget(intro_w)
                        else:
                            panel, panel_lo = self._colors_section_panel()
                            if sec.get("filter_key"):
                                panel.setProperty("filter_key", sec["filter_key"])
                            lo.addWidget(panel)
                            plan["section_lo"] = panel_lo
                            header_title = sec.get("title") or sec.get("subtitle")
                            if header_title:
                                panel_lo.addWidget(self._colors_section_header(
                                    header_title,
                                    add_action=sec.get("add_action", ""),
                                    add_tooltip=sec.get("add_tooltip", ""),
                                ))
                            if sec.get("hint"):
                                hint = QLabel(sec["hint"])
                                hint.setTextFormat(Qt.TextFormat.RichText)
                                hint.setWordWrap(True)
                                hint.setStyleSheet(
                                    f"color: {TEXT2}; font-size: 11px; border: none; background: transparent;"
                                )
                                panel_lo.addWidget(hint)
                            if sec.get("subtitle") and sec.get("title"):
                                sub = QLabel(sec["subtitle"])
                                sub.setStyleSheet(
                                    f"color: {TEXT2}; font-size: 11px; font-weight: 600;"
                                    " border: none; background: transparent;"
                                )
                                panel_lo.addWidget(sub)
                            if kind in ("color", "livery", "logo"):
                                _, plan["grid"] = self._colors_begin_grid(panel_lo, sec["cols"], kind)
                                plan["grid_count"] = 0
                                plan["grid_entry"] = {
                                    "grid": plan["grid"],
                                    "widgets": [],
                                    "kind": kind,
                                }

                    items = sec.get("items") or []
                    while plan["item_idx"] < len(items) and built < chunk:
                        item = items[plan["item_idx"]]
                        idx = plan["grid_count"]
                        cols = sec["cols"]
                        if kind == "color":
                            key, entry = item
                            card = self._make_color_card(key, entry)
                            plan["grid"].addWidget(card, idx // cols, idx % cols)
                            plan["grid_entry"]["widgets"].append(card)
                        elif kind == "livery":
                            key, entry = item
                            card = self._make_livery_card(key, entry)
                            plan["grid"].addWidget(card, idx // cols, idx % cols)
                            plan["grid_entry"]["widgets"].append(card)
                        elif kind == "logo":
                            card = self._make_logo_card(item)
                            plan["grid"].addWidget(card, idx // cols, idx % cols)
                            plan["grid_entry"]["widgets"].append(card)
                        plan["item_idx"] += 1
                        plan["grid_count"] += 1
                        built += 1

                    if plan["item_idx"] >= len(items):
                        add_action = sec.get("add_action")
                        if plan.get("grid") and add_action:
                            tile = sec.get("add_tile") or {}
                            idx = plan["grid_count"]
                            cols = sec["cols"]
                            grid_spec = _COLORS_GRID.get(kind, {"h": tile.get("h", 104)})
                            tile = self._colors_add_tile(
                                add_action,
                                grid_spec.get("h", tile.get("h", 104)),
                                tile.get("caption", "Add"),
                                sec.get("add_tooltip", "Add"),
                            )
                            plan["grid"].addWidget(tile, idx // cols, idx % cols)
                            plan["grid_entry"]["widgets"].append(tile)
                        if plan.get("grid_entry"):
                            self._colors_register_grid(plan.pop("grid_entry"))
                        plan["sec_idx"] += 1
                        plan["item_idx"] = 0
                        plan["grid"] = None
                        plan.pop("section_lo", None)

                total = plan["total_items"]
                done = plan["done_items"] + built
                plan["done_items"] = done
                if total:
                    pct = 5 + int(done * 50 / total)
                    self._colors_set_load_progress(pct, f"Building cards… {min(99, int(done * 100 / total))}%")

                if plan["sec_idx"] >= len(plan["sections"]):
                    if self._advance_colors_build_page(plan):
                        self._colors_finish_build(plan)

            def _colors_finish_build(self, plan: dict) -> None:
                lo = plan["lo"]
                lo.addStretch()

                unsaved = len(self._colors_modified)
                meta = plan["meta"]
                self.statusBar().showMessage("Ready")
                if unsaved:
                    self._colors_report_unsaved()
                else:
                    logo_n = meta.get("logo_n", 0)
                    bg_n = meta.get("bg_n", 0)
                    extra = f" · {logo_n} logos" if logo_n else ""
                    if bg_n:
                        extra += f" · {bg_n} logo bgs"
                    self._colors_show_summary(
                        f"{meta['solid']} solid · {meta['liveries']} liveries · "
                        f"{meta['logo_e']} logo colors{extra}"
                    )

                self._colors_on_build_finished()
                self._colors_pages_ready = True
                self._colors_building = False
                self._colors_build_plan = None
                self._colors_build_timer.stop()
                if self._colors_thumb_queue:
                    self._start_color_thumb_loader()
                else:
                    self._colors_set_load_progress(100, "")
                    self._colors_hide_load_progress()

            def _reload_colors_page(self, force: bool = False, skip_pak_read: bool = False):
                import re, zipfile as _zf
                game = self._get_game_root()
                if not game:
                    self._colors_show_summary("")
                    self._colors_set_status("Set game folder first")
                    self._colors_hide_load_progress()
                    return
                pak = game / "paks/client/default/default_other.pak"
                if not pak.exists():
                    self._colors_show_summary("")
                    self._colors_set_status("default_other.pak not found")
                    self._colors_hide_load_progress()
                    return
                try:
                    pak_mtime = pak.stat().st_mtime
                except OSError:
                    pak_mtime = None

                if (
                    not force
                    and pak_mtime is not None
                    and getattr(self, "_colors_pak_mtime", None) == pak_mtime
                    and self._colors_page_is_built()
                    and not self._colors_building
                ):
                    return
                if self._colors_building and not force:
                    return

                self._cancel_colors_build()
                # Stop the thumbnail thread before the shared PAK handles/caches are reset.
                self._stop_color_thumb_worker()
                self._colors_thumb_queue.clear()
                if _same_game_root(game, get_game_root()):
                    # Same game: keep the texture caches, only reopen the PAKs so the
                    # current default_other.pak is read.
                    close_all_pak_handles()
                else:
                    set_game_dir(game)
                if not skip_pak_read or not getattr(self, "_colors_raw", None):
                    self._colors_set_load_progress(2, "Reading color data…")
                    self.statusBar().showMessage("Loading truck colors…")
                    try:
                        with _zf.ZipFile(pak) as z:
                            sso_bytes = z.read(
                                "ssl/autogen_designer_wizard/materials/auto_materials_library.sso"
                            )
                        try:
                            self._colors_raw = sso_bytes.decode("utf-8")
                            self._colors_raw_lossy = False
                        except UnicodeDecodeError:
                            # Shown read-only; _save_colors refuses to write it back.
                            self._colors_raw = sso_bytes.decode("utf-8", "replace")
                            self._colors_raw_lossy = True
                    except Exception as e:
                        self._colors_show_summary("")
                        self._colors_hide_load_progress()
                        self.statusBar().showMessage("Ready")
                        self._colors_set_status(f"Error: {e}")
                        return
                    self._colors_pak_mtime = pak_mtime

                if not hasattr(self, "_colors_modified"):
                    self._colors_modified: dict = {}

                self._colors_entries = self._parse_colors_sso(self._colors_raw)
                self._apply_pending_color_changes()

                solid = [(k, e) for k, e in self._colors_entries.items()
                         if not e["is_livery"] and not e["is_logo"]]
                logo_e = [(k, e) for k, e in self._colors_entries.items() if e["is_logo"]]
                liveries = [(k, e) for k, e in self._colors_entries.items() if e["is_livery"]]
                logo_icons, logo_bgs = self._load_company_logos(game)
                cols = self._colors_compute_columns()
                self._colors_pages_ready = False

                page_defs = self._colors_page_defs(
                    solid=solid,
                    liveries=liveries,
                    logo_e=logo_e,
                    logo_icons=logo_icons,
                    logo_bgs=logo_bgs,
                    cols=cols,
                )
                total_items = sum(
                    len(s.get("items") or [])
                    for _sid, secs in page_defs
                    for s in secs
                )
                pages, loading = self._colors_prepare_pages(page_defs)

                self._colors_building = True
                self._colors_build_plan = {
                    "pages": pages,
                    "page_idx": 0,
                    "lo": pages[0]["lo"],
                    "sections": pages[0]["sections"],
                    "sec_idx": 0,
                    "item_idx": 0,
                    "grid": None,
                    "grid_count": 0,
                    "done_items": 0,
                    "total_items": total_items,
                    "loading_lbl": loading,
                    "meta": {
                        "solid": len(solid),
                        "liveries": len(liveries),
                        "logo_e": len(logo_e),
                        "logo_n": len(logo_icons),
                        "bg_n": len(logo_bgs),
                    },
                }
                self._colors_build_timer.start()
