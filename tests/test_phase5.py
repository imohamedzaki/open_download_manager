from datetime import datetime,timedelta
from pathlib import Path
from odm.core.download_task import DownloadPriority,DownloadStatus,DownloadTask
from odm.storage.database import Database

def test_phase5_db_migration_and_properties(tmp_path:Path):
    db=Database(tmp_path/'odm.db');t=DownloadTask(url='https://example.com/a.bin',destination=str(tmp_path),filename='a.bin',speed_limit_bps=2048,description='demo',status=DownloadStatus.PAUSED,queue_position=1);db.save_task(t);r=db.load_task(t.id[:8]);assert r.speed_limit_bps==2048;assert r.description=='demo'

def test_scheduler_due(tmp_path:Path):
    db=Database(tmp_path/'odm.db');sid=db.add_schedule('https://example.com/a.bin',str(tmp_path),8,DownloadPriority.NORMAL.value,datetime.now()-timedelta(seconds=1));due=db.due_schedules();assert any(x['id']==sid for x in due);db.mark_schedule_started(sid);assert not any(x['id']==sid for x in db.due_schedules())
