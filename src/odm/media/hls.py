from __future__ import annotations

from dataclasses import dataclass, field
import csv
from io import StringIO
from urllib.parse import urljoin

from .models import MediaTrack, MediaVariant


class HLSParseError(ValueError):
    pass


class HLSEncryptedError(HLSParseError):
    pass


@dataclass(slots=True)
class HLSSegment:
    uri: str
    duration: float = 0.0
    sequence: int = 0


@dataclass(slots=True)
class HLSMediaPlaylist:
    url: str
    segments: list[HLSSegment] = field(default_factory=list)
    init_uri: str = ""
    end_list: bool = False
    media_sequence: int = 0
    target_duration: float = 0.0
    total_duration: float = 0.0


@dataclass(slots=True)
class HLSMasterPlaylist:
    url: str
    variants: list[MediaVariant] = field(default_factory=list)
    audio_tracks: list[MediaTrack] = field(default_factory=list)


def _parse_attribute_list(value: str) -> dict[str, str]:
    reader = csv.reader(StringIO(value), delimiter=",", quotechar='"')
    parts = next(reader, [])
    result: dict[str, str] = {}
    for part in parts:
        if "=" not in part:
            continue
        key, raw = part.split("=", 1)
        result[key.strip().upper()] = raw.strip().strip('"')
    return result


def _resolution(value: str) -> tuple[int, int]:
    try:
        width, height = value.lower().split("x", 1)
        return int(width), int(height)
    except Exception:
        return 0, 0


def is_hls(text: str, url: str = "") -> bool:
    return text.lstrip().startswith("#EXTM3U") or url.lower().split("?", 1)[0].endswith(".m3u8")


def parse_master(text: str, base_url: str) -> HLSMasterPlaylist:
    lines = [line.strip() for line in text.replace("\r", "").split("\n") if line.strip()]
    master = HLSMasterPlaylist(base_url)

    for line in lines:
        if line.startswith("#EXT-X-KEY:"):
            attrs = _parse_attribute_list(line.split(":", 1)[1])
            method = attrs.get("METHOD", "NONE").upper()
            if method != "NONE":
                raise HLSEncryptedError(f"Encrypted HLS is not supported in Phase 8 (METHOD={method}).")

        if line.startswith("#EXT-X-MEDIA:"):
            attrs = _parse_attribute_list(line.split(":", 1)[1])
            if attrs.get("TYPE", "").upper() == "AUDIO" and attrs.get("URI"):
                label = attrs.get("NAME") or attrs.get("LANGUAGE") or "Audio"
                track_id = attrs.get("GROUP-ID", "audio") + ":" + label
                master.audio_tracks.append(
                    MediaTrack(
                        id=track_id,
                        uri=urljoin(base_url, attrs["URI"]),
                        label=label,
                        language=attrs.get("LANGUAGE", ""),
                        kind="audio",
                        extra={"group_id": attrs.get("GROUP-ID", "")},
                    )
                )

    for index, line in enumerate(lines):
        if not line.startswith("#EXT-X-STREAM-INF:"):
            continue

        attrs = _parse_attribute_list(line.split(":", 1)[1])
        uri = ""
        for candidate in lines[index + 1:]:
            if candidate.startswith("#"):
                continue
            uri = urljoin(base_url, candidate)
            break

        if not uri:
            continue

        width, height = _resolution(attrs.get("RESOLUTION", ""))
        bandwidth = int(attrs.get("BANDWIDTH", "0") or 0)
        label_parts = []
        if height:
            label_parts.append(f"{height}p")
        if bandwidth:
            label_parts.append(f"{bandwidth / 1_000_000:.2f} Mbps")
        label = " • ".join(label_parts) or f"Variant {len(master.variants) + 1}"

        master.variants.append(
            MediaVariant(
                id=str(len(master.variants)),
                uri=uri,
                label=label,
                bandwidth=bandwidth,
                width=width,
                height=height,
                codecs=attrs.get("CODECS", ""),
                mime_type="application/vnd.apple.mpegurl",
                kind="video",
                extra={
                    "audio_group": attrs.get("AUDIO", ""),
                    "frame_rate": attrs.get("FRAME-RATE", ""),
                },
            )
        )

    return master


def parse_media(text: str, base_url: str) -> HLSMediaPlaylist:
    if not text.lstrip().startswith("#EXTM3U"):
        raise HLSParseError("Invalid HLS playlist: #EXTM3U header not found.")

    lines = [line.strip() for line in text.replace("\r", "").split("\n") if line.strip()]
    playlist = HLSMediaPlaylist(base_url)
    pending_duration = 0.0
    sequence = 0

    for line in lines:
        if line.startswith("#EXT-X-KEY:"):
            attrs = _parse_attribute_list(line.split(":", 1)[1])
            method = attrs.get("METHOD", "NONE").upper()
            if method != "NONE":
                raise HLSEncryptedError(f"Encrypted HLS is not supported in Phase 8 (METHOD={method}).")
            continue

        if line.startswith("#EXT-X-MAP:"):
            attrs = _parse_attribute_list(line.split(":", 1)[1])
            if attrs.get("URI"):
                playlist.init_uri = urljoin(base_url, attrs["URI"])
            continue

        if line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            try:
                playlist.media_sequence = int(line.split(":", 1)[1])
                sequence = playlist.media_sequence
            except ValueError:
                pass
            continue

        if line.startswith("#EXT-X-TARGETDURATION:"):
            try:
                playlist.target_duration = float(line.split(":", 1)[1])
            except ValueError:
                pass
            continue

        if line.startswith("#EXTINF:"):
            try:
                pending_duration = float(line.split(":", 1)[1].split(",", 1)[0])
            except ValueError:
                pending_duration = 0.0
            continue

        if line == "#EXT-X-ENDLIST":
            playlist.end_list = True
            continue

        if line.startswith("#"):
            continue

        playlist.segments.append(
            HLSSegment(
                uri=urljoin(base_url, line),
                duration=pending_duration,
                sequence=sequence,
            )
        )
        playlist.total_duration += pending_duration
        pending_duration = 0.0
        sequence += 1

    if not playlist.segments:
        raise HLSParseError("No HLS media segments were found.")

    return playlist
