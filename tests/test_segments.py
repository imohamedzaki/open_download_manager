from pathlib import Path
from odm.core.download_task import DownloadTask
from odm.core.segment import build_segments

def test_segments_cover_file():
    task=DownloadTask(url='https://example.com/file.bin',destination='downloads',filename='file.bin',total_size=1003,supports_range=True,resumable=True,max_connections=8)
    segments=build_segments(task,Path('temp'),8)
    assert len(segments)==8
    assert segments[0].start_byte==0
    assert segments[-1].end_byte==1002
    assert sum(s.size for s in segments)==1003
    for a,b in zip(segments,segments[1:]):assert a.end_byte+1==b.start_byte
