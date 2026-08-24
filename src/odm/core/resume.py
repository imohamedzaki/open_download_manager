from __future__ import annotations

import hashlib, json, shutil
from pathlib import Path
from .download_task import DownloadSegment, DownloadTask

MANIFEST_VERSION = 3
SUPPORTED_MANIFEST_VERSIONS = {2, 3}


class ResumeStore:
    def workspace_for(self, task: DownloadTask) -> Path:
        digest = hashlib.sha256(task.original_url.encode("utf-8")).hexdigest()[:12]
        name = self._safe_name(task.filename or "download")
        return Path(task.destination) / ".odm" / f"{name}.{digest}.odm"

    def manifest_path_for(self, task: DownloadTask) -> Path:
        return self.workspace_for(task) / "manifest.json"

    def has_workspace(self, task: DownloadTask) -> bool:
        return self.manifest_path_for(task).exists()

    def save(self, task: DownloadTask) -> None:
        workspace = self.workspace_for(task); workspace.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": MANIFEST_VERSION,
            "url": task.original_url,
            "final_url": task.final_url,
            "filename": task.filename,
            "total_size": task.total_size,
            "etag": task.etag,
            "last_modified": task.last_modified,
            "max_connections": task.max_connections,
            "effective_connections": task.effective_connections,
            "adaptive_connections": task.adaptive_connections,
            "segments": [
                {"index": s.index, "start_byte": s.start_byte, "end_byte": s.end_byte,
                 "downloaded_bytes": s.downloaded_bytes, "temp_file": s.temp_file,
                 "completed": s.completed, "retry_count": s.retry_count}
                for s in task.segments
            ],
        }
        manifest = self.manifest_path_for(task); tmp = manifest.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8"); tmp.replace(manifest)

    def restore(self, task: DownloadTask) -> bool:
        manifest = self.manifest_path_for(task)
        if not manifest.exists(): return False
        try: payload = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): return False
        if not self._compatible(task, payload): return False
        restored = []
        for raw in payload.get("segments", []):
            s = DownloadSegment(index=int(raw["index"]), start_byte=int(raw["start_byte"]), end_byte=int(raw["end_byte"]), temp_file=str(raw["temp_file"]), retry_count=int(raw.get("retry_count", 0)))
            part = Path(s.temp_file)
            if part.exists():
                actual = part.stat().st_size
                if actual > s.size:
                    with part.open("r+b") as h: h.truncate(s.size)
                    actual = s.size
                s.downloaded_bytes = actual; s.completed = actual == s.size
            restored.append(s)
        if not restored: return False
        restored.sort(key=lambda s: s.index)
        cursor = 0
        for s in restored:
            if s.start_byte != cursor: return False
            cursor = s.end_byte + 1
        if cursor != task.total_size: return False
        task.segments = restored
        task.effective_connections = max(1, int(payload.get("effective_connections") or payload.get("max_connections") or task.max_connections))
        task.recalculate_downloaded_size()
        return True

    def cleanup(self, task: DownloadTask) -> None:
        workspace = self.workspace_for(task)
        if workspace.exists(): shutil.rmtree(workspace, ignore_errors=True)
        parent = workspace.parent
        try:
            if parent.exists() and not any(parent.iterdir()): parent.rmdir()
        except OSError: pass

    def _compatible(self, task: DownloadTask, payload: dict) -> bool:
        if payload.get("version") not in SUPPORTED_MANIFEST_VERSIONS or payload.get("url") != task.original_url: return False
        if int(payload.get("total_size", -1)) != task.total_size: return False
        if task.etag and payload.get("etag") and task.etag != payload.get("etag"): return False
        if task.last_modified and payload.get("last_modified") and task.last_modified != payload.get("last_modified"): return False
        return True

    @staticmethod
    def _safe_name(name: str) -> str:
        forbidden = '<>:"/\\|?*'
        result = ''.join('_' if c in forbidden else c for c in name).strip(' .')
        return result[:180] or 'download'
