"""What 'past the limit' means, written once.

Expert wear is rounded to steps and can drop again when built-up material falls off, so a single
high reading is not a crossing. A tool crosses at the first labelled photo at or above the limit
whose next labelled photo is also at or above it, or that is the last labelled photo.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MAIN_LIMIT = 200.0
LIMITS = (150.0, 200.0, 300.0)
MAIN_HORIZON = 10
HORIZONS = (5, 10, 20)


def crossing(cuts: np.ndarray, wear: np.ndarray, limit: float = MAIN_LIMIT) -> int | None:
    """Cut number of the crossing, or None if it was never seen."""
    ok = np.isfinite(wear)
    c, w = np.asarray(cuts)[ok], np.asarray(wear)[ok]
    for i in range(len(w)):
        if w[i] >= limit and (i == len(w) - 1 or w[i + 1] >= limit):
            return int(c[i])
    return None


def crossings(df: pd.DataFrame, limit: float = MAIN_LIMIT) -> dict[int, int | None]:
    """Use every labelled cut, including those whose photo failed the quality check."""
    out = {}
    for tool, g in df.sort_values("cut").groupby("tool"):
        out[int(tool)] = crossing(g["cut"].to_numpy(), g["wear"].to_numpy(float), limit)
    return out


def within_horizon(cut: np.ndarray, cross: int | None, horizon: int = MAIN_HORIZON) -> np.ndarray:
    """True where the tool will have crossed ``horizon`` cuts from now."""
    if cross is None:
        return np.zeros(len(cut), bool)
    return np.asarray(cut) + horizon >= cross
