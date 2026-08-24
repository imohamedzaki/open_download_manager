from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import statistics
import time

from odm.core.downloader import Downloader


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("-o", "--output", default="downloads")
    parser.add_argument("-c", "--connections", type=int, default=8)
    parser.add_argument("-n", "--runs", type=int, default=3)
    args = parser.parse_args()

    durations = []
    sizes = []

    for run in range(1, args.runs + 1):
        downloader = Downloader(connections=args.connections)
        task = downloader.prepare_task(args.url, args.output)

        started = time.perf_counter()
        path = downloader.download(task, overwrite=True)
        elapsed = time.perf_counter() - started

        size = path.stat().st_size
        durations.append(elapsed)
        sizes.append(size)

        print(
            f"Run {run}: {size:,} bytes in {elapsed:.2f}s "
            f"({size / max(elapsed, 1e-9) / 1024 / 1024:.2f} MiB/s)"
        )

    print()
    print(f"Mean duration: {statistics.mean(durations):.2f}s")
    print(f"Median duration: {statistics.median(durations):.2f}s")
    print(f"Mean size: {statistics.mean(sizes):,.0f} bytes")


if __name__ == "__main__":
    main()
