"""Intervals that respect how few tools there are: resample tools, never rows."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

DRAWS = 4000


def tool_interval(values: np.ndarray, seed: int = 0, level: float = 0.95) -> tuple[float, float, float]:
    """Mean of one number per tool, with a percentile interval from resampling tools."""
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    means = v[rng.integers(0, len(v), (DRAWS, len(v)))].mean(axis=1)
    a = (1 - level) / 2
    return float(v.mean()), float(np.quantile(means, a)), float(np.quantile(means, 1 - a))


def ratio_interval(num: np.ndarray, den: np.ndarray, seed: int = 0) -> tuple[float, float, float]:
    """Pooled ratio (for recall or precision) with tools resampled together with their counts."""
    n, d = np.asarray(num, float), np.asarray(den, float)
    if d.sum() == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    i = rng.integers(0, len(n), (DRAWS, len(n)))
    dd = d[i].sum(axis=1)
    r = n[i].sum(axis=1)[dd > 0] / dd[dd > 0]
    return float(n.sum() / d.sum()), float(np.quantile(r, 0.025)), float(np.quantile(r, 0.975))


def per_tool(tools: np.ndarray, f: Callable[[np.ndarray], float]) -> dict[int, float]:
    """``f`` gets a boolean mask for each tool."""
    return {int(t): f(tools == t) for t in np.unique(tools)}
