from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UpdateInfo:
    current_version: str
    latest_version: str | None = None
    download_url: str | None = None
    release_notes_url: str | None = None

    @property
    def update_available(self) -> bool:
        return bool(
            self.latest_version
            and self.latest_version != self.current_version
        )
