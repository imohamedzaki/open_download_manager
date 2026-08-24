from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import re
from threading import Event
from time import monotonic, sleep

import urllib3

from .adaptive import build_adaptive_segments, effective_connection_count
from .bandwidth import BandwidthLimiter
from .checksum import ChecksumMismatch, normalize_algorithm, verify_file
from .download_task import DownloadSegment, DownloadTask
from .file_safety import InsufficientDiskSpace, can_preallocate, ensure_disk_space
from .network import NetworkConfig, NetworkError, PooledHTTPTransport
from .probe import DEFAULT_USER_AGENT, URLProbe
from .request_headers import merge_headers
from .resume import ResumeStore
from .retry import RetryPolicy
from .segment import build_segments
from .speed_tracker import SpeedTracker


class DownloadError(RuntimeError): pass
class DownloadInterrupted(DownloadError): pass
class DownloadCancelled(DownloadError): pass
class RangeNotSupported(DownloadError): pass
class RemoteFileChanged(DownloadError): pass


class HTTPStatusError(DownloadError):
    def __init__(self, status: int, message: str = ""):
        self.status = int(status)
        super().__init__(message or f"HTTP {self.status}")


@dataclass(slots=True)
class ProgressSnapshot:
    downloaded_bytes: int
    total_bytes: int
    progress: float
    speed_bytes_per_second: float
    average_speed_bytes_per_second: float
    eta_seconds: float | None
    active_connections: int = 0
    completed_segments: int = 0
    total_segments: int = 0


