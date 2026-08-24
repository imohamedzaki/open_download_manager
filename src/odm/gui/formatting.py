from __future__ import annotations

from datetime import datetime
from pathlib import Path

ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"}
DOCUMENT_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".txt", ".csv", ".rtf", ".odt", ".ods", ".odp",
}
MUSIC_EXTENSIONS = {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".wma"}
PROGRAM_EXTENSIONS = {".exe", ".msi", ".msix", ".appx", ".dmg", ".pkg", ".deb", ".rpm"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".m4v", ".flv"}


def format_bytes(value: float | int) -> str:
    value = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if value < 1024.0 or unit == "PB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{value:.2f} PB"


def format_eta(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "--"
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def human_status(value: str) -> str:
    return {
        "queued": "Queued",
        "connecting": "Connecting...",
        "downloading": "Receiving data...",
        "paused": "Paused",
        "waiting": "Waiting",
        "merging": "Assembling...",
        "verifying": "Verifying...",
        "completed": "Complete",
        "failed": "Error",
        "cancelled": "Cancelled",
    }.get(value, value.replace("_", " ").title())


def format_datetime(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M") if value else "--"


def file_category(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext in ARCHIVE_EXTENSIONS:
        return "Compressed"
    if ext in DOCUMENT_EXTENSIONS:
        return "Documents"
    if ext in MUSIC_EXTENSIONS:
        return "Music"
    if ext in PROGRAM_EXTENSIONS:
        return "Programs"
    if ext in VIDEO_EXTENSIONS:
        return "Video"
    return "Other"
