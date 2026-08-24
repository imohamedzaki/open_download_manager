from __future__ import annotations

from dataclasses import dataclass
import base64
from urllib.parse import quote, urlsplit, urlunsplit

import certifi
import urllib3
from urllib3.util import Retry, Timeout


class NetworkError(RuntimeError):
    pass


@dataclass(slots=True)
class NetworkConfig:
    proxy_url: str = ""
    proxy_username: str = ""
    proxy_password: str = ""
    basic_username: str = ""
    basic_password: str = ""


class PooledHTTPTransport:
    """Connection-pooled HTTP transport with HTTP/HTTPS and SOCKS proxies."""

    def __init__(self, *, timeout: float = 30.0, max_connections: int = 8, config: NetworkConfig | None = None):
        self.timeout = float(timeout)
        self.max_connections = max(1, min(64, int(max_connections)))
        self.config = config or NetworkConfig()
        common = {
            "cert_reqs": "CERT_REQUIRED",
            "ca_certs": certifi.where(),
            "maxsize": self.max_connections,
            "block": True,
        }
        proxy = self.config.proxy_url.strip()
        if proxy.lower().startswith(("socks4://", "socks4a://", "socks5://", "socks5h://")):
            try:
                from urllib3.contrib.socks import SOCKSProxyManager
            except Exception as exc:
                raise NetworkError("SOCKS proxy support requires PySocks. Run: pip install PySocks") from exc
            self.pool = SOCKSProxyManager(self._proxy_with_credentials(proxy), **common)
        elif proxy:
            proxy_headers = None
            if self.config.proxy_username:
                proxy_headers = urllib3.make_headers(proxy_basic_auth=f"{self.config.proxy_username}:{self.config.proxy_password}")
            self.pool = urllib3.ProxyManager(proxy, proxy_headers=proxy_headers, **common)
        else:
            self.pool = urllib3.PoolManager(**common)

        self.redirect_retry = Retry(
            total=2,
            connect=2,
            read=0,
            redirect=5,
            status=0,
            backoff_factor=0,
            raise_on_status=False,
        )

    def request(self, method: str, url: str, *, headers: dict[str, str] | None = None):
        request_headers = dict(headers or {})
        if self.config.basic_username and not any(key.lower() == "authorization" for key in request_headers):
            raw = f"{self.config.basic_username}:{self.config.basic_password}".encode("utf-8")
            request_headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")
        try:
            return self.pool.request(
                method.upper(),
                url,
                headers=request_headers,
                preload_content=False,
                redirect=True,
                retries=self.redirect_retry,
                timeout=Timeout(connect=self.timeout, read=self.timeout),
            )
        except urllib3.exceptions.SSLError as exc:
            raise NetworkError(f"TLS verification failed: {exc}") from exc
        except urllib3.exceptions.ProxyError as exc:
            raise NetworkError(f"Proxy connection failed: {exc}") from exc
        except urllib3.exceptions.HTTPError as exc:
            raise NetworkError(f"Network request failed: {exc}") from exc

    def close(self) -> None:
        try:
            self.pool.clear()
        except Exception:
            pass

    def _proxy_with_credentials(self, proxy: str) -> str:
        if not self.config.proxy_username:
            return proxy
        parsed = urlsplit(proxy)
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        user = quote(self.config.proxy_username, safe="")
        password = quote(self.config.proxy_password, safe="")
        return urlunsplit((parsed.scheme, f"{user}:{password}@{host}{port}", parsed.path, parsed.query, parsed.fragment))