class Downloader:
    def __init__(
        self, chunk_size=256*1024, timeout=30.0, max_retries=5, connections=8,
        user_agent=DEFAULT_USER_AGENT, speed_limit_bps=0, *, network_config=None,
        adaptive_connections=True, preallocate_output=True, verify_resume_identity=True,
    ):
        self.chunk_size = max(16*1024, int(chunk_size))
        self.timeout = float(timeout)
        self.max_retries = max(0, int(max_retries))
        self.connections = max(1, min(32, int(connections)))
        self.user_agent = user_agent
        self.network_config = network_config or NetworkConfig()
        self.adaptive_connections = bool(adaptive_connections)
        self.preallocate_output = bool(preallocate_output)
        self.verify_resume_identity = bool(verify_resume_identity)
        self.probe_service = URLProbe(self.timeout, self.user_agent, self.network_config)
        self.transport = PooledHTTPTransport(timeout=self.timeout, max_connections=self.connections, config=self.network_config)
        self.resume_store = ResumeStore()
        self.bandwidth = BandwidthLimiter(speed_limit_bps)
        self.retry_policy = RetryPolicy(max_retries=self.max_retries)

    def prepare_task(self, url, destination, request_headers=None, referrer="", source="manual", source_browser=""):
        headers = dict(request_headers or {})
        p = self.probe_service.probe(url, headers, referrer)
        return DownloadTask(
            url=url, destination=str(Path(destination)), original_url=url, final_url=p.final_url,
            filename=p.filename, mime_type=p.mime_type, total_size=p.total_size,
            supports_range=p.supports_range, resumable=p.resumable, max_connections=self.connections,
            adaptive_connections=self.adaptive_connections, preallocate_output=self.preallocate_output,
            verify_resume_identity=self.verify_resume_identity, http_status=p.http_status, etag=p.etag,
            last_modified=p.last_modified, content_disposition=p.content_disposition, server=p.server,
            max_retries=self.max_retries, auth_username=self.network_config.basic_username,
            referrer=referrer, request_headers=headers, source=source, source_browser=source_browser,
        )

    def _headers(self, task, extra=None):
        base = {"User-Agent": self.user_agent, "Accept": "*/*"}
        merged = merge_headers(base, task.request_headers, referrer=task.referrer)
        if extra: merged.update(extra)
        merged["Accept-Encoding"] = "identity"
        return merged

    def download(self, task, progress_callback=None, overwrite=False, pause_event=None, cancel_event=None):
        pause_event = pause_event or Event(); cancel_event = cancel_event or Event()
        destination = Path(task.destination); destination.mkdir(parents=True, exist_ok=True)
        try:
            if task.output_path.exists() and not overwrite:
                raise DownloadError(f"Destination file already exists: {task.output_path}.")
            if overwrite:
                task.output_path.unlink(missing_ok=True); task.single_temp_path.unlink(missing_ok=True); self.resume_store.cleanup(task)

            has_partial = task.single_temp_path.exists() or self.resume_store.has_workspace(task) or task.downloaded_size > 0
            if has_partial and task.verify_resume_identity and self.verify_resume_identity:
                self._validate_remote_identity(task)
            if task.total_size > 0:
                ensure_disk_space(destination, max(0, task.total_size - task.downloaded_size))

            segmented = task.supports_range and task.resumable and task.total_size > 0 and task.max_connections > 1
            if segmented:
                try:
                    return self._download_segmented(task, progress_callback, pause_event, cancel_event)
                except RangeNotSupported:
                    self.resume_store.cleanup(task); task.segments=[]; task.downloaded_size=0; task.effective_connections=1
                    return self._download_single(task, progress_callback, pause_event, cancel_event)
            task.effective_connections = 1
            return self._download_single(task, progress_callback, pause_event, cancel_event)
        except InsufficientDiskSpace as exc:
            raise DownloadError(str(exc)) from exc
        finally:
            self.transport.close()

    def _validate_remote_identity(self, task):
        current = self.probe_service.probe(task.final_url or task.url, task.request_headers, task.referrer)
        changes = []
        if task.total_size > 0 and current.total_size > 0 and task.total_size != current.total_size:
            changes.append(f"size changed from {task.total_size} to {current.total_size}")
        if task.etag and current.etag and task.etag != current.etag: changes.append("ETag changed")
        if task.last_modified and current.last_modified and task.last_modified != current.last_modified: changes.append("Last-Modified changed")
        if self.resume_store.has_workspace(task) and not current.supports_range: changes.append("server no longer supports byte ranges")
        if changes:
            raise RemoteFileChanged("The remote file changed since this download started: " + "; ".join(changes) + ". Restart instead of resuming.")
        task.final_url = current.final_url or task.final_url
        task.etag = current.etag or task.etag
        task.last_modified = current.last_modified or task.last_modified
        task.supports_range = current.supports_range; task.resumable = current.resumable

    @staticmethod
    def _check(pause_event, cancel_event, stop_event=None):
        if cancel_event.is_set(): raise DownloadCancelled("Download was cancelled.")
        if pause_event.is_set(): raise DownloadInterrupted("Download was paused.")
        if stop_event is not None and stop_event.is_set(): raise DownloadInterrupted("Download worker stopped.")

    def _download_segmented(self, task, callback, pause_event, cancel_event):
        task.mark_connecting(); workspace = self.resume_store.workspace_for(task); workspace.mkdir(parents=True, exist_ok=True)
        restored = self.resume_store.restore(task)
        if not restored:
            self.resume_store.cleanup(task); workspace.mkdir(parents=True, exist_ok=True)
            if task.adaptive_connections:
                task.segments, task.effective_connections = build_adaptive_segments(task, workspace, task.max_connections)
            else:
                task.segments = build_segments(task, workspace, task.max_connections)
                task.effective_connections = min(task.max_connections, len(task.segments))
            task.recalculate_downloaded_size(); self.resume_store.save(task)
        elif task.effective_connections <= 0:
            task.effective_connections = effective_connection_count(task.total_size, task.max_connections) if task.adaptive_connections else min(task.max_connections, len(task.segments))

        if all(s.completed for s in task.segments): return self._merge(task)
        task.mark_downloading(); stop=Event(); tracker=SpeedTracker(); tracker.reset(task.downloaded_size)
        workers = max(1, min(task.effective_connections or task.max_connections, sum(1 for s in task.segments if not s.completed)))
        task.effective_connections = workers
        executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="odm-range")
        futures = {executor.submit(self._download_segment, task, s, stop, pause_event, cancel_event): s for s in task.segments if not s.completed}
        last_save = monotonic()
        try:
            while futures:
                self._check(pause_event, cancel_event)
                done = [f for f in futures if f.done()]
                for f in done:
                    s = futures.pop(f)
                    try: f.result()
                    except (RangeNotSupported, DownloadInterrupted, DownloadCancelled, RemoteFileChanged): stop.set(); raise
                    except Exception as exc:
                        stop.set(); task.mark_failed(str(exc)); raise DownloadError(f"Range chunk {s.index} failed: {exc}") from exc
                downloaded = task.recalculate_downloaded_size(); current, avg = tracker.sample(downloaded)
                task.update_transfer_stats(downloaded, current, avg)
                if callback: callback(task, self._snapshot(task))
                now = monotonic()
                if now-last_save >= .75: self.resume_store.save(task); last_save=now
                if futures: sleep(.10)
        except DownloadInterrupted:
            stop.set(); task.recalculate_downloaded_size(); self.resume_store.save(task); task.mark_paused(); raise
        except DownloadCancelled:
            stop.set(); task.recalculate_downloaded_size(); self.resume_store.save(task); task.mark_cancelled(); raise
        finally:
            stop.set(); executor.shutdown(wait=True, cancel_futures=True)
        task.recalculate_downloaded_size(); self.resume_store.save(task)
        if not all(s.completed for s in task.segments): raise DownloadError("Not all range chunks completed.")
        if callback: callback(task, self._snapshot(task))
        return self._merge(task)

    def _download_segment(self, task: DownloadTask, s: DownloadSegment, stop: Event, pause_event: Event, cancel_event: Event):
        if not s.temp_file: raise DownloadError(f"Range chunk {s.index} has no temporary path.")
        part = Path(s.temp_file); part.parent.mkdir(parents=True, exist_ok=True)
        if part.exists():
            actual = part.stat().st_size
            if actual > s.size:
                with part.open("r+b") as h: h.truncate(s.size)
                actual=s.size
            with task._lock: s.downloaded_bytes=actual; s.completed=actual==s.size
        if s.completed: return
        attempt=0
        while attempt <= self.max_retries:
            self._check(pause_event, cancel_event, stop); start=s.resume_byte
            if start > s.end_byte:
                with task._lock: s.downloaded_bytes=s.size; s.completed=True; s.active=False
                return
            extra={"Range": f"bytes={start}-{s.end_byte}"}
            if task.etag: extra["If-Range"] = task.etag
            elif task.last_modified: extra["If-Range"] = task.last_modified
            response=None
            try:
                with task._lock: s.active=True; s.failed=False; s.error=None
                response = self.transport.request("GET", task.final_url or task.url, headers=self._headers(task, extra))
                status=int(response.status)
                if self.retry_policy.should_retry_status(status): raise HTTPStatusError(status)
                if status == 416:
                    if part.exists() and part.stat().st_size == s.size:
                        with task._lock: s.downloaded_bytes=s.size; s.completed=True; s.active=False
                        return
                    raise RemoteFileChanged("HTTP 416 was returned for an unfinished byte range; the remote file may have changed.")
                if status != 206: raise RangeNotSupported(f"Server returned HTTP {status} instead of 206.")
                cr = response.headers.get("Content-Range") or ""; m = re.match(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", str(cr))
                if not m or int(m.group(1)) != start: raise RangeNotSupported("Server returned an invalid Content-Range response.")
                mode="ab" if start > s.start_byte else "wb"
                with part.open(mode) as h:
                    while True:
                        self._check(pause_event, cancel_event, stop)
                        chunk=response.read(self.chunk_size)
                        if not chunk: break
                        self.bandwidth.consume(len(chunk)); h.write(chunk)
                        with task._lock: s.downloaded_bytes += len(chunk)
                        if s.downloaded_bytes > s.size: raise DownloadError(f"Range chunk {s.index} exceeded its expected size.")
                actual=part.stat().st_size
                if actual != s.size: raise DownloadError(f"Range chunk {s.index} ended early ({actual} of {s.size} bytes).")
                with task._lock: s.downloaded_bytes=actual; s.completed=True; s.active=False; s.failed=False; s.error=None
                return
            except (DownloadInterrupted, DownloadCancelled):
                with task._lock: s.active=False
                raise
            except (RangeNotSupported, RemoteFileChanged):
                with task._lock: s.active=False; s.failed=True
                raise
            except HTTPStatusError as exc:
                attempt += 1
                with task._lock: s.retry_count=attempt; s.active=False; s.failed=True; s.error=str(exc)
                if attempt > self.max_retries: raise DownloadError(f"HTTP {exc.status} persisted after {self.max_retries} retries.") from exc
                self._wait_with_control(self.retry_policy.delay(attempt, response.headers if response is not None else None), pause_event, cancel_event, stop)
            except (NetworkError, urllib3.exceptions.HTTPError, TimeoutError, OSError, DownloadError) as exc:
                attempt += 1
                with task._lock: s.retry_count=attempt; s.active=False; s.failed=True; s.error=str(exc)
                if part.exists():
                    actual=min(part.stat().st_size,s.size)
                    with task._lock: s.downloaded_bytes=actual
                if attempt > self.max_retries: raise DownloadError(f"Range chunk {s.index} failed after {self.max_retries} retries: {exc}") from exc
                self._wait_with_control(self.retry_policy.delay(attempt), pause_event, cancel_event, stop)
            finally:
                if response is not None: response.close()

    def _download_single(self, task, callback, pause_event, cancel_event):
        task.mark_connecting(); temp=task.single_temp_path; resume=temp.stat().st_size if temp.exists() else 0; attempt=0
        if task.total_size > 0 and resume == task.total_size:
            temp.replace(task.output_path); self._verify_and_complete(task); return task.output_path
        while attempt <= self.max_retries:
            self._check(pause_event, cancel_event); extra={}; mode="wb"
            if resume > 0 and task.resumable:
                extra["Range"] = f"bytes={resume}-"; mode="ab"
                if task.etag: extra["If-Range"] = task.etag
                elif task.last_modified: extra["If-Range"] = task.last_modified
            elif resume > 0: temp.unlink(missing_ok=True); resume=0
            response=None
            try:
                response=self.transport.request("GET", task.final_url or task.url, headers=self._headers(task, extra)); status=int(response.status)
                if self.retry_policy.should_retry_status(status): raise HTTPStatusError(status)
                if status == 416:
                    if task.total_size > 0 and resume == task.total_size:
                        temp.replace(task.output_path); self._verify_and_complete(task); return task.output_path
                    raise RemoteFileChanged("HTTP 416 was returned while resuming; the remote file may have changed.")
                if status >= 400: raise HTTPStatusError(status)
                if resume > 0 and status != 206: resume=0; mode="wb"
                task.http_status=status; task.mark_downloading(); tracker=SpeedTracker(); tracker.reset(resume); downloaded=resume; last=monotonic()
                with temp.open(mode) as h:
                    while True:
                        self._check(pause_event, cancel_event); chunk=response.read(self.chunk_size)
                        if not chunk: break
                        self.bandwidth.consume(len(chunk)); h.write(chunk); downloaded += len(chunk); now=monotonic()
                        if now-last >= .2:
                            current,avg=tracker.sample(downloaded); task.update_transfer_stats(downloaded,current,avg)
                            if callback: callback(task,self._snapshot(task))
                            last=now
                if task.total_size > 0 and downloaded != task.total_size: raise DownloadError(f"Download ended early ({downloaded} of {task.total_size} bytes).")
                task.output_path.unlink(missing_ok=True); temp.replace(task.output_path); self._verify_and_complete(task)
                if callback: callback(task,self._snapshot(task))
                return task.output_path
            except DownloadInterrupted: task.mark_paused(); raise
            except DownloadCancelled: task.mark_cancelled(); raise
            except RemoteFileChanged: raise
            except HTTPStatusError as exc:
                attempt += 1; task.retry_count=attempt
                if attempt > self.max_retries or not self.retry_policy.should_retry_status(exc.status): task.mark_failed(str(exc)); raise DownloadError(str(exc)) from exc
                self._wait_with_control(self.retry_policy.delay(attempt, response.headers if response is not None else None), pause_event, cancel_event)
            except (NetworkError, urllib3.exceptions.HTTPError, TimeoutError, OSError, DownloadError) as exc:
                attempt += 1; task.retry_count=attempt
                if temp.exists(): resume=temp.stat().st_size; task.downloaded_size=resume
                if attempt > self.max_retries: task.mark_failed(str(exc)); raise DownloadError(f"Download failed after {self.max_retries} retries: {exc}") from exc
                self._wait_with_control(self.retry_policy.delay(attempt), pause_event, cancel_event)
            finally:
                if response is not None: response.close()
        raise DownloadError("Download failed.")

    def _merge(self, task):
        task.mark_merging(); assembling=Path(f"{task.output_path}.assembling"); assembling.unlink(missing_ok=True)
        preallocate = task.preallocate_output and self.preallocate_output and task.total_size > 0 and can_preallocate(task.destination, task.total_size)
        with assembling.open("w+b" if preallocate else "wb") as out:
            if preallocate: out.truncate(task.total_size); out.seek(0)
            for s in sorted(task.segments, key=lambda x:x.index):
                part=Path(s.temp_file or "")
                if not part.exists() or part.stat().st_size != s.size: raise DownloadError(f"Cannot assemble range chunk {s.index}: missing or wrong size.")
                with part.open("rb") as src:
                    while True:
                        chunk=src.read(4*1024*1024)
                        if not chunk: break
                        out.write(chunk)
        size=assembling.stat().st_size
        if task.total_size > 0 and size != task.total_size: raise DownloadError(f"Assembled file failed size verification ({size} of {task.total_size} bytes).")
        task.output_path.unlink(missing_ok=True); assembling.replace(task.output_path); self._verify_and_complete(task); self.resume_store.cleanup(task); return task.output_path

    def _verify_and_complete(self, task):
        task.mark_verifying(); actual_size=task.output_path.stat().st_size
        if task.total_size > 0 and actual_size != task.total_size: raise DownloadError(f"Final file size verification failed ({actual_size} of {task.total_size} bytes).")
        algorithm=normalize_algorithm(task.checksum_algorithm); expected=task.checksum_expected.strip()
        if algorithm and expected:
            result=verify_file(task.output_path,algorithm,expected); task.checksum_actual=result.actual
            if not result.matched:
                task.checksum_status="mismatch"; raise ChecksumMismatch(f"{algorithm.upper()} checksum mismatch. Expected {result.expected}; received {result.actual}.")
            task.checksum_status="verified"
        else: task.checksum_status="not-requested"
        task.mark_completed()

    def _wait_with_control(self, seconds, pause_event, cancel_event, stop_event=None):
        deadline=monotonic()+max(0.0,seconds)
        while monotonic() < deadline:
            self._check(pause_event,cancel_event,stop_event); sleep(min(.1,max(0.0,deadline-monotonic())))

    @staticmethod
    def _snapshot(task):
        return ProgressSnapshot(task.downloaded_size,task.total_size,task.progress,task.speed,task.average_speed,task.eta_seconds,task.active_connections,task.completed_connections,len(task.segments))
