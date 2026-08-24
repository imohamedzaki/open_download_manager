from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from odm.core.download_task import DownloadStatus
from odm.storage.database import Database


@dataclass(slots=True)
class RecoverySummary:
    active_to_paused: int = 0
    orphan_part_files: int = 0
    orphan_assembling_files: int = 0


ACTIVE_STATES = {
    DownloadStatus.CONNECTING,
    DownloadStatus.DOWNLOADING,
    DownloadStatus.MERGING,
    DownloadStatus.VERIFYING,
}


def recover_database(database: Database) -> RecoverySummary:
    summary = RecoverySummary()

    for task in database.list_tasks():
        if task.status in ACTIVE_STATES:
            task.mark_paused()
            database.save_task(task)
            summary.active_to_paused += 1

    return summary


def scan_orphan_files(root: Path) -> RecoverySummary:
    summary = RecoverySummary()

    if not root.exists():
        return summary

    summary.orphan_part_files = sum(
        1 for path in root.rglob("*.part") if path.is_file()
    )
    summary.orphan_assembling_files = sum(
        1 for path in root.rglob("*.assembling") if path.is_file()
    )

    return summary
