from pathlib import Path
from .download_task import DownloadSegment, DownloadTask

def build_segments(task: DownloadTask, workspace: Path, connection_count: int) -> list[DownloadSegment]:
    if task.total_size <= 0: raise ValueError("Cannot segment a resource with unknown size.")
    if connection_count < 1: raise ValueError("connection_count must be at least 1.")
    count = min(connection_count, task.total_size)
    base_size, remainder = divmod(task.total_size, count)
    segments = []
    cursor = 0
    for index in range(count):
        size = base_size + (1 if index < remainder else 0)
        start = cursor
        end = start + size - 1
        cursor = end + 1
        segments.append(DownloadSegment(index=index, start_byte=start, end_byte=end, temp_file=str(workspace / f"segment_{index:03d}.part")))
    assert segments[0].start_byte == 0
    assert segments[-1].end_byte == task.total_size - 1
    assert sum(s.size for s in segments) == task.total_size
    return segments
