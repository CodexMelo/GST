"""Ponto de entrada do Game Subtitle Translator."""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

# garante a raiz do projeto no path ao rodar como script
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

from PySide6.QtWidgets import QApplication

from gst.database.db import Database
from gst.interface.main_window import MainWindow
from gst.settings.settings import Settings, user_dir


def _setup_logging() -> None:
    # Em build --windowed stdout/stderr são None e o tqdm/transformers quebram ao baixar modelos.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    handlers = [RotatingFileHandler(user_dir() / "gst.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")]
    handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    def hook(exc_type, exc, tb):
        logging.getLogger("gst").critical("Exceção não tratada", exc_info=(exc_type, exc, tb))

    sys.excepthook = hook


def main() -> int:
    _setup_logging()
    # No executável (PyInstaller) a pasta do app é temporária: usa ~/.gst/config.json
    cfg = os.path.join(BASE, "config.json")
    use_local = not getattr(sys, "frozen", False) and os.path.exists(cfg)
    settings = Settings(path=cfg if use_local else None)
    db = Database()
    app = QApplication(sys.argv)
    app.setApplicationName("Game Subtitle Translator")
    window = MainWindow(settings, db, app)
    if settings.get("app", "autostart", default=False):
        window.start_capture()
    if settings.get("app", "hide_main_window", default=False):
        window.hide()
    else:
        window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
