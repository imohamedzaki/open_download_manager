from __future__ import annotations

from pathlib import Path
from threading import Event, RLock, Thread
from time import monotonic, sleep

from odm.storage.database import Database

from .download_task import DownloadPriority, DownloadStatus, DownloadTask
from .downloader import DownloadCancelled, DownloadError, DownloadInterrupted, Downloader
from .file_safety import unique_filename
from .categories import routed_destination
from .network import NetworkConfig
from .request_headers import sanitize_request_headers, sensitive_headers
from .resume import ResumeStore


class RuntimeDownload:
    def __init__(self, task: DownloadTask):
        self.task = task
        self.pause_event = Event()
        self.cancel_event = Event()
        self.thread: Thread | None = None


class DownloadManager:
    """Application-level download controller used by both CLI and GUI."""

    def __init__(self, database_path='odm.db', max_active_downloads=3, global_speed_limit_bps=0):
        self.database = Database(database_path)
        self.max_active_downloads = max(1, int(max_active_downloads))
        self.global_speed_limit_bps = max(0, int(global_speed_limit_bps))

        self.proxy_url = ''
        self.proxy_username = ''
        self.proxy_password = ''
        self.default_adaptive_connections = True
        self.default_preallocate_output = True
        self.default_verify_resume_identity = True
        self.category_routing_enabled = False
        self.category_destinations: dict[str, str] = {}

        self._lock = RLock()
        self._runtime: dict[str, RuntimeDownload] = {}
        self._scheduler_stop = Event()
        self._scheduler_thread: Thread | None = None

        # Passwords and sensitive browser headers are deliberately session-only.
        self._ephemeral_headers: dict[str, dict[str, str]] = {}
        self._ephemeral_passwords: dict[str, str] = {}

        self._recover_stale_states()

    def configure_network(self, proxy_url='', proxy_username='', proxy_password='') -> None:
        self.proxy_url = str(proxy_url or '').strip()
        self.proxy_username = str(proxy_username or '').strip()
        self.proxy_password = str(proxy_password or '')

    def configure_category_routing(self, enabled=False, mapping=None) -> None:
        self.category_routing_enabled = bool(enabled)
        self.category_destinations = {
            str(k): str(v)
            for k, v in (mapping or {}).items()
            if str(v or '').strip()
        }

    def configure_engine_defaults(self, *, adaptive_connections=True, preallocate_output=True, verify_resume_identity=True) -> None:
        self.default_adaptive_connections = bool(adaptive_connections)
        self.default_preallocate_output = bool(preallocate_output)
        self.default_verify_resume_identity = bool(verify_resume_identity)

    def _network_config(self, *, basic_username='', basic_password='') -> NetworkConfig:
        return NetworkConfig(
            proxy_url=self.proxy_url,
            proxy_username=self.proxy_username,
            proxy_password=self.proxy_password,
            basic_username=str(basic_username or ''),
            basic_password=str(basic_password or ''),
        )

    def _recover_stale_states(self) -> None:
        active = {DownloadStatus.CONNECTING, DownloadStatus.DOWNLOADING, DownloadStatus.MERGING, DownloadStatus.VERIFYING}
        for task in self.database.list_tasks():
            if task.status in active:
                task.mark_paused()
                self.database.save_task(task)

    def add_download(
        self,
        url,
        destination='downloads',
        connections=8,
        priority=DownloadPriority.NORMAL,
        auto_start=True,
        speed_limit_bps=0,
        description='',
        request_headers=None,
        referrer='',
        source='manual',
        source_browser='',
        suggested_filename='',
        *,
        adaptive_connections=None,
        preallocate_output=None,
        verify_resume_identity=None,
        checksum_algorithm='',
        checksum_expected='',
        auth_username='',
        auth_password='',
        auto_category=False,
    ):
        clean_headers = sanitize_request_headers(request_headers)
        adaptive = self.default_adaptive_connections if adaptive_connections is None else bool(adaptive_connections)
        preallocate = self.default_preallocate_output if preallocate_output is None else bool(preallocate_output)
        verify_identity = self.default_verify_resume_identity if verify_resume_identity is None else bool(verify_resume_identity)
        connections = max(1, min(32, int(connections)))

        network = self._network_config(basic_username=auth_username, basic_password=auth_password)
        downloader = Downloader(
            connections=connections,
            network_config=network,
            adaptive_connections=adaptive,
            preallocate_output=preallocate,
            verify_resume_identity=verify_identity,
        )
        task = downloader.prepare_task(url, destination, clean_headers, referrer, source, source_browser)

        if auto_category and self.category_routing_enabled:
            task.destination = str(routed_destination(task.filename, destination, self.category_destinations))

        if suggested_filename:
            candidate = str(suggested_filename).replace('\\', '/').rsplit('/', 1)[-1].strip()
            if candidate and candidate not in {'.', '..'} and len(candidate) <= 255:
                task.filename = candidate

        if auto_category and self.category_routing_enabled:
            task.destination = str(routed_destination(task.filename, destination, self.category_destinations))

        # Avoid destructive collisions without requiring an overwrite prompt.
        task.filename = unique_filename(task.destination, task.filename)
        task.max_connections = connections
        task.priority = priority
        task.speed_limit_bps = max(0, int(speed_limit_bps))
        task.description = str(description or '')
        task.adaptive_connections = adaptive
        task.preallocate_output = preallocate
        task.verify_resume_identity = verify_identity
        task.checksum_algorithm = str(checksum_algorithm or '').strip().lower()
        task.checksum_expected = str(checksum_expected or '').strip()
        task.auth_username = str(auth_username or '').strip()
        task.queue_position = self.database.next_queue_position()
        task.status = DownloadStatus.QUEUED if auto_start else DownloadStatus.PAUSED

        secrets = sensitive_headers(clean_headers)
        if secrets:
            self._ephemeral_headers[task.id] = secrets
        if auth_password:
            self._ephemeral_passwords[task.id] = str(auth_password)

        self.database.save_task(task)
        if auto_start:
            self.start_scheduler()
        return task

    def add_browser_capture(
        self,payload:dict,*,destination='downloads',connections=8,auto_start=True,
        priority=DownloadPriority.NORMAL,suggested_filename='',adaptive_connections=None,
        preallocate_output=None,verify_resume_identity=None,checksum_algorithm='',
        checksum_expected='',auth_username='',auth_password='',auto_category=True,
    ):
        url = str(payload.get('url', '')).strip()
        if not url.startswith(('http://', 'https://')):
            raise ValueError('Browser capture did not contain a valid HTTP/HTTPS URL.')
        headers = payload.get('headers') if isinstance(payload.get('headers'), dict) else {}
        cookie = str(payload.get('cookie', '') or '').strip()
        if cookie:
            headers = dict(headers); headers['Cookie'] = cookie
        user_agent = str(payload.get('user_agent', '') or '').strip()
        if user_agent:
            headers = dict(headers); headers['User-Agent'] = user_agent
        referrer = str(payload.get('referrer') or payload.get('page_url') or '').strip()
        browser = str(payload.get('browser', '') or '').strip()
        suggested = str(suggested_filename or payload.get('filename') or payload.get('suggested_filename') or '').strip()
        description = f"Captured from {browser or 'browser'}" + (f" • {referrer}" if referrer else '')
        return self.add_download(
            url, destination, connections, priority, auto_start,
            0, description, headers, referrer, 'browser', browser, suggested,
            adaptive_connections=adaptive_connections,preallocate_output=preallocate_output,
            verify_resume_identity=verify_resume_identity,checksum_algorithm=checksum_algorithm,
            checksum_expected=checksum_expected,auth_username=auth_username,
            auth_password=auth_password,auto_category=auto_category,
        )

    def add_discovered_resource(self, resource, *, destination='downloads', connections=8, auto_start=True):
        if not isinstance(resource, dict):
            raise ValueError('Invalid browser resource.')
        url = str(resource.get('url', '') or '').strip()
        if not url.startswith(('http://', 'https://')):
            raise ValueError('Resource does not contain an HTTP/HTTPS URL.')
        page_url = str(resource.get('page_url', '') or '').strip()
        browser = str(resource.get('source_browser', '') or '').strip()
        filename = str(resource.get('filename', '') or '').strip()
        headers = {'Referer': page_url} if page_url else {}
        description = 'Discovered browser resource' + (f" • {resource.get('resource_type')}" if resource.get('resource_type') else '')
        task = self.add_download(
            url, destination, connections, DownloadPriority.NORMAL, auto_start,
            0, description, headers, page_url, 'browser-resource', browser, filename,
            auto_category=True,
        )
        if resource.get('id'):
            try:
                self.database.mark_browser_resource_downloaded(int(resource['id']), task.id)
            except Exception:
                pass
        return task

    def redownload(self, identifier, *, auto_start=True):
        source = self._require(identifier)
        headers = dict(source.request_headers or {})
        return self.add_download(
            source.original_url or source.url,
            source.destination,
            source.max_connections,
            source.priority,
            auto_start,
            source.speed_limit_bps,
            source.description,
            headers,
            source.referrer,
            source.source or 'redownload',
            source.source_browser,
            source.filename,
            adaptive_connections=source.adaptive_connections,
            preallocate_output=source.preallocate_output,
            verify_resume_identity=source.verify_resume_identity,
            checksum_algorithm=source.checksum_algorithm,
            checksum_expected=source.checksum_expected,
            auth_username=source.auth_username,
        )

    def list_downloads(self): return self.database.list_tasks()
    def get_download(self, identifier): return self.database.load_task(identifier)

    def start(self, identifier):
        task = self._require(identifier)
        if task.status != DownloadStatus.COMPLETED:
            task.status = DownloadStatus.QUEUED
            task.error_message = None
            task.touch()
            self.database.save_task(task)
            self.start_scheduler()
        return task

    def pause(self, identifier):
        task = self._require(identifier)
        with self._lock:
            runtime = self._runtime.get(task.id)
            if runtime:
                runtime.pause_event.set()
            else:
                task.mark_paused(); self.database.save_task(task)
        return self._require(task.id)

    def resume(self, identifier): return self.start(identifier)

    def cancel(self, identifier):
        task = self._require(identifier)
        with self._lock:
            runtime = self._runtime.get(task.id)
            if runtime:
                runtime.cancel_event.set()
            else:
                task.mark_cancelled(); self.database.save_task(task)
        return self._require(task.id)

    def retry(self, identifier):
        task = self._require(identifier)
        task.retry_count = 0
        task.error_message = None
        task.status = DownloadStatus.QUEUED
        task.touch()
        self.database.save_task(task)
        self.start_scheduler()
        return task

    def remove(self, identifier, delete_files=False):
        task = self._require(identifier)
        with self._lock:
            if task.id in self._runtime:
                raise RuntimeError('Cannot remove an active download. Stop it first.')
        self._ephemeral_headers.pop(task.id, None)
        self._ephemeral_passwords.pop(task.id, None)
        if delete_files:
            task.output_path.unlink(missing_ok=True)
            task.single_temp_path.unlink(missing_ok=True)
            ResumeStore().cleanup(task)
        return self.database.delete_task(task.id)

    def update_properties(
        self, identifier, *, connections=None, priority=None, speed_limit_bps=None,
        description=None, adaptive_connections=None, preallocate_output=None,
        verify_resume_identity=None, checksum_algorithm=None, checksum_expected=None,
        auth_username=None, auth_password=None,
    ):
        task = self._require(identifier)
        if task.id in self.active_ids() and connections is not None:
            raise RuntimeError('Pause the download before changing the connection count.')
        if connections is not None: task.max_connections = max(1, min(32, int(connections)))
        if priority is not None: task.priority = priority
        if speed_limit_bps is not None: task.speed_limit_bps = max(0, int(speed_limit_bps))
        if description is not None: task.description = str(description)
        if adaptive_connections is not None: task.adaptive_connections = bool(adaptive_connections)
        if preallocate_output is not None: task.preallocate_output = bool(preallocate_output)
        if verify_resume_identity is not None: task.verify_resume_identity = bool(verify_resume_identity)
        if checksum_algorithm is not None: task.checksum_algorithm = str(checksum_algorithm).strip().lower()
        if checksum_expected is not None: task.checksum_expected = str(checksum_expected).strip()
        if auth_username is not None: task.auth_username = str(auth_username).strip()
        if auth_password is not None:
            if auth_password: self._ephemeral_passwords[task.id] = str(auth_password)
            else: self._ephemeral_passwords.pop(task.id, None)
        task.touch()
        self.database.save_task(task)
        return task

    def move_queue(self, identifier, direction): return self.database.move_queue(identifier, direction)
    def set_global_speed_limit(self, bps): self.global_speed_limit_bps = max(0, int(bps))

    def active_count(self):
        with self._lock:
            return sum(1 for r in self._runtime.values() if r.thread and r.thread.is_alive())

    def active_ids(self):
        with self._lock:
            return [i for i, r in self._runtime.items() if r.thread and r.thread.is_alive()]

    def pause_all(self):
        with self._lock:
            for runtime in self._runtime.values(): runtime.pause_event.set()
        for task in self.database.list_tasks():
            if task.status in {DownloadStatus.QUEUED, DownloadStatus.WAITING}:
                task.mark_paused(); self.database.save_task(task)

    def cancel_all(self):
        with self._lock:
            for runtime in self._runtime.values(): runtime.cancel_event.set()

    def start_scheduler(self):
        with self._lock:
            if self._scheduler_thread and self._scheduler_thread.is_alive(): return
            self._scheduler_stop.clear()
            self._scheduler_thread = Thread(target=self._scheduler_loop, name='odm-queue-scheduler', daemon=True)
            self._scheduler_thread.start()

    def stop_scheduler(self):
        self._scheduler_stop.set()
        thread = self._scheduler_thread
        if thread and thread.is_alive(): thread.join(timeout=2)

    def process_due_schedules(self):
        created = []
        for schedule in self.database.due_schedules():
            try:
                task = self.add_download(
                    schedule['url'], schedule['destination'], schedule['connections'],
                    DownloadPriority(schedule['priority']), True,
                )
                self.database.mark_schedule_started(schedule['id'], 'started')
                created.append(task)
            except Exception:
                self.database.mark_schedule_started(schedule['id'], 'failed')
        return created

    def shutdown(self, pause_active=True, timeout=5.0):
        self.stop_scheduler()
        with self._lock:
            runtimes = list(self._runtime.values())
            for runtime in runtimes:
                (runtime.pause_event if pause_active else runtime.cancel_event).set()
        deadline = monotonic() + max(0.0, timeout)
        for runtime in runtimes:
            if runtime.thread and runtime.thread.is_alive():
                runtime.thread.join(timeout=max(0.0, deadline - monotonic()))

    def _scheduler_loop(self):
        while not self._scheduler_stop.is_set():
            free = self.max_active_downloads - self.active_count()
            if free > 0:
                for task in self.database.queued_tasks()[:free]:
                    with self._lock:
                        if task.id in self._runtime: continue
                    self._launch(task)
            sleep(.25)

    def _launch(self, task):
        if task.id in self._ephemeral_headers:
            task.request_headers.update(self._ephemeral_headers[task.id])
        runtime = RuntimeDownload(task)
        runtime.thread = Thread(target=self._run, args=(runtime,), name=f'odm-download-{task.id[:8]}', daemon=True)
        with self._lock:
            self._runtime[task.id] = runtime
        runtime.thread.start()

    def _run(self, runtime):
        task = runtime.task
        limit = task.speed_limit_bps if task.speed_limit_bps > 0 else self.global_speed_limit_bps
        password = self._ephemeral_passwords.get(task.id, '')
        network = self._network_config(basic_username=task.auth_username, basic_password=password)
        downloader = Downloader(
            max_retries=task.max_retries,
            connections=task.max_connections,
            speed_limit_bps=limit,
            network_config=network,
            adaptive_connections=task.adaptive_connections,
            preallocate_output=task.preallocate_output,
            verify_resume_identity=task.verify_resume_identity,
        )
        try:
            downloader.download(
                task,
                progress_callback=lambda current, snapshot: self.database.save_task(current),
                pause_event=runtime.pause_event,
                cancel_event=runtime.cancel_event,
            )
            self.database.save_task(task)
        except DownloadInterrupted:
            task.mark_paused(); self.database.save_task(task)
        except DownloadCancelled:
            task.mark_cancelled(); self.database.save_task(task)
        except Exception as exc:
            task.mark_failed(str(exc)); self.database.save_task(task)
        finally:
            if task.status in {DownloadStatus.COMPLETED, DownloadStatus.CANCELLED}:
                self._ephemeral_headers.pop(task.id, None)
                self._ephemeral_passwords.pop(task.id, None)
            with self._lock:
                self._runtime.pop(task.id, None)

    def _require(self, identifier):
        task = self.database.load_task(identifier)
        if task is None:
            raise KeyError(f'Download not found: {identifier}')
        if task.id in self._ephemeral_headers:
            task.request_headers.update(self._ephemeral_headers[task.id])
        return task
