from __future__ import annotations

import json
import platform
import shutil
import sys

from odm import __version__

from .paths import (
    crash_root,
    data_root,
    database_path,
    default_download_root,
    logs_root,
    portable_mode,
)


def collect() -> dict:
    return {
        "version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "executable": sys.executable,
        "portable_mode": portable_mode(),
        "data_root": str(data_root()),
        "database": str(database_path()),
        "logs": str(logs_root()),
        "crash_reports": str(crash_root()),
        "downloads": str(default_download_root()),
        "ffmpeg": shutil.which("ffmpeg"),
    }


def main() -> None:
    print(json.dumps(collect(), indent=2))
