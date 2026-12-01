"""The table every model reads: cached features with the photo quality rule applied."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from secondlook import dataset
from secondlook.vision import accept


def load(tools: tuple[int, ...] | list[int], root: Path | None = None) -> pd.DataFrame:
    parts = []
    for t in tools:
        d = accept.apply(dataset.build_set(t, root))
        wide = d.select_dtypes("float64").columns.difference(["wear"])
        parts.append(d.astype(dict.fromkeys(wide, np.float32)))
    return pd.concat(parts, ignore_index=True)
