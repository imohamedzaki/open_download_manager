from odm.core.download_task import DownloadStatus,DownloadTask

def test_progress():
    t=DownloadTask(url='https://example.com/x',destination='downloads',filename='x',total_size=1000,downloaded_size=250)
    assert t.progress==25.0 and t.remaining_size==750

def test_completed():
    t=DownloadTask(url='https://example.com/x',destination='downloads',filename='x',total_size=1000,downloaded_size=900)
    t.mark_completed();assert t.status==DownloadStatus.COMPLETED and t.downloaded_size==1000
