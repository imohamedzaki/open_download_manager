from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import shutil
import sqlite3
import ssl
import sys

import certifi

from odm import __version__
from .paths import database_path, data_root, logs_root, crash_root


@dataclass(slots=True)
class HealthCheck:
    name: str
    ok: bool
    detail: str

    def to_dict(self) -> dict:
        return asdict(self)


def run_health_checks() -> list[HealthCheck]:
    checks: list[HealthCheck] = []

    root = data_root()
    checks.append(
        HealthCheck(
            "data_root",
            root.exists() and root.is_dir(),
            str(root),
        )
    )

    try:
        probe = root / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        checks.append(HealthCheck("data_root_writable", True, str(root)))
    except Exception as exc:
        checks.append(HealthCheck("data_root_writable", False, str(exc)))

    db_path = database_path()
    try:
        with sqlite3.connect(db_path) as db:
            db.execute("PRAGMA quick_check")
            result = db.execute("PRAGMA quick_check").fetchone()[0]
        checks.append(HealthCheck("sqlite", result == "ok", f"{db_path} • {result}"))
    except Exception as exc:
        checks.append(HealthCheck("sqlite", False, str(exc)))

    try:
        cafile = certifi.where()
        ctx = ssl.create_default_context(cafile=cafile)
        checks.append(HealthCheck("tls_ca_bundle", Path(cafile).exists(), cafile))
    except Exception as exc:
        checks.append(HealthCheck("tls_ca_bundle", False, str(exc)))

    checks.append(
        HealthCheck(
            "ffmpeg",
            shutil.which("ffmpeg") is not None,
            shutil.which("ffmpeg") or "not installed (optional)",
        )
    )

    checks.append(
        HealthCheck(
            "python",
            sys.version_info >= (3, 12),
            sys.version.split()[0],
        )
    )

    checks.append(
        HealthCheck(
            "version",
            __version__ == "1.0.0",
            __version__,
        )
    )

    return checks


def all_required_ok(checks: list[HealthCheck]) -> bool:
    optional = {"ffmpeg"}
    return all(item.ok for item in checks if item.name not in optional)
