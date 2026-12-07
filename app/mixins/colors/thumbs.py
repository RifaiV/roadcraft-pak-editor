"""Colors-page thumbnails: queue, background decoding and pixmap cache.


Hooks each app provides:
    _colors_set_load_progress(percent, status), _colors_hide_load_progress()
    _colors_show_summary(text), _colors_set_status(text)
    _colors_thumb_target_size(label, max_w, max_h) -> (w, h)   (cards.py)
    _COLORS_THUMB_START_DELAY_MS                               (app_hooks.py)
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QLabel

from lib.texture_loader import close_all_pak_handles, pil_to_pixmap
from app.theme import _THUMB_PLACEHOLDER_STYLE
from app.thumb_worker import _ColorsThumbWorker, _colors_thumb_cache_key


class ColorsThumbsMixin:
            def _invalidate_colors_cache(self) -> None:
                self._colors_pak_mtime = None
                self._colors_pages_ready = False
                self._company_logos_cache_key = None
                self._company_logos_cache = ([], [])
                self._colors_pixmap_cache.clear()
                self._cancel_colors_build()
                self._stop_color_thumb_worker()
                if hasattr(self, "_colors_thumb_queue"):
                    self._colors_thumb_queue.clear()

            def _cancel_colors_build(self) -> None:
                if hasattr(self, "_colors_build_timer"):
                    self._colors_build_timer.stop()
                self._colors_building = False
                self._colors_build_plan = None

            def _livery_thumb_path(self, icon_key: str) -> str:
                return f"textures/ui/packages/package_ui_customization/{icon_key}"

            def _colors_thumb_label(self, max_w: int, max_h: int) -> QLabel:
                lbl = QLabel()
                lbl.setFixedSize(max_w, max_h)
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet(_THUMB_PLACEHOLDER_STYLE.format(w=max_w, h=max_h))
                return lbl

            def _thumb_cache_key(self, kind: str, payload) -> str:
                return _colors_thumb_cache_key(kind, payload)

            def _apply_cached_thumb(self, lbl: QLabel, cache_key: str) -> bool:
                pm = self._colors_pixmap_cache.get(cache_key)
                if pm and not pm.isNull():
                    lbl.setPixmap(pm)
                    return True
                return False

            def _queue_color_thumb(self, kind: str, label: QLabel, payload) -> None:
                cache_key = self._thumb_cache_key(kind, payload)
                if self._apply_cached_thumb(label, cache_key):
                    return
                self._colors_thumb_queue.append((kind, label, payload, cache_key))

            def _stop_color_thumb_worker(self) -> None:
                """Stop thumbnail decoding and block until the thread has finished (safe before PAK writes)."""
                # New generation: queued signals / delayed starts from older workers are ignored.
                self._colors_thumb_gen = getattr(self, "_colors_thumb_gen", 0) + 1
                queue = getattr(self, "_colors_thumb_queue", None)
                if queue:
                    queue.clear()
                worker = getattr(self, "_color_thumb_worker", None)
                self._color_thumb_worker = None
                alive = getattr(self, "_colors_thumb_workers", None)
                workers = list(alive) if alive else []
                if worker is not None and worker not in workers:
                    workers.append(worker)
                for w in workers:
                    try:
                        if w.isRunning():
                            w.requestInterruption()
                            w.wait()
                    except RuntimeError:
                        if alive is not None:
                            alive.discard(w)
                if not getattr(self, "_colors_building", False):
                    self._colors_hide_load_progress()

            def _colors_quiesce_pak_readers(self) -> None:
                """Stop background PAK readers and close cached handles before a PAK write/restore."""
                stop_all = getattr(self, "_stop_background_workers", None)
                if callable(stop_all):
                    stop_all()
                else:
                    self._stop_color_thumb_worker()
                close_all_pak_handles()

            def _apply_color_thumb_batch(self, rows: list, gen=None) -> None:
                if gen is not None and gen != getattr(self, "_colors_thumb_gen", 0):
                    return
                if not rows:
                    return
                scroll = self._colors_scroll_inner
                scroll.setUpdatesEnabled(False)
                applied = 0
                for job, pil, max_w, max_h in rows:
                    if len(job) == 4:
                        _kind, lbl, _payload, cache_key = job
                    else:
                        _kind, lbl, _payload = job
                        cache_key = _colors_thumb_cache_key(_kind, _payload)
                    try:
                        if lbl is None or lbl.parent() is None:
                            continue
                    except RuntimeError:
                        continue
                    pm = pil_to_pixmap(pil)
                    if not pm or pm.isNull():
                        continue
                    box_w, box_h = self._colors_thumb_target_size(lbl, max_w, max_h)
                    pm = pm.scaled(
                        box_w, box_h, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    self._colors_pixmap_cache[cache_key] = pm
                    lbl.setPixmap(pm)
                    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    applied += 1
                scroll.setUpdatesEnabled(True)
                if applied:
                    self._thumb_loaded_count = getattr(self, "_thumb_loaded_count", 0) + applied
                    total = getattr(self, "_thumb_total", 0)
                    if total:
                        pct = 55 + int(self._thumb_loaded_count * 45 / total)
                        self._colors_set_load_progress(
                            pct,
                            f"Loading previews… {self._thumb_loaded_count}/{total}",
                        )

            def _start_color_thumb_loader(self) -> None:
                if not self._colors_thumb_queue:
                    return
                game = self._get_game_root()
                if not game:
                    self._colors_thumb_queue.clear()
                    return
                jobs = list(self._colors_thumb_queue)
                self._stop_color_thumb_worker()  # also clears the queue and bumps the generation
                n = len(jobs)
                if not n:
                    return
                gen = self._colors_thumb_gen
                self._thumb_loaded_count = 0
                self._thumb_total = n
                self._colors_set_load_progress(55, f"Loading previews… 0/{n}")
                # The app may wait a little so the card layout paints before textures decode.
                QTimer.singleShot(
                    self._COLORS_THUMB_START_DELAY_MS,
                    lambda: self._run_color_thumb_worker(jobs, game, n, gen),
                )

            def _run_color_thumb_worker(self, jobs: list, game, total: int, gen=None) -> None:
                if gen is not None and gen != getattr(self, "_colors_thumb_gen", 0):
                    return  # stopped/superseded before the delayed start fired
                if getattr(self, "_color_thumb_worker", None):
                    return
                from app.tasks import is_task_running

                if is_task_running():
                    # A PAK is being rewritten on a worker thread: start once it is done.
                    QTimer.singleShot(
                        400, lambda: self._run_color_thumb_worker(jobs, game, total, gen)
                    )
                    return
                if getattr(self, "_replacing", False):
                    self._colors_hide_load_progress()
                    return  # never read PAKs while a texture replace is writing them
                self._colors_thumb_gen = getattr(self, "_colors_thumb_gen", 0) + 1
                gen = self._colors_thumb_gen
                worker = _ColorsThumbWorker(jobs, game, self._livery_thumb_path, parent=self)
                worker.thumb_batch_ready.connect(
                    lambda rows, g=gen: self._apply_color_thumb_batch(rows, g)
                )
                worker.finished.connect(
                    lambda w=worker, g=gen: self._on_color_thumbs_done(total, g, w)
                )
                worker.finished.connect(worker.deleteLater)
                if not hasattr(self, "_colors_thumb_workers"):
                    self._colors_thumb_workers = set()
                self._colors_thumb_workers.add(worker)
                self._color_thumb_worker = worker
                worker.start()

            def _on_color_thumbs_done(self, total: int, gen=None, worker=None) -> None:
                alive = getattr(self, "_colors_thumb_workers", None)
                if alive is not None and worker is not None:
                    alive.discard(worker)
                if gen is not None and gen != getattr(self, "_colors_thumb_gen", 0):
                    return  # stale worker — don't touch the newer build's progress/status
                self._color_thumb_worker = None
                self._colors_hide_load_progress()
                self.statusBar().showMessage("Ready")
                if total and getattr(self, "_colors_build_plan", None) is None:
                    unsaved = len(getattr(self, "_colors_modified", {}) or {})
                    if unsaved:
                        self._colors_report_unsaved()
                    elif hasattr(self, "_colors_entries"):
                        solid = sum(
                            1 for e in self._colors_entries.values()
                            if not e["is_livery"] and not e["is_logo"]
                        )
                        liveries = sum(1 for e in self._colors_entries.values() if e["is_livery"])
                        logo_e = sum(1 for e in self._colors_entries.values() if e["is_logo"])
                        self._colors_show_summary(
                            f"{solid} solid · {liveries} liveries · {logo_e} logo colors"
                        )
