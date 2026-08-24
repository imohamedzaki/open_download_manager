from pathlib import Path

from odm.runtime import paths


def test_portable_paths(monkeypatch, tmp_path):
    monkeypatch.setenv("ODM_PORTABLE", "1")
    monkeypatch.chdir(tmp_path)

    # executable_dir() is cwd in source mode.
    assert paths.portable_mode() is True
    assert paths.data_root().name == "data"
    assert paths.database_path().name == "odm.db"
