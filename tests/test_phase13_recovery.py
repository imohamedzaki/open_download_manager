from odm.core.download_task import DownloadStatus, DownloadTask
from odm.runtime.recovery import recover_database
from odm.storage.database import Database


def test_stale_active_download_becomes_paused(tmp_path):
    db = Database(tmp_path / "odm.db")

    task = DownloadTask(
        url="https://example.com/file.bin",
        destination=str(tmp_path),
        filename="file.bin",
        status=DownloadStatus.DOWNLOADING,
    )
    db.save_task(task)

    result = recover_database(db)

    restored = db.load_task(task.id)

    assert result.active_to_paused == 1
    assert restored.status == DownloadStatus.PAUSED
