from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime
import re
import shutil
from threading import Event, Lock
from urllib.parse import urlparse

from . import ytdlp as ytdlp_backend
from .dash import DASHParseError, DASHProtectedError, is_dash, parse_mpd, to_variants
from .ffmpeg import available as ffmpeg_available, merge_av, remux
from .hls import HLSEncryptedError, HLSParseError, is_hls, parse_master, parse_media
from .http import MediaHttpClient
from .models import MediaFormat, MediaJob, MediaJobStatus, MediaManifest, MediaTrack, MediaVariant
from .ytdlp import YtDlpCancelled, YtDlpError, YtDlpUnavailable


class MediaEngineError(RuntimeError):
    pass


class ProtectedMediaError(MediaEngineError):
    pass


class MediaCancelled(MediaEngineError):
    pass


ProgressCallback = callable


def _safe_filename(value: str) -> str:
    value = re.sub(r'[<>:"/\|?*]+', "_", value).strip(" .")
    return value[:180] or "media"


class MediaEngine:
    def __init__(self, timeout: float = 30.0):
        self.http = MediaHttpClient(timeout=timeout)

    def analyze(self, url: str, headers: dict[str, str] | None = None) -> MediaManifest:
        try:
            text, response_headers, final_url = self.http.fetch_text(url, headers)
        except Exception as exc:
            return self._analyze_ytdlp(url, exc)
        content_type = response_headers.get("content-type", "").lower()

        try:
            if is_hls(text, final_url) or "mpegurl" in content_type:
                return self._analyze_hls(text, final_url)

            if is_dash(text, final_url) or "dash+xml" in content_type:
                return self._analyze_dash(text, final_url)
        except (HLSEncryptedError, DASHProtectedError) as exc:
            raise ProtectedMediaError(str(exc)) from exc
        except (HLSParseError, DASHParseError) as exc:
            raise MediaEngineError(str(exc)) from exc

        # Not a direct manifest (e.g. a YouTube watch page or other video-hosting
        # webpage) -- fall back to yt-dlp, which can resolve the page into a list
        # of downloadable formats.
        return self._analyze_ytdlp(url, None)

    def _analyze_ytdlp(self, url: str, fetch_error: Exception | None) -> MediaManifest:
        try:
            return ytdlp_backend.probe(url)
        except YtDlpUnavailable as exc:
            raise MediaEngineError(str(exc)) from exc
        except YtDlpError as exc:
            if fetch_error is not None:
                raise MediaEngineError(
                    f"The URL is not a recognized HLS (.m3u8) or DASH (.mpd) manifest, and yt-dlp "
                    f"could not resolve it either: {exc}"
                ) from exc
            raise MediaEngineError(str(exc)) from exc

    def _analyze_hls(self, text: str, final_url: str) -> MediaManifest:
        master = parse_master(text, final_url)

        if master.variants:
            return MediaManifest(
                url=final_url,
                format=MediaFormat.HLS,
                title=Path(urlparse(final_url).path).stem or "HLS Media",
                variants=master.variants,
                audio_tracks=master.audio_tracks,
                is_master=True,
                raw_type="HLS Master Playlist",
            )

        media = parse_media(text, final_url)
        variant = MediaVariant(
            id="source",
            uri=final_url,
            label="Source playlist",
            mime_type="application/vnd.apple.mpegurl",
            extra={"duration_seconds": media.total_duration},
        )
        return MediaManifest(
            url=final_url,
            format=MediaFormat.HLS,
            title=Path(urlparse(final_url).path).stem or "HLS Media",
            variants=[variant],
            is_master=False,
            duration_seconds=media.total_duration,
            raw_type="HLS Media Playlist",
        )

    def _analyze_dash(self, text: str, final_url: str) -> MediaManifest:
        representations, duration = parse_mpd(text, final_url)
        variants, audio = to_variants(representations)
        if not variants and not audio:
            raise MediaEngineError("No supported DASH tracks were found.")
        return MediaManifest(
            url=final_url,
            format=MediaFormat.DASH,
            title=Path(urlparse(final_url).path).stem or "DASH Media",
            variants=variants,
            audio_tracks=audio,
            is_master=True,
            duration_seconds=duration,
            raw_type="DASH MPD",
        )

    def download(
        self,
        job: MediaJob,
        manifest: MediaManifest,
        *,
        variant_id: str = "",
        audio_id: str = "",
        headers: dict[str, str] | None = None,
        progress_callback=None,
        cancel_event: Event | None = None,
    ) -> Path:
        cancel_event = cancel_event or Event()
        job.format = manifest.format
        job.status = MediaJobStatus.DOWNLOADING
        job.started_at = job.started_at or datetime.now()
        job.touch()

        if manifest.format == MediaFormat.HLS:
            return self._download_hls(
                job,
                manifest,
                variant_id=variant_id,
                headers=headers,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
            )

        if manifest.format == MediaFormat.DASH:
            return self._download_dash(
                job,
                manifest,
                variant_id=variant_id,
                audio_id=audio_id,
                headers=headers,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
            )

        if manifest.format == MediaFormat.YTDLP:
            try:
                return ytdlp_backend.download(
                    job,
                    manifest,
                    variant_id=variant_id,
                    audio_id=audio_id,
                    progress_callback=progress_callback,
                    cancel_event=cancel_event,
                )
            except YtDlpCancelled as exc:
                raise MediaCancelled(str(exc)) from exc
            except (YtDlpUnavailable, YtDlpError) as exc:
                raise MediaEngineError(str(exc)) from exc

        raise MediaEngineError(f"Unsupported media format: {manifest.format}")

    def _download_hls(self, job, manifest, *, variant_id, headers, progress_callback, cancel_event):
        variant = self._select_variant(manifest, variant_id)
        text, _, final_url = self.http.fetch_text(variant.uri, headers)

        try:
            playlist = parse_media(text, final_url)
        except HLSEncryptedError as exc:
            raise ProtectedMediaError(str(exc)) from exc

        workspace = self._workspace(job)
        workspace.mkdir(parents=True, exist_ok=True)

        urls = []
        if playlist.init_uri:
            urls.append(("init", playlist.init_uri))
        urls.extend((f"seg-{i:08d}", segment.uri) for i, segment in enumerate(playlist.segments))

        job.segments_total = len(urls)
        job.segments_done = 0
        job.quality_label = variant.label
        self._notify(job, progress_callback)

        files = self._download_parts(
            workspace,
            urls,
            headers=headers,
            connections=job.connections,
            job=job,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
        )

        job.status = MediaJobStatus.ASSEMBLING
        self._notify(job, progress_callback)

        has_init = bool(playlist.init_uri)
        raw_suffix = ".mp4" if has_init else ".ts"
        raw_path = workspace / f"assembled{raw_suffix}"
        self._concatenate(files, raw_path, cancel_event)

        output_name = _safe_filename(job.output_name or manifest.title or "media")
        requested = Path(output_name)
        if not requested.suffix:
            requested = requested.with_suffix(".mp4" if has_init else ".ts")
        final_path = Path(job.destination) / requested.name
        final_path.parent.mkdir(parents=True, exist_ok=True)

        if raw_path.suffix.lower() == ".ts" and final_path.suffix.lower() == ".mp4" and ffmpeg_available():
            job.status = MediaJobStatus.MERGING
            self._notify(job, progress_callback)
            remux(raw_path, final_path)
        else:
            shutil.copy2(raw_path, final_path)

        job.output_path = str(final_path)
        job.status = MediaJobStatus.COMPLETED
        job.progress = 100.0
        job.completed_at = datetime.now()
        job.touch()
        self._notify(job, progress_callback)
        return final_path

    def _download_dash(self, job, manifest, *, variant_id, audio_id, headers, progress_callback, cancel_event):
        video = self._select_variant(manifest, variant_id) if manifest.variants else None
        audio = self._select_audio(manifest, audio_id) if audio_id else None

        if video is None and audio is None:
            raise MediaEngineError("No DASH representation was selected.")

        workspace = self._workspace(job)
        workspace.mkdir(parents=True, exist_ok=True)

        total = 0
        if video:
            total += len(video.extra.get("segment_urls", [])) + (1 if video.extra.get("init_url") else 0)
        if audio:
            total += len(audio.extra.get("segment_urls", [])) + (1 if audio.extra.get("init_url") else 0)
        job.segments_total = total
        job.segments_done = 0
        job.quality_label = video.label if video else audio.label
        self._notify(job, progress_callback)

        video_path = None
        audio_path = None

        if video:
            video_path = self._download_dash_track(
                job, workspace / "video", video, headers, progress_callback, cancel_event, ".mp4"
            )
            job.video_path = str(video_path)

        if audio:
            audio_path = self._download_dash_track(
                job, workspace / "audio", audio, headers, progress_callback, cancel_event, ".m4a"
            )
            job.audio_path = str(audio_path)

        output_name = _safe_filename(job.output_name or manifest.title or "media")
        output = Path(output_name)
        if not output.suffix:
            output = output.with_suffix(".mp4" if video else ".m4a")
        final_path = Path(job.destination) / output.name
        final_path.parent.mkdir(parents=True, exist_ok=True)

        if video_path and audio_path:
            job.status = MediaJobStatus.MERGING
            self._notify(job, progress_callback)
            merge_av(video_path, audio_path, final_path)
        elif video_path:
            shutil.copy2(video_path, final_path)
        elif audio_path:
            shutil.copy2(audio_path, final_path)

        job.output_path = str(final_path)
        job.status = MediaJobStatus.COMPLETED
        job.progress = 100.0
        job.completed_at = datetime.now()
        job.touch()
        self._notify(job, progress_callback)
        return final_path

    def _download_dash_track(self, job, workspace, track, headers, progress_callback, cancel_event, suffix):
        workspace.mkdir(parents=True, exist_ok=True)
        urls = []
        init_url = track.extra.get("init_url", "")
        if init_url:
            urls.append(("init", init_url))
        urls.extend(
            (f"seg-{i:08d}", url)
            for i, url in enumerate(track.extra.get("segment_urls", []))
        )
        if not urls:
            raise MediaEngineError(f"Track {track.label} has no downloadable segments.")

        files = self._download_parts(
            workspace,
            urls,
            headers=headers,
            connections=job.connections,
            job=job,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
        )
        output = workspace / f"track{suffix}"
        self._concatenate(files, output, cancel_event)
        return output

    def _download_parts(self, workspace, urls, *, headers, connections, job, progress_callback, cancel_event):
        lock = Lock()
        results: dict[int, Path] = {}
        job.status = MediaJobStatus.DOWNLOADING

        def one(index, name, url):
            if cancel_event.is_set():
                raise MediaCancelled("Media download cancelled.")
            path = workspace / f"{index:08d}-{name}.part"
            if path.exists() and path.stat().st_size > 0:
                size = path.stat().st_size
            else:
                data, _, _ = self.http.fetch_bytes(url, headers)
                if cancel_event.is_set():
                    raise MediaCancelled("Media download cancelled.")
                path.write_bytes(data)
                size = len(data)
            with lock:
                job.segments_done += 1
                job.bytes_downloaded += size
                if job.segments_total:
                    job.progress = min(99.0, job.segments_done / job.segments_total * 100.0)
                job.touch()
                self._notify(job, progress_callback)
            return index, path

        with ThreadPoolExecutor(max_workers=max(1, min(32, int(connections)))) as executor:
            futures = [executor.submit(one, index, name, url) for index, (name, url) in enumerate(urls)]
            for future in as_completed(futures):
                index, path = future.result()
                results[index] = path

        return [results[index] for index in sorted(results)]

    @staticmethod
    def _concatenate(paths, output, cancel_event):
        with Path(output).open("wb") as target:
            for path in paths:
                if cancel_event.is_set():
                    raise MediaCancelled("Media download cancelled.")
                with Path(path).open("rb") as source:
                    shutil.copyfileobj(source, target, length=1024 * 1024)

    @staticmethod
    def _select_variant(manifest, variant_id):
        if not manifest.variants:
            raise MediaEngineError("Manifest contains no video/source variant.")
        if variant_id:
            for variant in manifest.variants:
                if variant.id == variant_id:
                    return variant
        return max(manifest.variants, key=lambda item: (item.height, item.bandwidth))

    @staticmethod
    def _select_audio(manifest, audio_id):
        if not audio_id:
            return None
        for track in manifest.audio_tracks:
            if track.id == audio_id:
                return track
        raise MediaEngineError(f"Audio track not found: {audio_id}")

    @staticmethod
    def _workspace(job):
        return Path(job.destination) / ".odm-media" / job.id

    @staticmethod
    def _notify(job, callback):
        job.touch()
        if callback:
            callback(job)
