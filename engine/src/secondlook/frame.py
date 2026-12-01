"""The table every model reads.

``pack`` shrinks one set's features to a small Parquet file that ships with the repository, so every
table can be regenerated without the 19 GB of raw data. ``load`` reads only packed files and applies
the photo quality rule and the past-only relative features.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from secondlook import contracts, dataset
from secondlook.models import EDGE_FEATURES
from secondlook.paths import REPO
from secondlook.sensors import features as sf
from secondlook.vision import accept

PACKED = REPO / "data" / "features"
KEEP = [
    "tool", "cut", "sensor", "sensor_time", "dead", "signal_path", "image", "image_time", "wear", "wear_type",
    "photo_reason", "strength", "slope", "crop", "spacing",
]  # fmt: skip


def pack(tool: int, root: Path | None = None, out: Path = PACKED) -> Path:
    d = dataset.build_set(tool, root)
    emb = [f"e.{i}" for i in range(EDGE_FEATURES)]
    small = d[[c for c in KEEP if c in d]].copy()
    s = d[[c for c in d if c.startswith(("s.", "cv."))]].astype(np.float32)
    e = d[emb].astype(np.float16)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"set{tool:02d}.parquet"
    pd.concat([small, s, e], axis=1).to_parquet(path, compression="zstd")
    return path


def digest(tools: tuple[int, ...] | list[int], root: Path = PACKED) -> str:
    h = hashlib.sha256()
    for t in sorted(tools):
        h.update((root / f"set{t:02d}.parquet").read_bytes())
    return h.hexdigest()


def load_one(tool: int, root: Path = PACKED) -> pd.DataFrame:
    d = pd.read_parquet(root / f"set{tool:02d}.parquet").sort_values("cut").reset_index(drop=True)
    d = accept.apply(contracts.check(d))
    s_cols = [c for c in d.columns if c.startswith("s.")]
    rel = sf.relative(d, s_cols).astype(np.float32)
    emb = [c for c in d.columns if c.startswith("e.")]
    d[emb] = d[emb].astype(np.float32)
    return pd.concat([d, rel], axis=1)


def load(tools: tuple[int, ...] | list[int], root: Path = PACKED) -> pd.DataFrame:
    return pd.concat([load_one(t, root) for t in tools], ignore_index=True)
