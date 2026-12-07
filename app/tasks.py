"""Run slow work (PAK rewrites, backups, restores, indexing, downloads) off the UI thread.

``run_task`` starts the work on a QThread and shows a modal progress dialog while the
UI thread keeps painting. The call returns the work's result (or re-raises its
exception) on the UI thread, so callers keep their simple synchronous flow:

    run_task(self, "Saving", "Writing default_other.pak…", rebuild_pak, pak, repl)

The work function must not touch widgets.

* ``progress_arg="progress_cb"`` passes a thread-safe ``report(message, current=0, total=0)``
  callable as that keyword argument. With ``total > 0`` the dialog shows a progress bar.
* ``cancel_arg="cancel_cb"`` adds a Cancel button and passes a callable returning True
  once the user asked to cancel; the work decides when it is safe to stop.

While a task runs, ``is_task_running()`` is True. Background PAK readers (thumbnail
workers) check it so they never start while a PAK is being rewritten.
"""
from __future__ import annotations

import threading
from typing import Any, Callable

from PyQt6.QtCore import QEventLoop, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

_running = 0


def is_task_running() -> bool:
    """True while run_task() is executing work on its worker thread."""
    return _running > 0


class _TaskThread(QThread):
    progress = pyqtSignal(str, int, int)

    def __init__(self, fn: Callable[..., Any], args: tuple, kwargs: dict,
                 progress_arg: str | None, cancel_arg: str | None, cancel_event: threading.Event):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self._progress_arg = progress_arg
        self._cancel_arg = cancel_arg
        self._cancel_event = cancel_event
        self.result: Any = None
        self.error: BaseException | None = None

    def _report(self, message, current=0, total=0, *_extra) -> None:
        try:
            cur, tot = int(current or 0), int(total or 0)
        except (TypeError, ValueError):
            cur, tot = 0, 0
        self.progress.emit(str(message), cur, tot)

    def run(self) -> None:
        try:
            kwargs = dict(self._kwargs)
            if self._progress_arg:
                kwargs[self._progress_arg] = self._report
            if self._cancel_arg:
                kwargs[self._cancel_arg] = self._cancel_event.is_set
            self.result = self._fn(*self._args, **kwargs)
        except BaseException as e:  # noqa: BLE001 - re-raised on the UI thread
            self.error = e


class _TaskDialog(QDialog):
    """Modal progress dialog that cannot be closed while the work is running."""

    def __init__(self, parent: QWidget | None, title: str, label: str, cancel_event: threading.Event | None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.CustomizeWindowHint | Qt.WindowType.WindowTitleHint
        )
        self.setMinimumWidth(420)
        self._done = False
        self._cancel_event = cancel_event
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        self._label = QLabel(label)
        self._label.setWordWrap(True)
        lay.addWidget(self._label)
        self._bar = QProgressBar()
        self._bar.setRange(0, 0)  # busy until the work reports a total
        self._bar.setTextVisible(False)
        lay.addWidget(self._bar)
        self._cancel = None
        if cancel_event is not None:
            self._cancel = QPushButton("Cancel")
            self._cancel.clicked.connect(self._request_cancel)
            lay.addWidget(self._cancel, 0, Qt.AlignmentFlag.AlignRight)

    def update_progress(self, message: str, current: int, total: int) -> None:
        if message:
            self._label.setText(message)
        if total > 0:
            if self._bar.maximum() != total:
                self._bar.setRange(0, total)
            self._bar.setValue(max(0, min(current, total)))

    def _request_cancel(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()
        if self._cancel is not None:
            self._cancel.setEnabled(False)
            self._cancel.setText("Canceling…")

    def finish(self) -> None:
        self._done = True
        self.close()

    def reject(self) -> None:  # Esc
        if self._done:
            super().reject()

    def closeEvent(self, event) -> None:  # Alt+F4
        if self._done:
            super().closeEvent(event)
        else:
            event.ignore()


def run_task(
    parent: QWidget | None,
    title: str,
    label: str,
    fn: Callable[..., Any],
    *args: Any,
    progress_arg: str | None = None,
    cancel_arg: str | None = None,
    **kwargs: Any,
) -> Any:
    """Run ``fn(*args, **kwargs)`` on a worker thread behind a modal progress dialog.

    Returns the result, or re-raises the exception the work raised.
    """
    global _running
    cancel_event = threading.Event()
    dialog = _TaskDialog(parent, title, label, cancel_event if cancel_arg else None)
    thread = _TaskThread(fn, args, kwargs, progress_arg, cancel_arg, cancel_event)
    loop = QEventLoop()
    thread.progress.connect(dialog.update_progress)
    thread.finished.connect(loop.quit)
    _running += 1
    try:
        dialog.show()
        thread.start()
        # Processes paint events and the finished signal; the modal dialog blocks input.
        loop.exec()
        thread.wait()
    finally:
        _running -= 1
        dialog.finish()
        dialog.deleteLater()
        thread.deleteLater()
    if thread.error is not None:
        raise thread.error
    return thread.result
