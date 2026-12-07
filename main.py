"""RoadCraft Pak Editor — textures, audio, truck customization."""
import sys
import threading
import traceback

from PyQt6.QtWidgets import QApplication

from lib.texture_loader import set_game_dir
from app.assets import app_icon
from app.bootstrap import resolve_game_dir
from app.main_window import MainWindow
from app.style import StyleManager


def _install_excepthook():
    """Report uncaught exceptions instead of letting PyQt abort the app.

    Without a custom hook, an exception inside a Qt slot terminates the process.
    """
    showing = False

    def _hook(exc_type, exc, tb):
        nonlocal showing
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            if sys.stderr is not None:
                sys.stderr.write(text)
                sys.stderr.flush()
        except Exception:
            pass
        if QApplication.instance() is None or showing:
            return
        if threading.current_thread() is not threading.main_thread():
            return  # never create widgets from a worker thread
        from PyQt6.QtWidgets import QMessageBox
        showing = True
        try:
            box = QMessageBox(QMessageBox.Icon.Critical, "Unexpected error",
                              f"{exc_type.__name__}: {exc}\n\n"
                              "The operation was aborted. Details are below.")
            box.setDetailedText(text)
            box.exec()
        except Exception:
            pass
        finally:
            showing = False

    sys.excepthook = _hook


def main():
    _install_excepthook()
    app = QApplication(sys.argv)
    app.setWindowIcon(app_icon())
    StyleManager.apply_dark_theme(app)
    game_dir = resolve_game_dir()
    set_game_dir(game_dir)
    win = MainWindow(game_dir)
    win.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
