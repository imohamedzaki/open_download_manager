from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import random


@dataclass(slots=True)
class RetryPolicy:
    max_retries: int = 5
    base_delay: float = 0.5
    maximum_delay: float = 20.0
    jitter: float = 0.20
    retry_statuses: set[int] = field(default_factory=lambda: {408, 425, 429, 500, 502, 503, 504})

    def should_retry_status(self, status: int) -> bool:
        return int(status) in self.retry_statuses

    def delay(self, attempt: int, headers=None) -> float:
        retry_after = None
        if headers is not None:
            try:
                retry_after = headers.get("Retry-After")
            except Exception:
                pass
        parsed = self._parse_retry_after(retry_after)
        if parsed is not None:
            return min(self.maximum_delay, max(0.0, parsed))
        value = min(self.maximum_delay, self.base_delay * (2 ** max(0, attempt - 1)))
        if self.jitter <= 0:
            return value
        spread = value * self.jitter
        return max(0.0, value + random.uniform(-spread, spread))

    @staticmethod
    def _parse_retry_after(value: object) -> float | None:
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        if text.isdigit():
            return float(text)
        try:
            when = parsedate_to_datetime(text)
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
        except Exception:
            return None
