from __future__ import annotations

from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit


class BatchPatternError(ValueError):
    pass


def normalize_url(url: str) -> str:
    value = str(url or "").strip()
    if not value:
        return ""
    if not value.startswith(("http://", "https://")):
        return ""
    try:
        parsed = urlsplit(value)
    except Exception:
        return ""
    if not parsed.netloc:
        return ""
    return urlunsplit((parsed.scheme.lower(), parsed.netloc, parsed.path, parsed.query, ""))


def deduplicate_urls(urls) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw in urls:
        url = normalize_url(raw)
        if not url or url in seen:
            continue
        seen.add(url)
        result.append(url)
    return result


def parse_url_text(text: str) -> list[str]:
    candidates: list[str] = []
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Support one URL per line and plain whitespace-separated URL lists.
        matches = re.findall(r"https?://[^\s<>\"']+", line)
        if matches:
            candidates.extend(matches)
        else:
            candidates.append(line)
    return deduplicate_urls(candidates)


def import_urls(path: str | Path) -> list[str]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    return parse_url_text(p.read_text(encoding="utf-8", errors="replace"))


def export_urls(urls, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    values = deduplicate_urls(urls)
    p.write_text("\n".join(values) + ("\n" if values else ""), encoding="utf-8")
    return p


def expand_numbered_pattern(
    template: str,
    start: int,
    end: int,
    *,
    step: int = 1,
    width: int = 0,
    limit: int = 10000,
) -> list[str]:
    """Expand numbered batch URLs.

    Supported placeholders:
      - https://host/file{num}.zip
      - https://host/file{num:03d}.zip
      - https://host/file###.zip  (width inferred from # count)

    `width` only affects `{num}`. A format specifier such as `{num:04d}` wins.
    """
    template = str(template or "").strip()
    if not template:
        raise BatchPatternError("URL template is required.")
    if step == 0:
        raise BatchPatternError("Step cannot be zero.")
    if start < end and step < 0:
        raise BatchPatternError("Step must be positive for an ascending range.")
    if start > end and step > 0:
        raise BatchPatternError("Step must be negative for a descending range.")

    hash_match = re.search(r"(#{1,12})", template)
    has_num = "{num" in template
    if not has_num and not hash_match:
        raise BatchPatternError("Template must contain {num}, {num:03d}, or a ### placeholder.")

    if hash_match and not has_num:
        inferred = len(hash_match.group(1))
        token = hash_match.group(1)
        template = template.replace(token, "{num:" + f"0{inferred}d" + "}", 1)

    stop = end + (1 if step > 0 else -1)
    numbers = list(range(int(start), int(stop), int(step)))
    if len(numbers) > max(1, int(limit)):
        raise BatchPatternError(f"Batch expansion exceeds the safety limit of {limit:,} URLs.")

    urls = []
    for number in numbers:
        try:
            if "{num:" in template:
                value = template.format(num=number)
            else:
                formatted = f"{number:0{max(0, int(width))}d}" if width else str(number)
                value = template.replace("{num}", formatted)
        except Exception as exc:
            raise BatchPatternError(f"Invalid numbered URL template: {exc}") from exc
        normalized = normalize_url(value)
        if not normalized:
            raise BatchPatternError(f"Generated value is not a valid HTTP/HTTPS URL: {value}")
        urls.append(normalized)
    return deduplicate_urls(urls)
