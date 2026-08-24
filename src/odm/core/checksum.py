from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

ALIASES = {"sha-256": "sha256", "sha_256": "sha256", "sha-1": "sha1", "sha_1": "sha1", "sha-512": "sha512", "sha_512": "sha512"}
SUPPORTED = {"md5", "sha1", "sha256", "sha512"}


class ChecksumMismatch(RuntimeError):
    pass


@dataclass(slots=True)
class ChecksumResult:
    algorithm: str
    expected: str
    actual: str
    matched: bool


def normalize_algorithm(value: str) -> str:
    value = ALIASES.get(str(value or "").strip().lower(), str(value or "").strip().lower())
    if value and value not in SUPPORTED:
        raise ValueError("Unsupported checksum algorithm. Use MD5, SHA1, SHA256 or SHA512.")
    return value


def normalize_digest(value: str) -> str:
    return "".join(c for c in str(value or "").strip().lower() if c in "0123456789abcdef")


def file_checksum(path: str | Path, algorithm: str, chunk_size: int = 4 * 1024 * 1024) -> str:
    algorithm = normalize_algorithm(algorithm)
    if not algorithm:
        raise ValueError("Checksum algorithm is required.")
    digest = hashlib.new(algorithm)
    with Path(path).open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_file(path: str | Path, algorithm: str, expected: str) -> ChecksumResult:
    algorithm = normalize_algorithm(algorithm)
    expected_value = normalize_digest(expected)
    if not algorithm or not expected_value:
        raise ValueError("Both checksum algorithm and expected digest are required.")
    actual = file_checksum(path, algorithm)
    return ChecksumResult(algorithm, expected_value, actual, actual == expected_value)
