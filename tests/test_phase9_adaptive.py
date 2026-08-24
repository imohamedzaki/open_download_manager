from pathlib import Path
from odm.core.adaptive import build_adaptive_segments,effective_connection_count
from odm.core.download_task import DownloadTask

def test_adaptive_segments_cover_file(tmp_path:Path):
    task=DownloadTask(url='https://example/x',destination=str(tmp_path),filename='x.bin',total_size=100*1024*1024,max_connections=16)
    segments,workers=build_adaptive_segments(task,tmp_path,16)
    assert workers==8
    assert len(segments)>workers
    assert segments[0].start_byte==0
    assert segments[-1].end_byte==task.total_size-1
    assert sum(s.size for s in segments)==task.total_size
    for a,b in zip(segments,segments[1:]):assert a.end_byte+1==b.start_byte

def test_small_file_scales_connections():
    assert effective_connection_count(1024*1024,16)==1
    assert effective_connection_count(6*1024*1024,16)==2
