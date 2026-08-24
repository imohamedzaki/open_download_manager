from __future__ import annotations

from pathlib import Path
from threading import Event, RLock, Thread

from .engine import MediaCancelled, MediaEngine, MediaEngineError
from .models import MediaJob, MediaJobStatus, MediaManifest


class MediaRuntime:
    def __init__(self, job: MediaJob):
        self.job = job
        self.cancel_event = Event()
        self.thread: Thread | None = None


class MediaManager:
    def __init__(self, database):
        self.database = database
        self.engine = MediaEngine()
        self._lock = RLock()
        self._runtime: dict[str, MediaRuntime] = {}

    def analyze(self, url: str, headers: dict[str, str] | None = None) -> MediaManifest:
        return self.engine.analyze(url, headers)

    def start(
        self,
        manifest: MediaManifest,
        *,
        destination: str | Path,
        output_name: str,
        variant_id: str = "",
        audio_id: str = "",
        connections: int = 8,
        headers: dict[str, str] | None = None,
    ) -> MediaJob:
        job = MediaJob(
            manifest_url=manifest.url,
            destination=str(destination),
            format=manifest.format,
            title=manifest.title,
            output_name=output_name,
            variant_id=variant_id,
            audio_id=audio_id,
            connections=max(1, min(32, int(connections))),
            status=MediaJobStatus.QUEUED,
        )
        self.database.save_media_job(job)

        runtime = MediaRuntime(job)
        thread = Thread(
            target=self._run,
            args=(runtime, manifest, headers or {}),
            name=f"odm-media-{job.id[:8]}",
            daemon=True,
        )
        runtime.thread = thread
        with self._lock:
            self._runtime[job.id] = runtime
        thread.start()
        return job

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            runtime = self._runtime.get(job_id)
            if runtime:
                runtime.cancel_event.set()
                return True
        job = self.database.load_media_job(job_id)
        if job and job.status not in {MediaJobStatus.COMPLETED, MediaJobStatus.FAILED}:
            job.status = MediaJobStatus.CANCELLED
            self.database.save_media_job(job)
            return True
        return False

    def active_count(self) -> int:
        with self._lock:
            return sum(
                1 for runtime in self._runtime.values()
                if runtime.thread and runtime.thread.is_alive()
            )

    def _run(self, runtime: MediaRuntime, manifest: MediaManifest, headers: dict[str, str]) -> None:
        job = runtime.job
        try:
            self.engine.download(
                job,
                manifest,
                variant_id=job.variant_id,
                audio_id=job.audio_id,
                headers=headers,
                progress_callback=self.database.save_media_job,
                cancel_event=runtime.cancel_event,
            )
            self.database.save_media_job(job)
        except MediaCancelled as exc:
            job.status = MediaJobStatus.CANCELLED
            job.error_message = str(exc)
            self.database.save_media_job(job)
        except Exception as exc:
            job.status = MediaJobStatus.FAILED
            job.error_message = str(exc)
            self.database.save_media_job(job)
        finally:
            with self._lock:
                self._runtime.pop(job.id, None)
