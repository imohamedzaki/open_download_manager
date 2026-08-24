from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from fnmatch import fnmatch
from html.parser import HTMLParser
from pathlib import Path
from threading import Event
from typing import Callable
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from odm.core.network import NetworkConfig, PooledHTTPTransport


DEFAULT_RESOURCE_EXTENSIONS = {
    "zip", "rar", "7z", "tar", "gz", "bz2", "xz", "iso",
    "exe", "msi", "msix", "appx", "dmg", "pkg", "deb", "rpm",
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "epub",
    "mp4", "mkv", "webm", "mov", "avi", "wmv", "m4v", "flv",
    "mp3", "m4a", "aac", "flac", "wav", "ogg", "opus",
    "m3u8", "mpd", "jpg", "jpeg", "png", "gif", "webp", "svg",
}
PAGE_EXTENSIONS = {"", "html", "htm", "php", "asp", "aspx", "jsp", "cfm"}


@dataclass(slots=True)
class GrabberOptions:
    start_url: str
    max_depth: int = 2
    max_pages: int = 100
    same_domain: bool = True
    respect_robots: bool = True
    resource_extensions: set[str] = field(
        default_factory=lambda: set(DEFAULT_RESOURCE_EXTENSIONS)
    )
    include_patterns: list[str] = field(default_factory=list)
    exclude_patterns: list[str] = field(default_factory=list)
    timeout: float = 20.0
    max_html_bytes: int = 4 * 1024 * 1024
    user_agent: str = "OpenDownloadManager/0.11 (+local desktop grabber)"


@dataclass(slots=True)
class GrabberResource:
    url: str
    source_page: str
    filename: str
    extension: str
    resource_type: str


@dataclass(slots=True)
class CrawlResult:
    pages_scanned: int
    resources: list[GrabberResource]
    errors: list[str]


class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs):
        values = dict(attrs)
        tag = tag.lower()
        if tag == "a" and values.get("href"):
            self.urls.append((values["href"], "link"))
        elif tag in {"img", "script", "video", "audio", "source"} and values.get("src"):
            self.urls.append((values["src"], tag))
        elif tag == "link" and values.get("href"):
            self.urls.append((values["href"], "asset"))


