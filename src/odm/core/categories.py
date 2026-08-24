from __future__ import annotations

from pathlib import Path

CATEGORY_EXTENSIONS = {
    "Compressed": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso"},
    "Documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".csv", ".rtf", ".odt", ".ods", ".odp", ".epub"},
    "Music": {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma"},
    "Programs": {".exe", ".msi", ".msix", ".appx", ".dmg", ".pkg", ".deb", ".rpm", ".apk"},
    "Video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".m4v", ".flv", ".ts"},
}


def category_for_filename(filename: str) -> str:
    suffix = Path(filename or "").suffix.lower()
    for category, extensions in CATEGORY_EXTENSIONS.items():
        if suffix in extensions:
            return category
    return "Other"


def routed_destination(filename: str, fallback: str | Path, mapping: dict[str, str]) -> Path:
    category = category_for_filename(filename)
    destination = str(mapping.get(category, "") or "").strip()
    return Path(destination) if destination else Path(fallback)
