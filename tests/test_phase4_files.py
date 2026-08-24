from pathlib import Path


def test_gui_files_exist():
    root = Path(__file__).parents[1]

    required = [
        root / "src/odm/gui/app.py",
        root / "src/odm/gui/main_window.py",
        root / "src/odm/gui/add_download_dialog.py",
        root / "src/odm/gui/detail_dialog.py",
        root / "src/odm/gui/settings_dialog.py",
        root / "src/odm/gui/table_model.py",
        root / "src/odm/gui/progress_delegate.py",
    ]

    assert all(path.exists() for path in required)
