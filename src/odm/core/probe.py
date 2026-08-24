from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from urllib.parse import unquote, unquote_to_bytes, urljoin, urlparse

from .network import NetworkConfig, NetworkError, PooledHTTPTransport
from .request_headers import merge_headers

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0 Safari/537.36"
)


@dataclass(slots=True)
class ProbeResult:
    original_url: str
    final_url: str
    filename: str
    total_size: int
    mime_type: str | None
    supports_range: bool
    resumable: bool
    http_status: int
    etag: str | None
    last_modified: str | None
    content_disposition: str | None
    server: str | None


class ProbeError(RuntimeError):
    pass


class URLProbe:
    def __init__(self, timeout: float = 20.0, user_agent: str = DEFAULT_USER_AGENT, network_config: NetworkConfig | None = None):
        self.timeout = timeout
        self.user_agent = user_agent
        self.network_config = network_config or NetworkConfig()

    def probe(self, url: str, request_headers: dict[str, str] | None = None, referrer: str = "") -> ProbeResult:
        self._validate_url(url)
        transport = PooledHTTPTransport(timeout=self.timeout, max_connections=4, config=self.network_config)
        try:
            head_result = None
            try: head_result = self._probe_head(transport, url, request_headers, referrer)
            except ProbeError: pass
            try: range_result = self._probe_range_get(transport, url, request_headers, referrer)
            except ProbeError as exc:
                if head_result is not None: return head_result
                raise exc
            if head_result is None: return range_result
            size = range_result.total_size or head_result.total_size
            return ProbeResult(
                original_url=url,
                final_url=range_result.final_url or head_result.final_url,
                filename=range_result.filename or head_result.filename,
                total_size=size,
                mime_type=range_result.mime_type or head_result.mime_type,
                supports_range=range_result.supports_range,
                resumable=range_result.supports_range and size > 0,
                http_status=range_result.http_status,
                etag=range_result.etag or head_result.etag,
                last_modified=range_result.last_modified or head_result.last_modified,
                content_disposition=range_result.content_disposition or head_result.content_disposition,
                server=range_result.server or head_result.server,
            )
        finally:
            transport.close()

    def _base_headers(self, request_headers: dict[str, str] | None, referrer: str) -> dict[str, str]:
        return merge_headers({"User-Agent": self.user_agent, "Accept": "*/*"}, request_headers, referrer=referrer)

    def _probe_head(self, transport, url, request_headers, referrer):
        response = None
        try:
            response = transport.request("HEAD", url, headers=self._base_headers(request_headers, referrer))
            if response.status >= 400: raise ProbeError(f"Unable to inspect URL: HTTP {response.status}")
            return self._build_result(url, response)
        except NetworkError as exc:
            raise ProbeError(str(exc)) from exc
        finally:
            if response is not None: response.close()

    def _probe_range_get(self, transport, url, request_headers, referrer):
        headers = self._base_headers(request_headers, referrer); headers["Range"] = "bytes=0-0"
        response = None
        try:
            response = transport.request("GET", url, headers=headers)
            if response.status >= 400:
                message = f"Unable to inspect URL: HTTP {response.status}"
                if response.status == 401: message += " Unauthorized"
                elif response.status == 407: message += " Proxy Authentication Required"
                raise ProbeError(message)
            return self._build_result(url, response)
        except NetworkError as exc:
            raise ProbeError(str(exc)) from exc
        finally:
            if response is not None: response.close()

    def _build_result(self, original_url: str, response) -> ProbeResult:
        headers = response.headers
        final_url = urljoin(original_url, response.geturl() or original_url)
        status = int(response.status)
        disposition = headers.get("Content-Disposition")
        filename = self._extract_filename(final_url, disposition)
        length = headers.get("Content-Length")
        total_size = int(length) if length and str(length).isdigit() else 0
        content_range = headers.get("Content-Range")
        if content_range:
            match = re.search(r"/(\d+)$", str(content_range))
            if match: total_size = int(match.group(1))
        supports_range = status == 206 and bool(content_range)
        content_type = headers.get("Content-Type")
        mime_type = str(content_type).split(";",1)[0].strip() if content_type else None
        return ProbeResult(original_url, final_url, filename, total_size, mime_type, supports_range, supports_range and total_size > 0, status, headers.get("ETag"), headers.get("Last-Modified"), disposition, headers.get("Server"))

    @staticmethod
    def _extract_filename(final_url: str, content_disposition: str | None) -> str:
        if content_disposition:
            match = re.search(r"filename\*\s*=\s*([^']*)'[^']*'([^;]+)", content_disposition, flags=re.IGNORECASE)
            if match:
                charset = match.group(1).strip() or "utf-8"
                encoded = match.group(2).strip().strip('"')
                try:
                    value = unquote_to_bytes(encoded).decode(charset, errors="replace")
                    if value: return Path(value).name
                except LookupError: pass
            match = re.search(r'filename\s*=\s*"([^\"]+)"', content_disposition, flags=re.IGNORECASE)
            if match: return Path(match.group(1)).name
            match = re.search(r"filename\s*=\s*([^;]+)", content_disposition, flags=re.IGNORECASE)
            if match: return Path(match.group(1).strip().strip('"')).name
        parsed = urlparse(final_url)
        return Path(unquote(parsed.path)).name or "download.bin"

    @staticmethod
    def _validate_url(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}: raise ProbeError("Only HTTP and HTTPS URLs are supported.")
        if not parsed.netloc: raise ProbeError("Invalid URL.")
