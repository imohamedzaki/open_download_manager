from __future__ import annotations

from collections.abc import Mapping

# Headers controlled by the downloader itself or unsafe to replay verbatim.
BLOCKED_HEADERS = {
    "host",
    "content-length",
    "connection",
    "range",
    "if-range",
    "accept-encoding",
    "proxy-authorization",
    "transfer-encoding",
}

SENSITIVE_HEADERS = {
    "cookie",
    "authorization",
    "proxy-authorization",
}


def sanitize_request_headers(headers: Mapping[str, object] | None) -> dict[str, str]:
    if not headers:
        return {}

    result: dict[str, str] = {}

    for raw_name, raw_value in headers.items():
        name = str(raw_name).strip()
        value = str(raw_value).strip()

        if not name or not value:
            continue

        if name.lower() in BLOCKED_HEADERS:
            continue

        # Avoid pathological values being written into requests / SQLite.
        if len(name) > 128 or len(value) > 65536:
            continue

        result[name] = value

    return result


def persistent_headers(headers: Mapping[str, object] | None) -> dict[str, str]:
    """Return the subset safe to persist in SQLite.

    Browser cookies and Authorization values are intentionally ephemeral in
    Phase 6. They are used by the active ODM process but are not written to
    disk in plaintext.
    """

    sanitized = sanitize_request_headers(headers)
    return {
        key: value
        for key, value in sanitized.items()
        if key.lower() not in SENSITIVE_HEADERS
    }


def sensitive_headers(headers: Mapping[str, object] | None) -> dict[str, str]:
    sanitized = sanitize_request_headers(headers)
    return {
        key: value
        for key, value in sanitized.items()
        if key.lower() in SENSITIVE_HEADERS
    }


def merge_headers(
    defaults: Mapping[str, str] | None,
    captured: Mapping[str, object] | None,
    *,
    referrer: str | None = None,
) -> dict[str, str]:
    result = dict(defaults or {})
    result.update(sanitize_request_headers(captured))

    if referrer and not any(key.lower() == "referer" for key in result):
        result["Referer"] = referrer

    # Disable transparent compression because byte ranges and file sizes are
    # defined against the identity representation.
    result["Accept-Encoding"] = "identity"

    return result
