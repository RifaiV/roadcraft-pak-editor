"""Pak Editor: colour, livery and logo cards (stretching cards). App-specific."""
from app.mixins.colors._imports import *  # noqa: F403


class ColorsCardsMixin:
            @staticmethod
            def _colors_swatch_style(r: int, g: int, b: int) -> str:
                """Swatch on a solid colour card; also applied after an edit."""
                return (
                    f"QFrame {{ background: rgb({r},{g},{b}); border-radius: 8px;"
                    " border: 1px solid rgba(255, 255, 255, 0.12); }"
                )

            @staticmethod
            def _colors_layer_swatch_style(r: int, g: int, b: int) -> str:
                """One of the three tint stripes on a livery card; also applied after an edit."""
                return (
                    f"QFrame {{ background: rgb({r},{g},{b}); border-radius: 4px;"
                    " border: 1px solid rgba(255, 255, 255, 0.10); }"
                )

            @staticmethod
            def _colors_thumb_target_size(lbl, max_w: int, max_h: int) -> tuple[int, int]:
                """Thumbnails are scaled to the COLOR_THUMB_SIZES box."""
                return max_w, max_h

            def _make_layer_swatches(self, layers: list[tuple[int, int, int]], object_prefix: str) -> QWidget:
                """Three tint stripes — liveries use layer0/1/2 as separate static default colors."""
                row = QWidget()
                row.setStyleSheet("background: transparent; border: none;")
                hlo = QHBoxLayout(row)
                hlo.setContentsMargins(0, 0, 0, 0)
                hlo.setSpacing(3)
                for i, (r, g, b) in enumerate(layers[:3]):
                    sw = QFrame()
                    sw.setFixedHeight(14)
                    sw.setObjectName(f"{object_prefix}_layer{i}")
                    sw.setStyleSheet(self._colors_layer_swatch_style(r, g, b))
                    hlo.addWidget(sw, 1)
                return row

            def _make_livery_card(self, key: str, entry: dict) -> QWidget:
                """Livery = texture pattern + up to 3 static default tint colors (layer0/1/2)."""
                spec = _COLORS_GRID["livery"]
                card = QWidget()
                card.setObjectName("liveryCard")
                card.setFixedSize(spec["w"], spec["h"])
                card.setStyleSheet(
                    f"QWidget#liveryCard {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; }}"
                    f"QWidget#liveryCard:hover {{ border-color: {ACCENT_C}; background: #202329; }}"
                )
                clo = QVBoxLayout(card)
                clo.setContentsMargins(9, 9, 9, 9)
                clo.setSpacing(6)

                preview = QFrame()
                preview.setFixedHeight(94)
                preview.setStyleSheet(
                    f"QFrame {{ background: #101114; border-radius: 7px; border: 1px solid {BORDER}; }}"
                )
                plo = QVBoxLayout(preview)
                plo.setContentsMargins(4, 4, 4, 4)
                icon = entry.get("icon", "")
                thumb_lbl = QLabel()
                thumb_lbl.setMinimumHeight(84)
                thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                thumb_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                if not icon:
                    thumb_lbl.setStyleSheet(
                        _THUMB_PLACEHOLDER_STYLE.format(w=180, h=84)
                        + f" color: {TEXT2}; font-size: 10px;"
                    )
                    thumb_lbl.setText("No preview")
                else:
                    thumb_lbl.setStyleSheet(_THUMB_PLACEHOLDER_STYLE.format(w=180, h=84))
                    self._queue_color_thumb("livery", thumb_lbl, icon)
                plo.addWidget(thumb_lbl)
                clo.addWidget(preview)

                layers = entry.get("layers") or [(entry["r"], entry["g"], entry["b"])] * 3
                clo.addWidget(self._make_layer_swatches(layers, f"livery_{key}"))

                display = icon.replace("ui_customization_", "").replace("_", " ") if icon else key
                lbl = QLabel(display)
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet(
                    f"color: {TEXT}; font-size: 11px; font-weight: 600; border: none; background: transparent;"
                )
                lbl.setWordWrap(True)
                clo.addWidget(lbl)

                finish = _paint_finish_label(entry.get("material", "default_cc"))
                sub = QLabel(f"{finish} · 3 tints")
                sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
                sub.setStyleSheet(f"color: {TEXT2}; font-size: 9px; border: none; background: transparent;")
                clo.addWidget(sub)

                btn_row = QWidget()
                btn_row.setStyleSheet("background: transparent; border: none;")
                bro = QHBoxLayout(btn_row)
                bro.setContentsMargins(0, 0, 0, 0)
                bro.setSpacing(6)

                tint_btn = _small_edit_btn("Tints")
                tint_btn.clicked.connect(lambda _, k=key, en=entry: self._open_livery_tint_editor(k, en))
                img_btn = _small_edit_btn("Image", style="primary")
                img_btn.clicked.connect(lambda _, k=key, en=entry: self._change_livery_style(k, en))
                bro.addWidget(tint_btn)
                bro.addWidget(img_btn)
                clo.addWidget(btn_row)

                parts_btn = _small_edit_btn("UV Kit", style="accent-outline")
                parts_btn.setToolTip("Pick a truck → export all UV sheets together → paint → import kit back")
                parts_btn.clicked.connect(lambda _, k=key, en=entry: self._open_livery_parts_editor(k, en))
                clo.addWidget(parts_btn)
                return card

            def _make_color_card(self, key: str, entry: dict) -> QWidget:
                spec = _COLORS_GRID["color"]
                card = QWidget()
                card.setObjectName("colorCard")
                card.setFixedSize(spec["w"], spec["h"])
                card.setCursor(Qt.CursorShape.PointingHandCursor)
                r, g, b = entry["r"], entry["g"], entry["b"]
                hex_code = f"#{r:02X}{g:02X}{b:02X}"
                card.setToolTip(f"{key}  ({hex_code} · RGB {r},{g},{b})")
                card.setStyleSheet(
                    f"QWidget#colorCard {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; }}"
                    f"QWidget#colorCard:hover {{ border-color: {ACCENT_C}; background: #202329; }}"
                )
                clo = QVBoxLayout(card)
                clo.setContentsMargins(8, 8, 8, 8)
                clo.setSpacing(4)

                swatch = QFrame()
                swatch.setFixedHeight(66)
                swatch.setObjectName(f"swatch_{key}")
                swatch.setStyleSheet(self._colors_swatch_style(r, g, b))
                clo.addWidget(swatch)

                display = key.replace("customization_material_", "").replace("logo_", "").replace("_", " ").strip()
                lbl = QLabel(display)
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet(
                    f"color: {TEXT}; font-size: 10px; font-weight: 600;"
                    " border: none; background: transparent;"
                )
                lbl.setWordWrap(True)
                clo.addWidget(lbl)

                finish = _paint_finish_label(entry.get("material", "default_cc"))
                kind = hex_code if entry.get("is_logo") else f"{hex_code} · {finish.split()[0]}"
                sub = QLabel(kind)
                sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
                sub.setStyleSheet(f"color: {TEXT2}; font-size: 9px; border: none; background: transparent;")
                clo.addWidget(sub)

                card.mousePressEvent = lambda e, k=key, en=entry: self._open_color_editor(k, en)
                return card

            def _make_logo_card(self, item: dict) -> QWidget:
                is_custom = bool(item.get("custom"))
                spec = _COLORS_GRID["logo"]
                card = QWidget()
                card.setFixedSize(spec["w"], spec["h"])
                card.setObjectName("logoCard")
                border = "#444852" if is_custom else BORDER
                card.setStyleSheet(
                    f"QWidget#logoCard {{ background: {CARD}; border: 1px solid {border};"
                    " border-radius: 10px; }"
                    f"QWidget#logoCard:hover {{ border-color: {ACCENT_C}; background: #202329; }}"
                )
                clo = QVBoxLayout(card)
                clo.setContentsMargins(8, 8, 8, 8)
                clo.setSpacing(5)

                preview = QFrame()
                preview.setObjectName("logoThumb")
                preview.setFixedHeight(96)
                preview.setStyleSheet(
                    f"QFrame#logoThumb {{ background: #101114; border-radius: 7px;"
                    f" border: 1px solid {BORDER}; }}"
                )
                plo = QVBoxLayout(preview)
                plo.setContentsMargins(5, 5, 5, 5)
                thumb_lbl = QLabel()
                thumb_lbl.setMinimumHeight(84)
                thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                thumb_lbl.setStyleSheet(_THUMB_PLACEHOLDER_STYLE.format(w=108, h=84))
                thumb_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                self._queue_color_thumb("logo", thumb_lbl, item)
                plo.addWidget(thumb_lbl)
                clo.addWidget(preview)

                label_text = item.get("label", item.get("texture", ""))
                lbl = QLabel(label_text)
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet(
                    f"color: {TEXT}; font-size: 10px; font-weight: 600;"
                    " border: none; background: transparent;"
                )
                lbl.setWordWrap(True)
                clo.addWidget(lbl)

                if is_custom:
                    badge = QLabel("Custom")
                    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    badge.setStyleSheet(
                        f"color: {ACCENT_C}; font-size: 9px; font-weight: 700;"
                        " border: none; background: transparent;"
                    )
                    clo.addWidget(badge)

                btn = _small_edit_btn("Replace", style="primary")
                btn.clicked.connect(lambda _, it=item: self._change_company_logo(it))
                clo.addWidget(btn)
                return card
