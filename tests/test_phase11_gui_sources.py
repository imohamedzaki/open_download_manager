from pathlib import Path


def test_phase11_gui_and_cli_files_exist():
    root=Path(__file__).parents[1]
    for rel in [
        'src/odm/gui/grabber_dialog.py','src/odm/gui/batch_dialog.py','src/odm/grabber/crawler.py',
        'src/odm/grabber/batch.py','src/odm/grabber/manager.py','src/odm/grabber/cli.py','src/odm/grabber/batch_cli.py']:
        assert (root/rel).exists()
