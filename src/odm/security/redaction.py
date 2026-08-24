from __future__ import annotations

SENSITIVE_HEADERS = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
}


def redact_headers(headers: dict[str, str] | None) -> dict[str, str]:
    if not headers:
        return {}

    result: dict[str, str] = {}

    for key, value in headers.items():
        if key.lower() in SENSITIVE_HEADERS:
            result[key] = "<redacted>"
        else:
            result[key] = value

    return result


def redact_url(url: str) -> str:
    # Keep URL intact except credentials embedded in authority.
    from urllib.parse import urlsplit, urlunsplit

    parts = urlsplit(url)

    if parts.username is None and parts.password is None:
        return url

    host = parts.hostname or ""
    if parts.port:
        host += f":{parts.port}"

    safe_netloc = f"<redacted>@{host}"

    return urlunsplit(
        (
            parts.scheme,
            safe_netloc,
            parts.path,
            parts.query,
            parts.fragment,
        )
    )
