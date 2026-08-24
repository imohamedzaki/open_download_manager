from __future__ import annotations

import argparse
from pathlib import Path
import time

from odm.storage.database import Database

from .ffmpeg import available as ffmpeg_available, version_line
from .manager import MediaManager


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="odm-media",
        description="Analyze and download non-protected HLS/DASH media manifests.",
    )
    sub = root.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze")
    analyze.add_argument("url")

    download = sub.add_parser("download")
    download.add_argument("url")
    download.add_argument("-o", "--output", default="downloads")
    download.add_argument("--name", default="")
    download.add_argument("--variant", default="")
    download.add_argument("--audio", default="")
    download.add_argument("-c", "--connections", type=int, default=8)
    download.add_argument("--database", default="odm.db")
    return root


def main() -> None:
    args = parser().parse_args()
    database = Database(getattr(args, "database", "odm.db"))
    manager = MediaManager(database)
    manifest = manager.analyze(args.url)

    if args.command == "analyze":
        print(f"Format: {manifest.format.value.upper()}")
        print(f"Type: {manifest.raw_type}")
        print(f"Duration: {manifest.duration_seconds or 'Unknown'}")
        print("Variants:")
        for variant in manifest.variants:
            print(f"  {variant.id}: {variant.label} | {variant.codecs}")
        if manifest.audio_tracks:
            print("Audio tracks:")
            for track in manifest.audio_tracks:
                print(f"  {track.id}: {track.label} | {track.codecs}")
        print(version_line())
        return

    name = args.name or manifest.title or "media"
    job = manager.start(
        manifest,
        destination=Path(args.output),
        output_name=name,
        variant_id=args.variant,
        audio_id=args.audio,
        connections=args.connections,
    )
    print(f"Media job: {job.id}")

    while True:
        current = database.load_media_job(job.id)
        if current is None:
            raise SystemExit("Media job disappeared from the database.")
        print(
            f"\r{current.status.value:12} {current.progress:6.2f}% "
            f"{current.segments_done}/{current.segments_total} segments",
            end="",
            flush=True,
        )
        if current.status.value in {"completed", "failed", "cancelled"}:
            print()
            if current.status.value == "completed":
                print(f"Completed: {current.output_path}")
                return
            raise SystemExit(current.error_message or current.status.value)
        time.sleep(0.5)


if __name__ == "__main__":
    main()
