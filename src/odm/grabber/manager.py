from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
from threading import Event
from uuid import uuid4

from odm.core.download_task import DownloadPriority
from odm.core.network import NetworkConfig
from .crawler import DEFAULT_RESOURCE_EXTENSIONS, GrabberCrawler, GrabberOptions


class GrabberManager:
    def __init__(self, database, download_manager=None):
        self.database = database
        self.download_manager = download_manager

    def create_project(
        self,
        *,
        name: str,
        start_url: str,
        destination: str = "downloads",
        max_depth: int = 2,
        max_pages: int = 100,
        same_domain: bool = True,
        respect_robots: bool = True,
        extensions=None,
        include_patterns=None,
        exclude_patterns=None,
    ) -> dict:
        project = {
            "id": str(uuid4()),
            "name": str(name or "Grabber Project").strip() or "Grabber Project",
            "start_url": str(start_url or "").strip(),
            "destination": str(destination or "downloads"),
            "max_depth": max(0, min(10, int(max_depth))),
            "max_pages": max(1, min(10000, int(max_pages))),
            "same_domain": bool(same_domain),
            "respect_robots": bool(respect_robots),
            "extensions": sorted({str(x).lower().lstrip('.') for x in (extensions or DEFAULT_RESOURCE_EXTENSIONS) if str(x).strip()}),
            "include_patterns": [str(x).strip() for x in (include_patterns or []) if str(x).strip()],
            "exclude_patterns": [str(x).strip() for x in (exclude_patterns or []) if str(x).strip()],
            "status": "new",
            "pages_scanned": 0,
            "resources_found": 0,
            "error_message": "",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }
        if not project["start_url"].startswith(("http://", "https://")):
            raise ValueError("Start URL must be HTTP or HTTPS.")
        self.database.save_grabber_project(project)
        return project

    def scan_project(self, project_id: str, progress_callback=None, cancel_event: Event | None = None):
        project = self.database.load_grabber_project(project_id)
        if project is None:
            raise KeyError(f"Grabber project not found: {project_id}")
        project["status"] = "scanning"
        project["error_message"] = ""
        project["updated_at"] = datetime.now().isoformat()
        self.database.save_grabber_project(project)
        self.database.clear_grabber_resources(project_id)

        network = NetworkConfig()
        if self.download_manager is not None:
            network = self.download_manager._network_config()

        options = GrabberOptions(
            start_url=project["start_url"],
            max_depth=project["max_depth"],
            max_pages=project["max_pages"],
            same_domain=bool(project["same_domain"]),
            respect_robots=bool(project["respect_robots"]),
            resource_extensions=set(project["extensions"]),
            include_patterns=list(project["include_patterns"]),
            exclude_patterns=list(project["exclude_patterns"]),
        )
        crawler = GrabberCrawler(options, network)
        try:
            result = crawler.crawl(progress_callback=progress_callback, cancel_event=cancel_event)
            rows = [
                {
                    "url": item.url,
                    "source_page": item.source_page,
                    "filename": item.filename,
                    "extension": item.extension,
                    "resource_type": item.resource_type,
                }
                for item in result.resources
            ]
            self.database.add_grabber_resources(project_id, rows)
            project["pages_scanned"] = result.pages_scanned
            project["resources_found"] = len(rows)
            project["status"] = "cancelled" if (cancel_event and cancel_event.is_set()) else "completed"
            project["error_message"] = "\n".join(result.errors[:20])
            project["updated_at"] = datetime.now().isoformat()
            self.database.save_grabber_project(project)
            return project, rows, result.errors
        except Exception as exc:
            project["status"] = "failed"
            project["error_message"] = str(exc)
            project["updated_at"] = datetime.now().isoformat()
            self.database.save_grabber_project(project)
            raise

    def queue_resources(self, resource_ids, *, auto_start=True, connections=8):
        if self.download_manager is None:
            raise RuntimeError("DownloadManager is required to queue resources.")
        created = []
        errors = []
        for resource_id in resource_ids:
            resource = self.database.grabber_resource(resource_id)
            if resource is None:
                continue
            project = self.database.load_grabber_project(resource["project_id"])
            if project is None:
                continue
            try:
                task = self.download_manager.add_download(
                    resource["url"],
                    project["destination"],
                    connections,
                    DownloadPriority.NORMAL,
                    auto_start,
                    0,
                    f"Grabber: {project['name']}",
                    {"Referer": resource["source_page"]} if resource["source_page"] else {},
                    resource["source_page"],
                    "grabber",
                    "",
                    resource["filename"],
                    auto_category=True,
                )
                self.database.mark_grabber_resource_queued(resource_id, task.id)
                created.append(task)
            except Exception as exc:
                errors.append((resource["url"], str(exc)))
        return created, errors

    def export_project_urls(self, project_id: str, path: str | Path) -> Path:
        from .batch import export_urls
        rows = self.database.list_grabber_resources(project_id)
        return export_urls([row["url"] for row in rows], path)
