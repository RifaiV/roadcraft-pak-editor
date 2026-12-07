"""Pak Editor: Colors page shell (header with Save / Restore), grid layout and reflow. App-specific.

The shared build.py / thumbs.py do the building and thumbnail loading through the hooks below.
"""
from app.mixins.colors._imports import *  # noqa: F403
from app.widgets import FlowLayout


class ColorsPageMixin:
            def _build_colors_page(self):
                page = QWidget()
                page.setStyleSheet(f"background: {BG};")
                lo = QVBoxLayout(page)
                lo.setContentsMargins(0, 0, 0, 0)
                lo.setSpacing(0)

                hdr = QFrame()
                hdr.setObjectName("colorsHdr")
                hdr.setFixedHeight(64)
                hdr.setStyleSheet(
                    f"QFrame#colorsHdr {{ background: {PANEL}; border-bottom: 2px solid {_rgba(240, 184, 0, 85)}; }}"
                )
                hb = QHBoxLayout(hdr)
                hb.setContentsMargins(28, 0, 24, 0)
                hb.setSpacing(16)

                title_col = QVBoxLayout()
                title_col.setSpacing(2)
                title_col.setContentsMargins(0, 0, 0, 0)
                title_lbl = QLabel("Paint & Livery Studio")
                title_lbl.setStyleSheet(
                    f"color: {TEXT}; font-size: 16px; font-weight: 700; border: none; background: transparent;"
                )
                self._colors_status = QLabel()
                self._colors_status.setStyleSheet(
                    f"color: {TEXT2}; font-size: 11px; border: none; background: transparent;"
                )
                title_col.addWidget(title_lbl)
                title_col.addWidget(self._colors_status)
                hb.addLayout(title_col)

                self._colors_progress = QProgressBar()
                self._colors_progress.setFixedWidth(140)
                self._colors_progress.setFixedHeight(5)
                self._colors_progress.setRange(0, 100)
                self._colors_progress.setTextVisible(False)
                self._colors_progress.setVisible(False)
                self._colors_progress.setStyleSheet(
                    f"QProgressBar {{ border: none; border-radius: 3px; background: #1a1a1a; }}"
                    f"QProgressBar::chunk {{ background: {ACCENT_C}; border-radius: 3px; }}"
                )
                hb.addWidget(self._colors_progress)
                hb.addStretch()

                save_btn = _action_btn("Save Changes", _icon_save(13, "#0A0A0A"), primary=True)
                save_btn.setFixedHeight(36)
                save_btn.clicked.connect(self._save_colors)
                hb.addWidget(save_btn)

                restore_btn = _action_btn("Restore Backup", _icon_restore(13, TEXT2))
                restore_btn.setFixedHeight(36)
                restore_btn.clicked.connect(self._restore_colors_backup)
                hb.addWidget(restore_btn)

                lo.addWidget(hdr)

                # Instant Section Filter Pills + Search Bar (zero lag switching)
                filter_bar = QFrame()
                filter_bar.setObjectName("colorsFilterBar")
                filter_bar.setFixedHeight(48)
                filter_bar.setStyleSheet(
                    f"QFrame#colorsFilterBar {{ background: #111214; border-bottom: 1px solid {BORDER}; }}"
                )
                fb = QHBoxLayout(filter_bar)
                fb.setContentsMargins(28, 0, 24, 0)
                fb.setSpacing(6)

                _pill_css = (
                    f"QPushButton {{ background: transparent; color: {TEXT2}; border: 1px solid transparent;"
                    " border-radius: 6px; padding: 5px 12px; font-size: 11px; font-weight: 600; }"
                    f"QPushButton:hover {{ background: {_rgba(255, 255, 255, 8)}; color: #F0F0F0; }}"
                    f"QPushButton:checked {{ background: {_rgba(240, 184, 0, 20)}; color: {ACCENT_C};"
                    f" border: 1px solid {_rgba(240, 184, 0, 95)}; font-weight: 700; }}"
                )
                self._colors_filter_key = "all"
                self._colors_filter_btns: dict[str, QPushButton] = {}
                for fkey, flabel in (
                    ("all", "All"),
                    ("paint", "Solid Paint"),
                    ("livery", "Liveries"),
                    ("logo_tint", "Logo Tints"),
                    ("logo_icon", "Logo Icons"),
                    ("logo_bg", "Backgrounds"),
                ):
                    pbtn = QPushButton(flabel)
                    pbtn.setCheckable(True)
                    pbtn.setChecked(fkey == "all")
                    pbtn.setCursor(Qt.CursorShape.PointingHandCursor)
                    pbtn.setStyleSheet(_pill_css)
                    pbtn.clicked.connect(lambda _c, k=fkey: self._set_colors_section_filter(k))
                    fb.addWidget(pbtn)
                    self._colors_filter_btns[fkey] = pbtn

                fb.addStretch(1)
                self._colors_search_edit = QLineEdit()
                self._colors_search_edit.setPlaceholderText("Filter paints, liveries, logos…")
                self._colors_search_edit.setClearButtonEnabled(True)
                self._colors_search_edit.setFixedWidth(230)
                self._colors_search_edit.setFixedHeight(30)
                self._colors_search_edit.setStyleSheet(
                    f"QLineEdit {{ background: #17181B; color: {TEXT}; border: 1px solid {BORDER};"
                    " border-radius: 6px; padding: 3px 10px; font-size: 11px; }"
                    f"QLineEdit:focus {{ border-color: {ACCENT_C}; }}"
                )
                self._colors_search_edit.textChanged.connect(lambda _t: self._apply_colors_filter())
                fb.addWidget(self._colors_search_edit)
                lo.addWidget(filter_bar)

                scroll = QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                scroll.setStyleSheet(
                    f"QScrollArea {{ background: {BG}; border: none; }}" + StyleManager.SCROLLBAR_STYLE
                )
                lo.addWidget(scroll)

                inner = QWidget()
                inner.setStyleSheet(f"background: {BG};")
                inner_lo = QVBoxLayout(inner)
                inner_lo.setContentsMargins(28, 24, 28, 32)
                inner_lo.setSpacing(24)
                scroll.setWidget(inner)

                self._colors_scroll = scroll
                self._colors_active_cols: dict[str, int] = {}
                self._colors_reflow_timer = QTimer(self)
                self._colors_reflow_timer.setSingleShot(True)
                self._colors_reflow_timer.setInterval(250)
                self._colors_reflow_timer.timeout.connect(self._maybe_reflow_colors)

                class _ColorsResizeFilter(QObject):
                    def __init__(self, mw):
                        super().__init__(mw)
                        self._mw = mw

                    def eventFilter(self, obj, event):
                        if event.type() == QEvent.Type.Resize:
                            self._mw._schedule_colors_reflow()
                        return False

                self._colors_resize_filter = _ColorsResizeFilter(self)
                scroll.viewport().installEventFilter(self._colors_resize_filter)
                self._colors_inner_lo = inner_lo
                self._colors_scroll_inner = inner
                self._colors_pak_mtime = None
                self._colors_thumb_queue: list = []
                self._colors_pixmap_cache: dict[str, QPixmap] = {}
                self._color_thumb_worker = None
                self._colors_thumb_workers: set = set()
                self._colors_thumb_gen = 0
                self._colors_build_timer = QTimer(self)
                self._colors_build_timer.setInterval(4)
                self._colors_build_timer.timeout.connect(self._colors_build_step)
                self._colors_build_plan = None
                self._colors_building = False
                self._company_logos_cache_key = None
                self._company_logos_cache = ([], [])
                self._vehicle_sound_index = None
                return page

            def _set_colors_section_filter(self, key: str) -> None:
                self._colors_filter_key = key
                for k, btn in getattr(self, "_colors_filter_btns", {}).items():
                    btn.blockSignals(True)
                    btn.setChecked(k == key)
                    btn.blockSignals(False)
                self._apply_colors_filter()
                if hasattr(self, "_colors_scroll"):
                    self._colors_scroll.verticalScrollBar().setValue(0)

            def _apply_colors_filter(self) -> None:
                inner_lo = getattr(self, "_colors_inner_lo", None)
                if inner_lo is None:
                    return
                fkey = getattr(self, "_colors_filter_key", "all")
                query = (self._colors_search_edit.text().strip().lower()
                         if hasattr(self, "_colors_search_edit") else "")

                self._colors_scroll_inner.setUpdatesEnabled(False)
                try:
                    for i in range(inner_lo.count()):
                        w = inner_lo.itemAt(i).widget()
                        if w is None:
                            continue
                        sec_key = w.property("filter_key") or ""
                        if sec_key == "intro":
                            w.setVisible(fkey == "all" and not query)
                            continue

                        sec_ok = (fkey == "all") or (sec_key == fkey)
                        if not sec_ok:
                            w.setVisible(False)
                            continue

                        # Filter individual cards inside the section's FlowLayout / QGridLayout
                        grids = w.findChildren(FlowLayout) or w.findChildren(QGridLayout)
                        if grids:
                            any_visible = False
                            for grid in grids:
                                for gi in range(grid.count()):
                                    cw = grid.itemAt(gi).widget()
                                    if cw is None:
                                        continue
                                    if not query:
                                        cw.setVisible(True)
                                        any_visible = True
                                    else:
                                        card_text = " ".join(
                                            lbl.text().lower()
                                            for lbl in cw.findChildren(QLabel)
                                            if lbl.text()
                                        )
                                        tip = (cw.toolTip() or "").lower()
                                        match = (query in card_text) or (query in tip)
                                        cw.setVisible(match)
                                        if match:
                                            any_visible = True
                                grid.invalidate()
                            w.setVisible(any_visible or not query)
                            w.updateGeometry()
                        else:
                            w.setVisible(not query)
                finally:
                    self._colors_scroll_inner.setUpdatesEnabled(True)

            def _replace_colors_scroll_inner(self) -> QVBoxLayout:
                """Swap scroll content without deleting hundreds of widgets one-by-one."""
                old = self._colors_scroll_inner
                inner = QWidget()
                inner.setStyleSheet(f"background: {BG};")
                lo = QVBoxLayout(inner)
                lo.setContentsMargins(28, 24, 28, 32)
                lo.setSpacing(24)
                self._colors_scroll.takeWidget()
                self._colors_scroll.setWidget(inner)
                self._colors_scroll_inner = inner
                self._colors_inner_lo = lo
                if old:
                    old.deleteLater()
                return lo

            def _colors_set_load_progress(self, percent: int, status: str = "") -> None:
                if not hasattr(self, "_colors_progress"):
                    return
                self._colors_progress.setVisible(True)
                self._colors_progress.setValue(max(0, min(100, percent)))
                if status:
                    self._colors_status.setText(status)

            def _colors_hide_load_progress(self) -> None:
                if hasattr(self, "_colors_progress"):
                    self._colors_progress.setVisible(False)
                    self._colors_progress.setValue(0)

            def _colors_viewport_width(self) -> int:
                if not hasattr(self, "_colors_scroll"):
                    return 900
                return max(300, self._colors_scroll.viewport().width() - 96)

            def _colors_cols_for(self, kind: str) -> int:
                spec = _COLORS_GRID.get(kind, {"min_w": 128, "max_cols": 10})
                w = self._colors_viewport_width()
                return max(2, min(spec["max_cols"], (w + 10) // spec["min_w"]))

            def _schedule_colors_reflow(self) -> None:
                if hasattr(self, "_colors_reflow_timer"):
                    self._colors_reflow_timer.start()

            def _maybe_reflow_colors(self) -> None:
                # FlowLayout automatically wraps cards to the full viewport width on resize/maximize.
                inner = getattr(self, "_colors_scroll_inner", None)
                if inner is not None:
                    inner.updateGeometry()

            def _colors_intro_panel(self, title: str, hint: str = "") -> QWidget:
                panel = QFrame()
                panel.setStyleSheet(
                    f"QFrame {{ background: {PANEL}; border: 1px solid {BORDER};"
                    f" border-left: 3px solid {ACCENT_C}; border-radius: 12px; }}"
                )
                plo = QVBoxLayout(panel)
                plo.setContentsMargins(16, 14, 16, 14)
                plo.setSpacing(6)
                ttl = QLabel(title)
                ttl.setStyleSheet(
                    f"color: {TEXT}; font-size: 13px; font-weight: 700; border: none; background: transparent;"
                )
                plo.addWidget(ttl)
                body = QLabel(hint)
                body.setTextFormat(Qt.TextFormat.RichText)
                body.setWordWrap(True)
                body.setStyleSheet(
                    f"color: {TEXT2}; font-size: 11px; line-height: 1.4;"
                    " border: none; background: transparent;"
                )
                plo.addWidget(body)
                return panel

            def _colors_section_panel(self) -> tuple[QWidget, QVBoxLayout]:
                panel = QFrame()
                panel.setStyleSheet(
                    f"QFrame {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 14px; }}"
                )
                plo = QVBoxLayout(panel)
                plo.setContentsMargins(18, 16, 18, 18)
                plo.setSpacing(12)
                return panel, plo

            def _colors_add_tile(
                self, action: str, height: int, caption: str, tooltip: str,
            ) -> QWidget:
                w = _COLORS_GRID["color"]["w"]
                card = QWidget()
                card.setFixedSize(w, height)
                card.setCursor(Qt.CursorShape.PointingHandCursor)
                card.setToolTip(tooltip)
                card.setStyleSheet(
                    f"QWidget {{ background: #14161A; border: 1px dashed #3A3E47;"
                    " border-radius: 10px; }"
                    f"QWidget:hover {{ border-color: {ACCENT_C}; background: {_rgba(240, 184, 0, 14)}; }}"
                )
                clo = QVBoxLayout(card)
                clo.setContentsMargins(6, 6, 6, 6)
                clo.setAlignment(Qt.AlignmentFlag.AlignCenter)
                plus = QLabel("+")
                plus.setAlignment(Qt.AlignmentFlag.AlignCenter)
                plus.setStyleSheet(
                    f"color: {ACCENT_C}; font-size: 22px; font-weight: bold;"
                    " border: none; background: transparent;"
                )
                clo.addWidget(plus)
                cap = QLabel(caption)
                cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
                cap.setWordWrap(True)
                cap.setStyleSheet(
                    f"color: {TEXT2}; font-size: 9px; border: none; background: transparent;"
                )
                clo.addWidget(cap)
                card.mousePressEvent = lambda e, a=action: self._colors_run_add_action(a)
                return card

            def _colors_begin_grid(
                self, lo: QVBoxLayout, cols: int, kind: str = "color",
            ) -> tuple[QWidget, FlowLayout]:
                """Responsive full-width FlowLayout: automatically fills 100% width on resize/maximize."""
                gw = QWidget()
                gw.setStyleSheet("background: transparent;")
                grid = FlowLayout(gw, margin=0, spacing=10)
                lo.addWidget(gw)
                return gw, grid

            # ---- Layout hooks called by the shared build.py ----
            def _colors_page_is_built(self) -> bool:
                return self._colors_inner_lo.count() > 0

            def _colors_compute_columns(self) -> dict[str, int]:
                color_cols = self._colors_cols_for("color")
                logo_cols = self._colors_cols_for("logo")
                livery_cols = self._colors_cols_for("livery")
                self._colors_active_cols = {
                    "color": color_cols,
                    "logo": logo_cols,
                    "livery": livery_cols,
                }
                return self._colors_active_cols

            def _colors_page_defs(
                self, *, solid, liveries, logo_e, logo_icons, logo_bgs, cols,
            ) -> list[tuple[str, list[dict]]]:
                """All sections on one scrolling page."""
                color_cols = cols["color"]
                logo_cols = cols["logo"]
                livery_cols = cols["livery"]

                sections: list[dict] = [
                    {
                        "kind": "intro",
                        "filter_key": "intro",
                        "title": "Paint & logo colors",
                        "hint": (
                            "Edit RGB tints in <code>auto_materials_library.sso</code>. "
                            "Solid paints use standard gloss; liveries use separate finish shaders where "
                            "metallic and matte are most visible. Use <b>+</b> on a section to add entries."
                        ),
                        "items": [],
                        "cols": color_cols,
                    },
                    {
                        "kind": "color",
                        "filter_key": "paint",
                        "title": "Solid Paint Colors",
                        "items": solid,
                        "cols": color_cols,
                        "add_action": "solid_paint",
                        "add_tooltip": "Add solid truck paint color",
                        "add_tile": {"caption": "Add paint"},
                    },
                ]
                if liveries:
                    sections.append({
                        "kind": "livery",
                        "filter_key": "livery",
                        "title": "Liveries",
                        "hint": (
                            "Pattern image plus three default tint stripes (layer0/1/2). "
                            "Use <b>Tints</b> for colors, <b>Image</b> for the pattern, <b>UV Kit</b> for truck sheets."
                        ),
                        "items": liveries,
                        "cols": livery_cols,
                    })
                sections.extend([
                    {
                        "kind": "color",
                        "filter_key": "logo_tint",
                        "title": "Logo / Graffiti Colors",
                        "hint": (
                            "Tint colors for logo icon and background in your company profile — "
                            "not the logo image textures below."
                        ),
                        "items": logo_e,
                        "cols": color_cols,
                        "add_action": "logo_tint",
                        "add_tooltip": "Add logo / graffiti tint color",
                        "add_tile": {"caption": "Add tint"},
                    },
                    {
                        "kind": "intro",
                        "filter_key": "intro",
                        "title": "Company logos",
                        "hint": (
                            "Logo shapes and background frames (<code>pct/ui_logos_*.pct</code>). "
                            "Click <b>Replace</b> on a card to swap the texture. Pick tints in "
                            "<b>Logo / Graffiti Colors</b> above."
                        ),
                        "items": [],
                        "cols": logo_cols,
                    },
                    {
                        "kind": "logo",
                        "filter_key": "logo_icon",
                        "subtitle": "Logo icons",
                        "items": logo_icons,
                        "cols": logo_cols,
                    },
                    {
                        "kind": "logo",
                        "filter_key": "logo_bg",
                        "subtitle": "Logo backgrounds",
                        "items": logo_bgs,
                        "cols": logo_cols,
                    },
                ])
                return [("main", sections)]

            def _colors_prepare_pages(self, page_defs) -> tuple[list[dict], QLabel]:
                """Swap in an empty scroll page that shows "Loading truck colors…"."""
                self._colors_set_load_progress(5, "Building cards…")

                self._colors_scroll_inner.setUpdatesEnabled(False)
                lo = self._replace_colors_scroll_inner()
                loading = QLabel("Loading truck colors…")
                loading.setAlignment(Qt.AlignmentFlag.AlignCenter)
                loading.setStyleSheet(f"color: {TEXT2}; font-size: 12px; padding: 48px;")
                lo.addWidget(loading)

                return [{"sid": sid, "lo": lo, "sections": secs} for sid, secs in page_defs], loading

            def _colors_build_chunk(self, plan: dict) -> int:
                return 24

            def _colors_register_grid(self, entry: dict) -> None:
                """Nothing to remember: columns stretch, and a resize rebuilds the page."""

            def _colors_on_build_finished(self) -> None:
                self._apply_colors_filter()
                self._colors_scroll_inner.setUpdatesEnabled(True)