class GrabberCrawler:
    def __init__(self, options: GrabberOptions, network_config: NetworkConfig | None = None):
        self.options = options
        self.network_config = network_config or NetworkConfig()
        self.transport = PooledHTTPTransport(
            timeout=options.timeout,
            max_connections=4,
            config=self.network_config,
        )
        self._robots: dict[str, RobotFileParser | None] = {}

    def close(self):
        self.transport.close()

    def crawl(
        self,
        progress_callback: Callable[[int, int, str], None] | None = None,
        cancel_event: Event | None = None,
    ) -> CrawlResult:
        cancel_event = cancel_event or Event()
        start = self._normalize(self.options.start_url)
        if not start:
            raise ValueError("Grabber start URL must be a valid HTTP/HTTPS URL.")

        origin_host = (urlsplit(start).hostname or "").lower()
        queue = deque([(start, 0)])
        visited: set[str] = set()
        resources: dict[str, GrabberResource] = {}
        errors: list[str] = []

        try:
            while queue and len(visited) < max(1, self.options.max_pages):
                if cancel_event.is_set():
                    break

                page_url, depth = queue.popleft()
                if page_url in visited or depth > self.options.max_depth:
                    continue
                if self.options.same_domain and not self._same_domain(page_url, origin_host):
                    continue
                if not self._allowed_by_patterns(page_url, page=True):
                    continue
                if self.options.respect_robots and not self._robots_allowed(page_url):
                    continue

                visited.add(page_url)
                if progress_callback:
                    progress_callback(len(visited), len(resources), page_url)

                try:
                    response = self.transport.request(
                        "GET",
                        page_url,
                        headers={
                            "User-Agent": self.options.user_agent,
                            "Accept": "text/html,application/xhtml+xml,*/*;q=0.5",
                            "Accept-Encoding": "identity",
                        },
                    )
                    try:
                        if int(response.status) >= 400:
                            errors.append(f"HTTP {response.status}: {page_url}")
                            continue
                        content_type = str(response.headers.get("Content-Type", "")).lower()
                        if "text/html" not in content_type and "application/xhtml" not in content_type:
                            # A starting/direct URL may itself be a downloadable resource.
                            resource = self._resource(page_url, page_url, "direct")
                            if resource:
                                resources.setdefault(resource.url, resource)
                            continue
                        data = response.read(self.options.max_html_bytes + 1)
                    finally:
                        response.release_conn()
                    if len(data) > self.options.max_html_bytes:
                        errors.append(f"Skipped oversized HTML page: {page_url}")
                        continue
                    text = data.decode(self._charset(content_type), errors="replace")
                except Exception as exc:
                    errors.append(f"{page_url}: {exc}")
                    continue

                parser = _LinkParser()
                try:
                    parser.feed(text)
                except Exception as exc:
                    errors.append(f"HTML parse warning for {page_url}: {exc}")

                for raw_url, source_type in parser.urls:
                    absolute = self._normalize(urljoin(page_url, raw_url))
                    if not absolute:
                        continue
                    if self.options.same_domain and not self._same_domain(absolute, origin_host):
                        continue

                    resource = self._resource(absolute, page_url, source_type)
                    if resource is not None:
                        resources.setdefault(resource.url, resource)
                        continue

                    if depth < self.options.max_depth and self._looks_like_page(absolute):
                        if absolute not in visited and self._allowed_by_patterns(absolute, page=True):
                            queue.append((absolute, depth + 1))
        finally:
            self.close()

        if progress_callback:
            progress_callback(len(visited), len(resources), "")
        return CrawlResult(len(visited), list(resources.values()), errors)

    def _resource(self, url: str, source_page: str, source_type: str) -> GrabberResource | None:
        ext = self._extension(url)
        if ext not in self.options.resource_extensions:
            return None
        if self.options.respect_robots and not self._robots_allowed(url):
            return None
        if not self._allowed_by_patterns(url, page=False):
            return None
        filename = Path(unquote(urlsplit(url).path)).name or "download"
        return GrabberResource(
            url=url,
            source_page=source_page,
            filename=filename,
            extension=ext,
            resource_type=self._resource_type(ext, source_type),
        )

    def _allowed_by_patterns(self, url: str, *, page: bool) -> bool:
        excludes = [p.strip() for p in self.options.exclude_patterns if p.strip()]
        if any(fnmatch(url, p) or p in url for p in excludes):
            return False
        includes = [p.strip() for p in self.options.include_patterns if p.strip()]
        # Include filters apply to resources only; page traversal stays broad enough
        # to discover matching resources deeper in the site.
        if not page and includes:
            return any(fnmatch(url, p) or p in url for p in includes)
        return True

    def _robots_allowed(self, url: str) -> bool:
        parsed = urlsplit(url)
        root = f"{parsed.scheme}://{parsed.netloc}"
        if root not in self._robots:
            parser = RobotFileParser()
            parser.set_url(root + "/robots.txt")
            try:
                response = self.transport.request(
                    "GET",
                    root + "/robots.txt",
                    headers={"User-Agent": self.options.user_agent},
                )
                try:
                    if response.status >= 400:
                        self._robots[root] = None
                    else:
                        body = response.read(512 * 1024).decode("utf-8", errors="replace")
                        parser.parse(body.splitlines())
                        self._robots[root] = parser
                finally:
                    response.release_conn()
            except Exception:
                self._robots[root] = None
        parser = self._robots[root]
        return True if parser is None else bool(parser.can_fetch(self.options.user_agent, url))

    @staticmethod
    def _normalize(value: str) -> str:
        value = str(value or "").strip()
        if not value.startswith(("http://", "https://")):
            return ""
        try:
            parsed = urlsplit(value)
        except Exception:
            return ""
        if not parsed.netloc:
            return ""
        return urlunsplit((parsed.scheme.lower(), parsed.netloc, parsed.path or "/", parsed.query, ""))

    @staticmethod
    def _same_domain(url: str, host: str) -> bool:
        current = (urlsplit(url).hostname or "").lower()
        return current == host or current.endswith("." + host)

    @staticmethod
    def _extension(url: str) -> str:
        name = Path(unquote(urlsplit(url).path)).name
        return Path(name).suffix.lower().lstrip(".")

    @classmethod
    def _looks_like_page(cls, url: str) -> bool:
        return cls._extension(url) in PAGE_EXTENSIONS

    @staticmethod
    def _charset(content_type: str) -> str:
        marker = "charset="
        if marker in content_type:
            value = content_type.split(marker, 1)[1].split(";", 1)[0].strip().strip('"')
            if value:
                return value
        return "utf-8"

    @staticmethod
    def _resource_type(ext: str, source_type: str) -> str:
        if ext in {"mp4", "mkv", "webm", "mov", "avi", "wmv", "m4v", "flv"}:
            return "Video"
        if ext in {"mp3", "m4a", "aac", "flac", "wav", "ogg", "opus"}:
            return "Audio"
        if ext in {"m3u8", "mpd"}:
            return "Manifest"
        if ext in {"jpg", "jpeg", "png", "gif", "webp", "svg"}:
            return "Image"
        if ext in {"zip", "rar", "7z", "tar", "gz", "bz2", "xz", "iso"}:
            return "Archive"
        if ext in {"exe", "msi", "msix", "appx", "dmg", "pkg", "deb", "rpm"}:
            return "Program"
        if ext in {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "epub"}:
            return "Document"
        return source_type.title() if source_type else "Other"
