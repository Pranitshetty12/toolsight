"""Build the one table everything else uses: a row per cut, with its sensors, photo and label.

Cached per set under ``processed/<name>/setNN/features.parquet``; a change to the feature code is
caught by hashing the source files that made it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import polars as pl

from secondlook.ingest import labels, pairing
from secondlook.paths import PROCESSED, RAW
from secondlook.sensors import features as sf
from secondlook.sensors import rate
from secondlook.vision import locate, measure
from secondlook.vision.encoder import Encoder, prepare_weights

HERE = Path(__file__).parent
CODE = [
    "dataset.py", "sensors/features.py", "sensors/rate.py", "vision/locate.py", "vision/measure.py",
    "vision/encoder.py",
]  # fmt: skip


def code_hash() -> str:
    h = hashlib.sha256()
    for f in CODE:
        h.update((HERE / f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def sensor_rows(recs: pd.DataFrame, folder: Path, summary: dict) -> tuple[pd.DataFrame, float | None]:
    signals = {r["name"]: r for r in summary["signals"]}
    regions, spacings = {}, []
    for name, r in signals.items():
        x = pl.read_parquet(folder / "signals" / r["path"]).to_numpy()
        regions[name] = sf.cutting_region(x)
        if regions[name].clear:
            spacings.append(rate.comb_spacing(x[regions[name].start : regions[name].stop]))
    good = [s for s, m in spacings if m > 1.03]
    spacing = float(np.median(good)) if good else None
    rows = []
    for rec in recs.itertuples():
        row: dict[str, object] = {"tool": rec.tool, "cut": rec.cut, "sensor": rec.sensor}
        row["sensor_time"] = rec.sensor_time
        if rec.sensor in signals:
            r = signals[rec.sensor]
            x = pl.read_parquet(folder / "signals" / r["path"]).to_numpy()
            row |= {f"s.{k}": v for k, v in sf.describe(x, r["health"], spacing).items()}
            bad = sf.true_health(x, regions[rec.sensor], r["health"])
            row["dead"] = ",".join(f"{c}:{v}" for c, v in bad.items() if v != "ok")
            row["signal_path"] = r["path"]
        rows.append(row)
    return pd.DataFrame(rows), spacing


def photo_rows(pairs: pd.DataFrame, folder: Path, summary: dict, weights: Path) -> pd.DataFrame:
    files = {p["name"]: p for p in summary["photos"]}
    crop_dir = folder / "crops"
    crop_dir.mkdir(exist_ok=True)
    pics: list[dict[str, object]] = []
    crops: list[np.ndarray] = []
    for p in pairs.itertuples():
        row: dict[str, object] = {"image": p.image, "cut": p.cut, "wear": p.wear, "wear_type": p.wear_type}
        row |= {"paired": p.paired, "image_time": p.image_time, "photo_ok": False}
        pics.append(row)
        info = files.get(p.image)
        if info is None:
            row["photo_reason"] = "photo file missing or quarantined"
            continue
        img = cv2.imread(str(folder / "photos" / info["path"]))
        if img is None:
            row["photo_reason"] = "stored photo does not decode"
            continue
        corner = locate.find_corner(img)
        if not corner.found:
            row["photo_reason"] = measure.BAD.reason
            continue
        crop = locate.crop_edge(img, corner)
        q = measure.quality(crop, corner)
        row |= measure.as_row(measure.measure(crop, corner), q)
        row |= {"photo_ok": q.ok, "photo_reason": q.reason, "corner_x": corner.x, "corner_y": corner.y}
        row |= {"slope": corner.slope, "strength": corner.strength, "crop": info["path"], "_k": len(crops)}
        cv2.imwrite(str(crop_dir / info["path"]), crop, [cv2.IMWRITE_JPEG_QUALITY, 92])
        # read back, so a rebuild from stored crops encodes exactly the same pixels
        stored = cv2.imread(str(crop_dir / info["path"]))
        crops.append(locate.isolate(locate.relight(stored if stored is not None else crop), corner.slope))
    photos = pd.DataFrame(pics)
    enc = Encoder(weights).encode(crops)
    emb = pd.DataFrame(enc, columns=[f"e.{i}" for i in range(enc.shape[1])]).astype(np.float32)
    return photos.join(emb, on="_k").drop(columns="_k")


def reencode(tool: int, root: Path | None = None, weights: Path | None = None) -> int:
    """Recompute only the encoder features from the stored crops."""
    folder = (root or PROCESSED / "matwi") / f"set{tool:02d}"
    n = 0
    enc = Encoder(weights or prepare_weights(RAW / "weights"))
    emb = [f"e.{i}" for i in range(enc.dim)]
    for name in ("photos.parquet", "features.parquet"):
        d = pd.read_parquet(folder / name)
        has = d["crop"].notna().to_numpy()
        crops = []
        for path, slope in zip(d.loc[has, "crop"], d.loc[has, "slope"], strict=True):
            img = cv2.imread(str(folder / "crops" / str(path)))
            if img is None:
                raise FileNotFoundError(f"crop {path} is missing")
            crops.append(locate.isolate(locate.relight(img), float(slope)))
        d.loc[has, emb] = enc.encode(crops).astype(np.float32)
        d.to_parquet(folder / name)
        n = len(crops)
    (folder / "features.hash").write_text(code_hash())
    return n


def build_set(tool: int, root: Path | None = None, weights: Path | None = None) -> pd.DataFrame:
    folder = (root or PROCESSED / "matwi") / f"set{tool:02d}"
    out, stamp = folder / "features.parquet", folder / "features.hash"
    if out.exists() and stamp.exists() and stamp.read_text() == code_hash():
        return pd.read_parquet(out)
    summary = json.loads((folder / "summary.json").read_text())
    df = labels.read_labels()
    recs = labels.recordings(df).query("tool == @tool")
    pairs = pairing.pair(recs, labels.photos(df).query("tool == @tool"))
    cuts, spacing = sensor_rows(recs, folder, summary)
    photos = photo_rows(pairs, folder, summary, weights or prepare_weights(RAW / "weights"))
    photos.to_parquet(folder / "photos.parquet")
    linked = photos[photos["paired"]].drop(columns=["paired"])
    linked["cut"] = linked["cut"].astype(int)
    full = cuts.merge(linked, on="cut", how="left").sort_values("cut").reset_index(drop=True)
    full["photo_ok"] = full["photo_ok"].eq(True)
    full["spacing"] = spacing
    s_cols = [c for c in full.columns if c.startswith("s.")]
    full = pd.concat([full, sf.relative(full, s_cols)], axis=1)
    full.to_parquet(out)
    stamp.write_text(code_hash())
    return full


def load(tools: list[int], root: Path | None = None) -> pd.DataFrame:
    return pd.concat([build_set(t, root) for t in tools], ignore_index=True)
