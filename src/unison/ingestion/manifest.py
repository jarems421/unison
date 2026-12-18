"""Immutable feed provenance manifests and vintage guards (docs/research/03-london-data.md)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


@dataclass(frozen=True)
class FeedArtifactRecord:
    logical_name: str
    path: str
    sha256: str
    size_bytes: int
    recorded_at_utc: str
    source_url: str
    licence: str
    valid_from: str | None = None
    valid_until: str | None = None


def sha256_file(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def record_artifact(
    logical_name: str,
    path: Path,
    source_url: str,
    licence: str,
    expected_sha256: str | None = None,
    min_year: int = 2025,
    valid_from: str | None = None,
    valid_until: str | None = None,
) -> FeedArtifactRecord:
    if not path.exists() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Missing or empty feed artifact: {path}")
    digest = sha256_file(path)
    if expected_sha256 and digest != expected_sha256:
        raise ValueError(
            f"Checksum mismatch for {logical_name}: expected {expected_sha256}, got {digest}"
        )
    if valid_from and int(valid_from[:4]) < min_year:
        raise ValueError(
            f"Stale feed vintage rejected for {logical_name}: valid_from={valid_from} (< {min_year})"
        )
    return FeedArtifactRecord(
        logical_name=logical_name,
        path=str(path.name),
        sha256=digest,
        size_bytes=path.stat().st_size,
        recorded_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        source_url=source_url,
        licence=licence,
        valid_from=valid_from,
        valid_until=valid_until,
    )


def dump_manifest(records: list[FeedArtifactRecord], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "unison.manifest.v1",
        "artifacts": [asdict(r) for r in records],
    }
    destination.write_text(json.dumps(payload, indent=2), encoding="utf-8")
