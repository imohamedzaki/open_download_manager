from __future__ import annotations

from math import ceil
from pathlib import Path

from .download_task import DownloadSegment, DownloadTask

MIB = 1024 * 1024


def effective_connection_count(total_size: int, requested: int) -> int:
    requested = max(1, min(32, int(requested)))
    if total_size <= 2 * MIB:
        return 1
    if total_size <= 8 * MIB:
        return min(requested, 2)
    if total_size <= 32 * MIB:
        return min(requested, 4)
    if total_size <= 128 * MIB:
        return min(requested, 8)
    return requested


def adaptive_chunk_size(total_size: int, workers: int) -> int:
    workers = max(1, int(workers))
    desired_chunks = max(workers, workers * 8)
    raw = ceil(total_size / desired_chunks)
    size = max(2 * MIB, min(32 * MIB, raw))
    if ceil(total_size / size) > 2048:
        size = ceil(total_size / 2048)
    return max(1, size)


def build_adaptive_segments(task: DownloadTask, workspace: Path, requested_connections: int) -> tuple[list[DownloadSegment], int]:
    if task.total_size <= 0:
        raise ValueError("Adaptive segmentation requires a known file size.")
    workers = effective_connection_count(task.total_size, requested_connections)
    chunk_size = adaptive_chunk_size(task.total_size, workers)
    count = ceil(task.total_size / chunk_size)
    segments: list[DownloadSegment] = []
    for index in range(count):
        start = index * chunk_size
        end = min(task.total_size - 1, start + chunk_size - 1)
        segments.append(DownloadSegment(
            index=index,
            start_byte=start,
            end_byte=end,
            temp_file=str(workspace / f"segment_{index:05d}.part"),
        ))
    return segments, workers
