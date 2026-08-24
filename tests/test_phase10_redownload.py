from pathlib import Path

from odm.core.download_task import DownloadStatus, DownloadTask
from odm.core.manager import DownloadManager


def test_redownload_method_exists(tmp_path: Path):
    manager = DownloadManager(tmp_path / 'odm.db')
    assert callable(manager.redownload)
    manager.shutdown()
