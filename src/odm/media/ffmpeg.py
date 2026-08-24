from __future__ import annotations

from pathlib import Path
import shutil
import subprocess


class FFmpegError(RuntimeError):
    pass


def executable() -> str | None:
    return shutil.which("ffmpeg")


def available() -> bool:
    return executable() is not None


def version_line() -> str:
    exe = executable()
    if not exe:
        return "FFmpeg not found"
    try:
        result = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return (result.stdout or result.stderr).splitlines()[0]
    except Exception:
        return "FFmpeg available"


def remux(input_path: str | Path, output_path: str | Path) -> Path:
    exe = executable()
    if not exe:
        raise FFmpegError("FFmpeg is not installed or is not available on PATH.")

    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    command = [
        exe,
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-i", str(input_path),
        "-c", "copy",
        str(output_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise FFmpegError((result.stderr or "FFmpeg remux failed").strip())
    return output_path


def merge_av(video_path: str | Path, audio_path: str | Path, output_path: str | Path) -> Path:
    exe = executable()
    if not exe:
        raise FFmpegError(
            "This DASH selection has separate audio/video tracks. Install FFmpeg and ensure ffmpeg is on PATH to merge them."
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    command = [
        exe,
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-i", str(video_path),
        "-i", str(audio_path),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c", "copy",
        "-shortest",
        str(output_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise FFmpegError((result.stderr or "FFmpeg merge failed").strip())
    return output_path
