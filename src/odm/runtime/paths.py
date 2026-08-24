from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "OpenDownloadManager"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def executable_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def portable_mode() -> bool:
    env = os.getenv("ODM_PORTABLE", "").strip().lower()
    if env in {"1", "true", "yes", "on"}:
        return True

    return (executable_dir() / "portable.flag").exists()


def data_root() -> Path:
    if portable_mode():
        root = executable_dir() / "data"
    elif sys.platform == "win32":
        base = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        root = base / APP_NAME
    else:
        xdg = os.getenv("XDG_DATA_HOME")
        root = Path(xdg) / APP_NAME if xdg else Path.home() / ".local" / "share" / APP_NAME

    root.mkdir(parents=True, exist_ok=True)
    return root


def config_root() -> Path:
    path = data_root() / "config"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_root() -> Path:
    path = data_root() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def crash_root() -> Path:
    path = data_root() / "crash-reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_download_root() -> Path:
    if portable_mode():
        path = executable_dir() / "downloads"
    else:
        path = Path.home() / "Downloads"
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    return data_root() / "odm.db"


def browser_extension_root() -> Path:
    """Directory containing the chromium/ and firefox/ extension folders.

    In a frozen build the installer copies browser-extension/ next to the
    executable (see build/windows/installer.iss). In a source checkout it
    lives at the project root, three levels above this file
    (src/odm/runtime/paths.py -> project root).
    """
    if is_frozen():
        return executable_dir() / "browser-extension"
    return Path(__file__).resolve().parents[3] / "browser-extension"
