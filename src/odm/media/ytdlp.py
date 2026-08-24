from __future__ import annotations

from pathlib import Path
from threading import Event

from .models import MediaFormat, MediaJob, MediaJobStatus, MediaManifest, MediaTrack, MediaVariant


class YtDlpError(RuntimeError):
    pass


class YtDlpUnavailable(YtDlpError):
    pass


class YtDlpCancelled(YtDlpError):
    pass


def _import_yt_dlp():
    try:
        import yt_dlp  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - depends on optional install
        raise YtDlpUnavailable(
            "yt-dlp is not installed. Install it with 'pip install yt-dlp' to enable "
            "downloads from YouTube and other video-hosting pages."
        ) from exc
    return yt_dlp


def _filesize_label(entry: dict) -> str:
    size = entry.get("filesize") or entry.get("filesize_approx") or 0
    if not size:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _video_label(entry: dict) -> str:
    height = entry.get("height")
    if height:
        return f"{height}p"
    return entry.get("format_note") or entry.get("format_id") or "Video"


def _audio_label(entry: dict) -> str:
    abr = entry.get("abr")
    note = entry.get("format_note") or ""
    if abr:
        return f"{int(abr)}kbps" + (f" {note}" if note else "")
    return note or entry.get("format_id") or "Audio"


def _is_audio_only(entry: dict) -> bool:
    return entry.get("vcodec") in (None, "none") and entry.get("acodec") not in (None, "none")


def _is_video(entry: dict) -> bool:
    return entry.get("vcodec") not in (None, "none")


def probe(url: str) -> MediaManifest:
    """Resolve a webpage URL (e.g. a YouTube watch page) into a MediaManifest
    of downloadable video/audio formats, using yt-dlp's extractors.
    """
    yt_dlp = _import_yt_dlp()
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # yt_dlp raises its own DownloadError subclasses
        raise YtDlpError(str(exc)) from exc

    if info is None:
        raise YtDlpError("No media information could be extracted from this page.")

    if "entries" in info and info["entries"]:
        info = info["entries"][0]

    formats = info.get("formats") or []
    variants: list[MediaVariant] = []
    audio_tracks: list[MediaTrack] = []
    seen_video_labels: set[str] = set()
    seen_audio_ids: set[str] = set()

    for entry in formats:
        format_id = str(entry.get("format_id") or "")
        if not format_id:
            continue
        if _is_video(entry):
            label = _video_label(entry)
            dedupe_key = f"{label}:{entry.get('ext', '')}"
            if dedupe_key in seen_video_labels:
                continue
            seen_video_labels.add(dedupe_key)
            variants.append(
                MediaVariant(
                    id=format_id,
                    uri=entry.get("url", ""),
                    label=label,
                    bandwidth=int(entry.get("tbr") or 0),
                    width=int(entry.get("width") or 0),
                    height=int(entry.get("height") or 0),
                    codecs=entry.get("vcodec") or "",
                    mime_type=entry.get("ext") or "",
                    kind="video",
                    extra={
                        "ext": entry.get("ext", ""),
                        "filesize_label": _filesize_label(entry),
                        "has_audio": _is_audio_only(entry) is False and entry.get("acodec") not in (None, "none"),
                    },
                )
            )
        elif _is_audio_only(entry):
            if format_id in seen_audio_ids:
                continue
            seen_audio_ids.add(format_id)
            audio_tracks.append(
                MediaTrack(
                    id=format_id,
                    uri=entry.get("url", ""),
                    label=_audio_label(entry),
                    language=entry.get("language") or "",
                    bandwidth=int(entry.get("abr") or 0),
                    codecs=entry.get("acodec") or "",
                    mime_type=entry.get("ext") or "",
                    kind="audio",
                    extra={"ext": entry.get("ext", ""), "filesize_label": _filesize_label(entry)},
                )
            )

    variants.sort(key=lambda v: v.height, reverse=True)
    audio_tracks.sort(key=lambda t: t.bandwidth, reverse=True)

    if not variants and not audio_tracks:
        raise YtDlpError("No downloadable video or audio formats were found on this page.")

    return MediaManifest(
        url=info.get("webpage_url") or url,
        format=MediaFormat.YTDLP,
        title=info.get("title") or "",
        variants=variants,
        audio_tracks=audio_tracks,
        is_master=True,
        duration_seconds=info.get("duration"),
        raw_type=f"yt-dlp • {info.get('extractor_key', info.get('extractor', ''))}",
    )


def download(
    job: MediaJob,
    manifest: MediaManifest,
    *,
    variant_id: str = "",
    audio_id: str = "",
    progress_callback=None,
    cancel_event: Event | None = None,
) -> Path:
    yt_dlp = _import_yt_dlp()
    cancel_event = cancel_event or Event()

    format_selector = _build_format_selector(variant_id, audio_id, manifest)

    destination = Path(job.destination)
    destination.mkdir(parents=True, exist_ok=True)
    output_template = str(destination / ((job.output_name or manifest.title or "%(title)s") + ".%(ext)s"))

    job.quality_label = _selected_quality_label(manifest, variant_id, audio_id)
    job.status = MediaJobStatus.DOWNLOADING
    job.touch()
    if progress_callback:
        progress_callback(job)

    def hook(status: dict) -> None:
        if cancel_event.is_set():
            raise YtDlpCancelled("Media download cancelled.")
        if status.get("status") == "downloading":
            total = status.get("total_bytes") or status.get("total_bytes_estimate") or 0
            downloaded = status.get("downloaded_bytes") or 0
            job.bytes_downloaded = downloaded
            if total:
                job.progress = min(99.0, downloaded / total * 100.0)
            job.touch()
            if progress_callback:
                progress_callback(job)
        elif status.get("status") == "finished":
            job.status = MediaJobStatus.MERGING
            job.touch()
            if progress_callback:
                progress_callback(job)

    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "format": format_selector,
        "outtmpl": output_template,
        "progress_hooks": [hook],
        "merge_output_format": "mp4",
    }

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            result = ydl.extract_info(manifest.url, download=True)
            final_path = Path(ydl.prepare_filename(result))
    except YtDlpCancelled:
        raise
    except Exception as exc:
        raise YtDlpError(str(exc)) from exc

    if not final_path.exists():
        # yt-dlp may have merged/remuxed to a different extension than predicted.
        candidates = sorted(destination.glob(f"{final_path.stem}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if candidates:
            final_path = candidates[0]

    job.output_path = str(final_path)
    job.status = MediaJobStatus.COMPLETED
    job.progress = 100.0
    job.touch()
    if progress_callback:
        progress_callback(job)
    return final_path


def _build_format_selector(variant_id: str, audio_id: str, manifest: MediaManifest) -> str:
    if variant_id and audio_id:
        return f"{variant_id}+{audio_id}"
    if variant_id:
        variant = next((v for v in manifest.variants if v.id == variant_id), None)
        if variant and variant.extra.get("has_audio"):
            return variant_id
        return f"{variant_id}+bestaudio/best"
    if audio_id:
        return audio_id
    return "bestvideo+bestaudio/best"


def _selected_quality_label(manifest: MediaManifest, variant_id: str, audio_id: str) -> str:
    if variant_id:
        variant = next((v for v in manifest.variants if v.id == variant_id), None)
        if variant:
            return variant.label
    if audio_id:
        track = next((t for t in manifest.audio_tracks if t.id == audio_id), None)
        if track:
            return track.label
    return manifest.title or "media"
