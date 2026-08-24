from __future__ import annotations

from pathlib import Path
import shutil


class InsufficientDiskSpace(RuntimeError):
    pass


def ensure_disk_space(destination: str | Path, required_bytes: int, reserve_bytes: int = 64 * 1024 * 1024) -> None:
    path = Path(destination)
    path.mkdir(parents=True, exist_ok=True)
    required = max(0, int(required_bytes)) + max(0, int(reserve_bytes))
    free = shutil.disk_usage(path).free
    if free < required:
        raise InsufficientDiskSpace(
            f"Not enough free disk space. Required approximately {required:,} bytes; available {free:,} bytes."
        )


def unique_filename(destination: str | Path, filename: str) -> str:
    directory = Path(destination)
    original = Path(filename)
    stem = original.stem or "download"
    suffix = original.suffix
    candidate = original.name or "download.bin"
    if not (directory / candidate).exists():
        return candidate
    index = 1
    while True:
        candidate = f"{stem} ({index}){suffix}"
        if not (directory / candidate).exists():
            return candidate
        index += 1


def can_preallocate(destination: str | Path, size: int, reserve_bytes: int = 64 * 1024 * 1024) -> bool:
    try:
        return shutil.disk_usage(Path(destination)).free >= max(0, int(size)) + reserve_bytes
    except OSError:
        return False
