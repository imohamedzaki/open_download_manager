from __future__ import annotations

import json
import sys

from .health import all_required_ok, run_health_checks


def main() -> None:
    checks = run_health_checks()

    print("Open Download Manager 1.0.0 — Release Health Check")
    print("=" * 56)

    for item in checks:
        marker = "PASS" if item.ok else "FAIL"
        print(f"[{marker}] {item.name}: {item.detail}")

    if not all_required_ok(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
