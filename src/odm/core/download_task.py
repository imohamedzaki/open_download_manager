from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


class DownloadStatus(str, Enum):
    QUEUED = "queued"
    CONNECTING = "connecting"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    WAITING = "waiting"
    MERGING = "merging"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DownloadPriority(int, Enum):
    LOW = 10
    NORMAL = 20
    HIGH = 30


@dataclass(slots=True)
class DownloadSegment:
    index: int
    start_byte: int
    end_byte: int
    downloaded_bytes: int = 0
    temp_file: str | None = None
    active: bool = False
    completed: bool = False
    failed: bool = False
    retry_count: int = 0
    error: str | None = None

    @property
    def size(self) -> int:
        return max(0, self.end_byte - self.start_byte + 1)

    @property
    def remaining_bytes(self) -> int:
        return max(0, self.size - self.downloaded_bytes)

    @property
    def progress(self) -> float:
        return 0.0 if self.size <= 0 else min(100.0, self.downloaded_bytes / self.size * 100.0)

    @property
    def resume_byte(self) -> int:
        return self.start_byte + self.downloaded_bytes


@dataclass(slots=True)
class DownloadTask:
    url: str
    destination: str
    id: str = field(default_factory=lambda: str(uuid4()))
    original_url: str = ""
    final_url: str = ""
    filename: str = ""
    mime_type: str | None = None
    total_size: int = 0
    downloaded_size: int = 0
    supports_range: bool = False
    resumable: bool = False

    max_connections: int = 8
    effective_connections: int = 0
    adaptive_connections: bool = True
    preallocate_output: bool = True
    verify_resume_identity: bool = True

    speed_limit_bps: int = 0
    description: str = ""
    checksum_algorithm: str = ""
    checksum_expected: str = ""
    checksum_actual: str = ""
    checksum_status: str = ""
    auth_username: str = ""

    referrer: str = ""
    request_headers: dict[str, str] = field(default_factory=dict)
    source: str = "manual"
    source_browser: str = ""

    status: DownloadStatus = DownloadStatus.QUEUED
    priority: DownloadPriority = DownloadPriority.NORMAL
    queue_position: int = 0
    http_status: int | None = None
    etag: str | None = None
    last_modified: str | None = None
    content_disposition: str | None = None
    server: str | None = None
    speed: float = 0.0
    average_speed: float = 0.0
    eta_seconds: float | None = None
    error_message: str | None = None
    retry_count: int = 0
    max_retries: int = 5
    segments: list[DownloadSegment] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    started_at: datetime | None = None
    paused_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime = field(default_factory=datetime.now)
    metadata: dict[str, Any] = field(default_factory=dict)
    _lock: RLock = field(default_factory=RLock, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.original_url:
            self.original_url = self.url

    @property
    def progress(self) -> float:
        return 0.0 if self.total_size <= 0 else min(100.0, self.downloaded_size / self.total_size * 100.0)

    @property
    def remaining_size(self) -> int:
        return max(0, self.total_size - self.downloaded_size)

    @property
    def output_path(self) -> Path:
        if not self.filename:
            raise ValueError("filename has not been determined yet")
        return Path(self.destination) / self.filename

    @property
    def single_temp_path(self) -> Path:
        return Path(f"{self.output_path}.part")

    @property
    def active_connections(self) -> int:
        with self._lock:
            return sum(1 for s in self.segments if s.active and not s.completed)

    @property
    def completed_connections(self) -> int:
        with self._lock:
            return sum(1 for s in self.segments if s.completed)

    def touch(self) -> None:
        self.updated_at = datetime.now()

    def mark_connecting(self) -> None:
        with self._lock:
            self.status = DownloadStatus.CONNECTING
            self.started_at = self.started_at or datetime.now()
            self.touch()

    def mark_downloading(self) -> None:
        with self._lock:
            self.status = DownloadStatus.DOWNLOADING
            self.started_at = self.started_at or datetime.now()
            self.error_message = None
            self.touch()

    def mark_paused(self) -> None:
        with self._lock:
            self.status = DownloadStatus.PAUSED
            self.paused_at = datetime.now()
            self.speed = 0.0
            self.eta_seconds = None
            self.touch()

    def mark_waiting(self) -> None:
        with self._lock:
            self.status = DownloadStatus.WAITING
            self.speed = 0.0
            self.eta_seconds = None
            self.touch()

    def mark_merging(self) -> None:
        with self._lock:
            self.status = DownloadStatus.MERGING
            self.speed = 0.0
            self.eta_seconds = None
            self.touch()

    def mark_verifying(self) -> None:
        with self._lock:
            self.status = DownloadStatus.VERIFYING
            self.speed = 0.0
            self.eta_seconds = None
            self.touch()

    def mark_completed(self) -> None:
        with self._lock:
            self.status = DownloadStatus.COMPLETED
            if self.total_size > 0:
                self.downloaded_size = self.total_size
            self.speed = 0.0
            self.eta_seconds = 0.0
            self.completed_at = datetime.now()
            self.error_message = None
            self.touch()

    def mark_failed(self, msg: object) -> None:
        with self._lock:
            self.status = DownloadStatus.FAILED
            self.error_message = str(msg)
            self.speed = 0.0
            self.eta_seconds = None
            self.touch()

    def mark_cancelled(self) -> None:
        with self._lock:
            self.status = DownloadStatus.CANCELLED
            self.speed = 0.0
            self.eta_seconds = None
            self.touch()

    def recalculate_downloaded_size(self) -> int:
        with self._lock:
            if self.segments:
                self.downloaded_size = sum(s.downloaded_bytes for s in self.segments)
            return self.downloaded_size

    def update_transfer_stats(self, downloaded_size: int, speed: float, average_speed: float) -> None:
        with self._lock:
            self.downloaded_size = max(0, downloaded_size)
            self.speed = max(0.0, speed)
            self.average_speed = max(0.0, average_speed)
            self.eta_seconds = self.remaining_size / self.speed if self.speed > 0 and self.total_size > 0 else None
            self.touch()
