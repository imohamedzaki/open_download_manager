from __future__ import annotations

from datetime import datetime
import platform
import sys
import traceback
from pathlib import Path

from odm import __version__

from .paths import crash_root
from .logging_setup import get_logger


def write_crash_report(exc_type, exc_value, exc_tb) -> Path:
    target = crash_root() / f"crash-{datetime.now():%Y%m%d-%H%M%S}.txt"

    report = [
        "Open Download Manager Crash Report",
        "=" * 40,
        f"Version: {__version__}",
        f"Python: {platform.python_version()}",
        f"Platform: {platform.platform()}",
        f"Executable: {sys.executable}",
        "",
        "Traceback",
        "-" * 40,
        "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
    ]

    target.write_text("\n".join(report), encoding="utf-8")
    return target


def install_exception_hook() -> None:
    previous = sys.excepthook
    logger = get_logger("crash")

    def hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            previous(exc_type, exc_value, exc_tb)
            return

        try:
            report = write_crash_report(exc_type, exc_value, exc_tb)
            logger.exception(
                "Unhandled application exception. Crash report: %s",
                report,
                exc_info=(exc_type, exc_value, exc_tb),
            )
        finally:
            previous(exc_type, exc_value, exc_tb)

    sys.excepthook = hook
