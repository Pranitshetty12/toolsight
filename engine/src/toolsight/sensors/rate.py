"""Find the true sampling rate from the physics, not from the written timestamps.

The timestamps in each file are evenly spaced to the microsecond, so they were filled in between a
start and an end, not measured. A milling cutter leaves a comb of peaks at its rotation frequency.
If the published spindle speed is right, (speed / 60) / (comb spacing) is the sampling rate.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import welch

LOW, HIGH = 0.018, 0.048  # cycles per sample; covers 1700-4600 rev/min near 1600 Hz
HARMONICS = 8


def comb_spacing(x: np.ndarray, low: float = LOW, high: float = HIGH) -> tuple[float, float]:
    """Best rotation frequency (cycles per sample) and how far it stands out (ratio of scores).

    ``x`` is (samples, channels). Each channel votes with a whitened spectrum so no channel wins
    only because it is loud.
    """
    nper = min(16384, len(x))
    score_grid = np.arange(low, high, 0.25 / nper)
    total = np.zeros_like(score_grid)
    for c in range(x.shape[1]):
        f, p = welch(x[:, c] - x[:, c].mean(), fs=1.0, nperseg=nper)
        logp = np.log(p + 1e-12)
        # Whiten: subtract a wide running median so only narrow peaks remain.
        k = 101
        pad = np.pad(logp, k // 2, mode="edge")
        med = np.median(np.lib.stride_tricks.sliding_window_view(pad, k), axis=1)
        w = np.clip(logp - med, 0, 4)
        for h in range(1, HARMONICS + 1):
            total += np.interp(score_grid * h, f, w, right=0.0)
    best = int(np.argmax(total))
    away = np.abs(score_grid - score_grid[best]) > 0.001
    runner = float(total[away].max()) if away.any() else 0.0
    return float(score_grid[best]), float(total[best] / max(runner, 1e-9))


def implied_rate(spacing: float, rpm: float) -> float:
    return rpm / 60.0 / spacing
