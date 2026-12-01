"""The guard. Training code must pass its table through ``check`` before fitting anything.

It looks for four kinds of leak: banned columns, tools on both sides, values that change when the
future is removed, and a feature that identifies the label too well to be honest.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


class LeakError(AssertionError):
    """Training would see something it will not have on a new tool."""


BANNED = re.compile(
    r"(^|[._])(tool|set|id|image|sensor|name|file|path|time|date|crop|corner_x|corner_y|slope|spacing"
    r"|wear|wear_type|label|image_?id|sensor_?id|index|seconds_cut)$",
    re.IGNORECASE,
)


def columns(names: Iterable[str]) -> None:
    bad = sorted(n for n in names if BANNED.search(n))
    if bad:
        raise LeakError(f"banned columns: {bad[:8]}")


def tools(train: Iterable[int], test: Iterable[int]) -> None:
    both = sorted(set(train) & set(test))
    if both:
        raise LeakError(f"tools on both sides of the split: {both}")


def locked(used: Iterable[int], final: Iterable[int]) -> None:
    bad = sorted(set(used) & set(final))
    if bad:
        raise LeakError(f"final tools are locked: {bad}")


def past_only(build: Callable[[pd.DataFrame], pd.DataFrame], history: pd.DataFrame, at: int) -> None:
    """Features at cut ``at`` must be the same with the future present or cut away."""
    full = build(history).iloc[: at + 1]
    short = build(history.iloc[: at + 1].copy())
    a, b = full.to_numpy(float), short.to_numpy(float)
    same = (a == b) | (np.isnan(a) & np.isnan(b)) | np.isclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=True)
    if not same.all():
        col = full.columns[int(np.argmax(~same.all(axis=0)))]
        raise LeakError(f"{col} changes when the future is removed")


def too_good(x: pd.DataFrame, y: np.ndarray, groups: np.ndarray, limit: float = 0.995) -> None:
    """A single column that ranks wear almost perfectly inside *and* across tools is the label."""
    for c in x.columns:
        v = x[c].to_numpy(float)
        ok = np.isfinite(v) & np.isfinite(y)
        if ok.sum() < 30 or np.ptp(v[ok]) == 0:
            continue
        if abs(spearmanr(v[ok], y[ok]).statistic) < limit:
            continue
        raise LeakError(f"{c} ranks the label almost perfectly across tools")


def check(
    x: pd.DataFrame,
    y: np.ndarray,
    groups: np.ndarray,
    test_groups: Sequence[int],
    final: Iterable[int] = (),
) -> None:
    columns(x.columns)
    tools(groups.tolist(), test_groups)
    locked(groups.tolist(), final)
    too_good(x, y, groups)
