from odm.media.models import MediaFormat,MediaJob,MediaJobStatus
from odm.storage.database import Database


def test_media_job_round_trip(tmp_path):
    db=Database(tmp_path/'odm.db')
    job=MediaJob(manifest_url='https://example.com/master.m3u8',destination=str(tmp_path),format=MediaFormat.HLS,title='Test',status=MediaJobStatus.DOWNLOADING,progress=42.5,segments_total=10,segments_done=4)
    db.save_media_job(job)
    restored=db.load_media_job(job.id[:8])
    assert restored is not None
    assert restored.format==MediaFormat.HLS
    assert restored.progress==42.5
    assert restored.segments_done==4
