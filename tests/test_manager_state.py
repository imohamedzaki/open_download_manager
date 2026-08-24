from pathlib import Path
from odm.core.download_task import DownloadStatus, DownloadTask
from odm.core.manager import DownloadManager


def test_pause_resume_nonrunning(tmp_path: Path):
    manager=DownloadManager(tmp_path/"odm.db")
    task=DownloadTask(url="https://example.com/a.bin",destination=str(tmp_path),filename="a.bin",status=DownloadStatus.QUEUED,queue_position=1)
    manager.database.save_task(task)
    paused=manager.pause(task.id)
    assert paused.status==DownloadStatus.PAUSED
    resumed=manager.resume(task.id)
    assert resumed.status==DownloadStatus.QUEUED
    manager.stop_scheduler()
