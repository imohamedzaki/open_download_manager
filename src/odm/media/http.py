from __future__ import annotations

import ssl
from urllib.request import Request, urlopen

import certifi


class MediaHttpClient:
    def __init__(self, timeout: float = 30.0, user_agent: str | None = None):
        self.timeout = timeout
        self.user_agent = user_agent or (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0 Safari/537.36"
        )
        self.context = ssl.create_default_context(cafile=certifi.where())

    def fetch_bytes(self, url: str, headers: dict[str, str] | None = None) -> tuple[bytes, dict[str, str], str]:
        request_headers = {
            "User-Agent": self.user_agent,
            "Accept": "*/*",
            "Accept-Encoding": "identity",
        }
        request_headers.update(headers or {})

        request = Request(url, headers=request_headers, method="GET")
        with urlopen(request, timeout=self.timeout, context=self.context) as response:
            data = response.read()
            response_headers = {k.lower(): v for k, v in response.headers.items()}
            return data, response_headers, response.geturl()

    def fetch_text(self, url: str, headers: dict[str, str] | None = None) -> tuple[str, dict[str, str], str]:
        data, response_headers, final_url = self.fetch_bytes(url, headers)
        content_type = response_headers.get("content-type", "")
        charset = "utf-8"
        if "charset=" in content_type.lower():
            charset = content_type.lower().split("charset=", 1)[1].split(";", 1)[0].strip()
        try:
            text = data.decode(charset, errors="strict")
        except (LookupError, UnicodeDecodeError):
            text = data.decode("utf-8", errors="replace")
        return text, response_headers, final_url
