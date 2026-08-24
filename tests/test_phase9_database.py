from odm.core.download_task import DownloadTask
from odm.storage.database import Database

def test_phase9_fields_roundtrip(tmp_path):
    db=Database(tmp_path/'odm.db')
    t=DownloadTask(url='https://example/x',destination=str(tmp_path),filename='x.bin',adaptive_connections=False,effective_connections=4,preallocate_output=False,verify_resume_identity=True,checksum_algorithm='sha256',checksum_expected='abc',checksum_actual='def',checksum_status='mismatch',auth_username='user')
    db.save_task(t);r=db.load_task(t.id)
    assert r is not None
    assert r.adaptive_connections is False
    assert r.effective_connections==4
    assert r.checksum_algorithm=='sha256'
    assert r.auth_username=='user'
