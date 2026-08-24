from odm.core.file_safety import unique_filename

def test_collision_name(tmp_path):
    (tmp_path/'file.zip').write_bytes(b'x')
    assert unique_filename(tmp_path,'file.zip')=='file (1).zip'
