"""Resumable, checksummed download of the public data sets.

Every file is written to ``<name>.part`` and renamed only after its size and checksum match the
manifest in ``data/sources``. Interrupted downloads continue with an HTTP range request.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

CHUNK = 1 << 20
RESERVE_BYTES = 6 * 1024**3  # never fill the disk below this


class ChecksumError(RuntimeError):
    """The downloaded bytes are not the published bytes."""


class DiskError(RuntimeError):
    """Not enough free disk for this file."""


@dataclass(frozen=True)
class RemoteFile:
    name: str
    size: int
    url: str
    algorithm: str
    digest: str


def load_manifest(path: Path) -> list[RemoteFile]:
    files = []
    for f in json.loads(path.read_text(encoding="utf-8"))["files"]:
        algorithm = "md5" if "md5" in f else "sha256"
        files.append(RemoteFile(f["name"], int(f["bytes"]), f["url"], algorithm, f[algorithm]))
    return files


def digest_of(path: Path, algorithm: str) -> str:
    h = hashlib.new(algorithm, usedforsecurity=False)
    with path.open("rb") as fh:
        while block := fh.read(CHUNK):
            h.update(block)
    return h.hexdigest()


def verified(path: Path, remote: RemoteFile) -> bool:
    return (
        path.exists()
        and path.stat().st_size == remote.size
        and digest_of(path, remote.algorithm) == remote.digest
    )


def fetch(
    remote: RemoteFile,
    folder: Path,
    client: httpx.Client,
    *,
    retries: int = 12,
    sleep: Callable[[float], None] = time.sleep,
    reserve: int = RESERVE_BYTES,
) -> Path:
    """Download one file, resuming a partial one. Returns the verified path."""
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / Path(remote.name).name  # .name defeats any path in the manifest
    if verified(final, remote):
        return final
    part = final.with_name(final.name + ".part")
    for attempt in range(retries):
        have = part.stat().st_size if part.exists() else 0
        if have > remote.size:
            part.unlink()
            have = 0
        if shutil.disk_usage(folder).free - (remote.size - have) < reserve:
            raise DiskError(f"{remote.name}: not enough free disk")
        if have == remote.size and part.exists():
            break
        try:
            headers = {"Range": f"bytes={have}-"} if have else {}
            with client.stream("GET", remote.url, headers=headers, follow_redirects=True) as r:
                r.raise_for_status()
                mode = "ab" if have and r.status_code == 206 else "wb"
                with part.open(mode) as out:
                    for block in r.iter_bytes(CHUNK):
                        out.write(block)
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            print(f"  retry {attempt + 1}: {type(exc).__name__}", file=sys.stderr, flush=True)
            sleep(min(60, 2**attempt))
    if not verified(part, remote):
        size = part.stat().st_size if part.exists() else 0
        if size >= remote.size:
            part.unlink()
        raise ChecksumError(f"{remote.name}: got {size} bytes, checksum does not match the manifest")
    part.replace(final)
    return final


def main(argv: list[str] | None = None) -> int:
    from secondlook.paths import RAW, SOURCES, ZIPS

    p = argparse.ArgumentParser(description="Download MATWI or Nonastreda")
    p.add_argument("dataset", choices=["matwi", "nonastreda"])
    p.add_argument("--only", nargs="*", help="file names to fetch")
    a = p.parse_args(argv)
    manifest = SOURCES / f"{a.dataset}.json"
    failed: list[str] = []
    with httpx.Client(timeout=httpx.Timeout(60, read=120)) as client:
        for f in load_manifest(manifest):
            if a.only and f.name not in a.only:
                continue
            folder = ZIPS if f.name.endswith(".zip") else RAW / a.dataset
            print(f"{f.name} ({f.size / 1e6:.0f} MB)", flush=True)
            try:
                fetch(f, folder, client)
            except ChecksumError as exc:
                failed.append(str(exc))
                print(f"  {exc}", file=sys.stderr, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
