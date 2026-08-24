from __future__ import annotations

import argparse
from pathlib import Path
import sys

from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from odm.core.manager import DownloadManager
from odm.runtime.paths import database_path
from odm.runtime.logging_setup import configure_logging
from odm.runtime.crash_handler import install_exception_hook
from .main_window import MainWindow


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="odm-gui", description="Open Download Manager desktop interface")
    parser.add_argument("--database", default=str(database_path()), help="SQLite database path (default: ./odm.db)")
    parser.add_argument("--minimized", action="store_true", help="Start minimized to tray")

    return parser


def main() -> None:
    configure_logging()
    install_exception_hook()
    args = build_parser().parse_args()
    QCoreApplication.setOrganizationName("OpenDownloadManager")
    QCoreApplication.setApplicationName("Open Download Manager")
    QCoreApplication.setApplicationVersion("0.9.0")

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")

    logo = Path(__file__).resolve().parent / "assets" / "open_download_manager_logo.png"
    if logo.exists():
        app.setWindowIcon(QIcon(str(logo)))

    settings = QSettings()
    manager = DownloadManager(
        database_path=args.database,
        max_active_downloads=settings.value("queue/max_active_downloads", 3, type=int),
    )
    window = MainWindow(manager)
    if not args.minimized:
        window.show()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
