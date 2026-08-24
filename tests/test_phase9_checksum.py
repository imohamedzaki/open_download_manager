import hashlib
from odm.core.checksum import file_checksum,verify_file

def test_sha256(tmp_path):
    p=tmp_path/'a.bin';p.write_bytes(b'hello phase 9')
    expected=hashlib.sha256(p.read_bytes()).hexdigest()
    assert file_checksum(p,'sha256')==expected
    assert verify_file(p,'sha256',expected).matched
