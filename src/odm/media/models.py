from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from uuid import uuid4


class MediaFormat(str, Enum):
    HLS = "hls"
    DASH = "dash"
    YTDLP = "ytdlp"


class MediaJobStatus(str, Enum):
    QUEUED = "queued"
    ANALYZING = "analyzing"
    DOWNLOADING = "downloading"
    ASSEMBLING = "assembling"
    MERGING = "merging"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(slots=True)
class MediaVariant:
    id: str
    uri: str
    label: str
    bandwidth: int = 0
    width: int = 0
    height: int = 0
    codecs: str = ""
    mime_type: str = ""
    kind: str = "video"
    extra: dict = field(default_factory=dict)

    @property
    def resolution(self) -> str:
        if self.width and self.height:
            return f"{self.width}x{self.height}"
        return ""


@dataclass(slots=True)
class MediaTrack:
    id: str
    uri: str
    label: str
    language: str = ""
    bandwidth: int = 0
    codecs: str = ""
    mime_type: str = ""
    kind: str = "audio"
    extra: dict = field(default_factory=dict)


@dataclass(slots=True)
class MediaManifest:
    url: str
    format: MediaFormat
    title: str = ""
    variants: list[MediaVariant] = field(default_factory=list)
    audio_tracks: list[MediaTrack] = field(default_factory=list)
    is_master: bool = False
    protected: bool = False
    protection_reason: str = ""
    duration_seconds: float | None = None
    raw_type: str = ""


@dataclass(slots=True)
class MediaJob:
    manifest_url: str
    destination: str
    id: str = field(default_factory=lambda: str(uuid4()))
    format: MediaFormat | None = None
    title: str = ""
    output_name: str = ""
    variant_id: str = ""
    audio_id: str = ""
    quality_label: str = ""
    connections: int = 8
    status: MediaJobStatus = MediaJobStatus.QUEUED
    progress: float = 0.0
    segments_total: int = 0
    segments_done: int = 0
    bytes_downloaded: int = 0
    output_path: str = ""
    video_path: str = ""
    audio_path: str = ""
    error_message: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime = field(default_factory=datetime.now)

    def touch(self) -> None:
        self.updated_at = datetime.now()

    @property
    def destination_path(self) -> Path:
        return Path(self.destination)
