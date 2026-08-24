from pathlib import Path
from odm.grabber.batch import expand_numbered_pattern,parse_url_text,export_urls,import_urls


def test_numbered_templates():
    assert expand_numbered_pattern('https://x.test/file{num:03d}.zip',1,3)==[
        'https://x.test/file001.zip','https://x.test/file002.zip','https://x.test/file003.zip']
    assert expand_numbered_pattern('https://x.test/file###.zip',8,10)==[
        'https://x.test/file008.zip','https://x.test/file009.zip','https://x.test/file010.zip']


def test_url_import_export(tmp_path:Path):
    urls=parse_url_text('https://a.test/1.zip\nhttps://a.test/1.zip\n# comment\nhttps://b.test/2.pdf')
    assert len(urls)==2
    path=export_urls(urls,tmp_path/'urls.txt')
    assert import_urls(path)==urls
