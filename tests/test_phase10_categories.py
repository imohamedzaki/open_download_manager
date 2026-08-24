from pathlib import Path

from odm.core.categories import category_for_filename, routed_destination


def test_category_detection():
    assert category_for_filename('movie.mp4') == 'Video'
    assert category_for_filename('song.flac') == 'Music'
    assert category_for_filename('report.pdf') == 'Documents'
    assert category_for_filename('setup.exe') == 'Programs'
    assert category_for_filename('archive.7z') == 'Compressed'
    assert category_for_filename('unknown.bin') == 'Other'


def test_routed_destination(tmp_path: Path):
    mapping = {'Video': str(tmp_path / 'Video')}
    assert routed_destination('movie.mp4', tmp_path / 'fallback', mapping) == tmp_path / 'Video'
    assert routed_destination('data.bin', tmp_path / 'fallback', mapping) == tmp_path / 'fallback'
