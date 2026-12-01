"""Turn one downloaded set into Parquet signals and resized photos, one file at a time.

Zip members are never extracted to a path taken from the archive: each member is read in memory,
size-checked, and written under its own content hash.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

import cv2
import numpy as np
import polars as pl

CHANNELS = ["acc", "sound", "fx", "fy", "fz"]
MAX_CSV_BYTES = 120_000_000
MAX_JPG_BYTES = 40_000_000
MAX_PIXELS = 30_000_000
HALF = 2  # photos are stored at half size; the cutting edge is kept at full size by vision.locate


@dataclass(frozen=True)
class Quarantined:
    tool: int
    name: str
    reason: str


@dataclass(frozen=True)
class Stored:
    tool: int
    name: str
    sha256: str
    path: str
    rows: int
    dt_us: float  # spacing of the written timestamps, microseconds


def parse_signal(raw: bytes) -> tuple[pl.DataFrame, float]:
    """Five float channels and the timestamp spacing. Raises ValueError on a broken contract."""
    df = pl.read_csv(
        raw,
        has_header=False,
        new_columns=[*CHANNELS, "time"],
        schema_overrides={c: pl.Float32 for c in CHANNELS},
        ignore_errors=False,
    )
    if df.width != 6:
        raise ValueError(f"expected 6 columns, found {df.width}")
    if df.height < 2000:
        raise ValueError(f"too short: {df.height} rows")
    first, last = df["time"][0], df["time"][-1]
    span = np.datetime64(last) - np.datetime64(first)
    dt_us = float(span / np.timedelta64(1, "us")) / (df.height - 1)
    if dt_us <= 0:
        raise ValueError("timestamps do not move forward")
    x = df.select(CHANNELS)
    if x.null_count().sum_horizontal()[0] or not np.isfinite(x.to_numpy()).all():
        raise ValueError("missing or non-finite readings")
    return x, dt_us


def channel_health(x: np.ndarray) -> dict[str, str]:
    """'ok', 'frozen' (one value) or 'dead' (no more detail than a few quantization steps)."""
    out = {}
    for i, name in enumerate(CHANNELS):
        c = x[:, i]
        spread = float(np.ptp(c))
        if spread == 0:
            out[name] = "frozen"
        elif len(np.unique(c)) <= 4:
            out[name] = "dead"
        else:
            out[name] = "ok"
    return out


def parse_photo(raw: bytes) -> np.ndarray:
    if len(raw) > MAX_JPG_BYTES:
        raise ValueError("photo file too large")
    if raw[:3] != b"\xff\xd8\xff":
        raise ValueError("not a JPEG")
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("JPEG does not decode")
    if img.shape[0] * img.shape[1] > MAX_PIXELS:
        raise ValueError("too many pixels")
    return img


def members(zf: zipfile.ZipFile, kind: str) -> Iterator[zipfile.ZipInfo]:
    for info in sorted(zf.infolist(), key=lambda i: i.filename):
        p = PurePosixPath(info.filename)
        if not info.is_dir() and kind in p.parts and not p.is_absolute() and ".." not in p.parts:
            yield info


def process_set(tool: int, archive: Path, out: Path) -> dict[str, object]:
    """Idempotent: a finished set is recognised by its summary file and skipped."""
    folder = out / f"set{tool:02d}"
    summary = folder / "summary.json"
    if summary.exists():
        return dict(json.loads(summary.read_text()))
    (folder / "signals").mkdir(parents=True, exist_ok=True)
    (folder / "photos").mkdir(exist_ok=True)
    signals: list[dict[str, object]] = []
    pictures: list[dict[str, object]] = []
    bad: list[Quarantined] = []
    seen: dict[str, str] = {}
    with zipfile.ZipFile(archive) as zf:
        for info in members(zf, "sensordata"):
            name = PurePosixPath(info.filename).name
            try:
                if info.file_size > MAX_CSV_BYTES:
                    raise ValueError("recording file too large")
                raw = zf.read(info)
                digest = hashlib.sha256(raw).hexdigest()
                if digest in seen:
                    raise ValueError(f"same bytes as {seen[digest]}")
                seen[digest] = name
                x, dt = parse_signal(raw)
            except (ValueError, pl.exceptions.PolarsError) as exc:
                bad.append(Quarantined(tool, name, str(exc)[:200]))
                continue
            path = folder / "signals" / f"{digest[:20]}.parquet"
            x.write_parquet(path, compression="zstd")
            row = asdict(Stored(tool, name, digest, path.name, x.height, round(dt, 3)))
            row["health"] = channel_health(x.to_numpy())
            signals.append(row)
        for info in members(zf, "images"):
            name = PurePosixPath(info.filename).name
            try:
                raw = zf.read(info)
                digest = hashlib.sha256(raw).hexdigest()
                if digest in seen:
                    raise ValueError(f"same bytes as {seen[digest]}")
                seen[digest] = name
                img = parse_photo(raw)
            except ValueError as exc:
                bad.append(Quarantined(tool, name, str(exc)[:200]))
                continue
            h, w = img.shape[:2]
            path = folder / "photos" / f"{digest[:20]}.jpg"
            small = cv2.resize(img, (w // HALF, h // HALF), interpolation=cv2.INTER_AREA)
            # Re-encoding from pixels drops every metadata block in the original file.
            cv2.imwrite(str(path), small, [cv2.IMWRITE_JPEG_QUALITY, 93])
            pictures.append(
                {"tool": tool, "name": name, "sha256": digest, "path": path.name, "width": w, "height": h}
            )
    result: dict[str, object] = {
        "tool": tool,
        "signals": signals,
        "photos": pictures,
        "quarantine": [asdict(q) for q in bad],
    }
    tmp = summary.with_suffix(".tmp")
    tmp.write_text(json.dumps(result), encoding="utf-8")
    tmp.replace(summary)
    return result
