from pathlib import Path
from odm.core.download_task import DownloadPriority, DownloadStatus, DownloadTask
from odm.storage.database import Database


def test_database_roundtrip(tmp_path: Path):
    db=Database(tmp_path/"odm.db")
    task=DownloadTask(url="https://example.com/a.bin",destination=str(tmp_path),filename="a.bin",total_size=1000,downloaded_size=250,
                      supports_range=True,resumable=True,max_connections=8,status=DownloadStatus.QUEUED,
                      priority=DownloadPriority.HIGH,queue_position=1)
    db.save_task(task)
    loaded=db.load_task(task.id[:8])
    assert loaded is not None
    assert loaded.id==task.id
    assert loaded.downloaded_size==250
    assert loaded.priority==DownloadPriority.HIGH
