"""Core Open Download Manager engine."""

from .adaptive import adaptive_chunk_size, build_adaptive_segments, effective_connection_count
from .checksum import ChecksumMismatch, ChecksumResult, file_checksum, verify_file
from .download_task import DownloadPriority, DownloadSegment, DownloadStatus, DownloadTask
from .downloader import (
    DownloadCancelled,
    DownloadError,
    DownloadInterrupted,
    Downloader,
    ProgressSnapshot,
    RemoteFileChanged,
)
from .file_safety import InsufficientDiskSpace, ensure_disk_space, unique_filename
from .network import NetworkConfig, NetworkError, PooledHTTPTransport
from .probe import ProbeError, ProbeResult, URLProbe
from .retry import RetryPolicy

__all__ = [
    "adaptive_chunk_size", "build_adaptive_segments", "effective_connection_count",
    "ChecksumMismatch", "ChecksumResult", "file_checksum", "verify_file",
    "DownloadPriority", "DownloadSegment", "DownloadStatus", "DownloadTask",
    "DownloadCancelled", "DownloadError", "DownloadInterrupted", "Downloader",
    "ProgressSnapshot", "RemoteFileChanged", "InsufficientDiskSpace",
    "ensure_disk_space", "unique_filename", "NetworkConfig",
    "NetworkError", "PooledHTTPTransport", "ProbeError", "ProbeResult", "URLProbe",
    "RetryPolicy",
]
