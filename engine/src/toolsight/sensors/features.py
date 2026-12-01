"""Cut out the air, describe the cut, and compare it with the tool's own early cuts.

Nothing here looks forward: the early-cut reference at cut t uses only cuts up to t.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import pywt
from scipy.signal import welch
from scipy.stats import kurtosis, skew

CHANNELS = ["acc", "sound", "fx", "fy", "fz"]
FORCES = {"fx", "fy", "fz"}
BLOCK = 500
MIN_CUT = 8000  # samples; about five seconds
BANDS = np.array([0.0, 0.01, 0.025, 0.05, 0.09, 0.14, 0.2, 0.28, 0.38, 0.5])  # cycles per sample
WAVELET, LEVEL = "db4", 5
EARLY = 3  # how many of the tool's first usable cuts form its own reference
TRAIL = 5


@dataclass(frozen=True)
class Cutting:
    start: int
    stop: int
    clear: bool  # False: no region stands out from air


def cutting_region(x: np.ndarray) -> Cutting:
    """Longest stretch where most channels are clearly louder than the quiet part of the file."""
    n = len(x) // BLOCK
    b = x[: n * BLOCK].reshape(n, BLOCK, x.shape[1])
    level = np.log(b.std(axis=1) + 1e-6)
    level += np.random.default_rng(0).normal(0, 1e-9, level.shape)
    quiet = np.percentile(level, 5, axis=0)
    loud = np.percentile(level, 80, axis=0)
    span = loud - quiet
    usable = span > 0.7  # a channel must at least double to vote
    if not usable.any():
        return Cutting(0, len(x), False)
    vote = ((level - quiet) > 0.5 * span)[:, usable].mean(axis=1) >= 0.5
    # close gaps of up to 4 blocks so the far side of the part does not split one cut in two
    idx = np.flatnonzero(vote)
    if len(idx) == 0:
        return Cutting(0, len(x), False)
    runs: list[list[int]] = [[int(idx[0]), int(idx[0])]]
    for i in idx[1:]:
        if i - runs[-1][1] <= 5:
            runs[-1][1] = int(i)
        else:
            runs.append([int(i), int(i)])
    a, z = max(runs, key=lambda r: r[1] - r[0])
    start, stop = a * BLOCK, (z + 1) * BLOCK
    trim = int(0.06 * (stop - start))
    start, stop = start + trim, stop - trim
    return Cutting(start, stop, stop - start >= MIN_CUT)


RAIL = 5.11  # the force inputs saturate at 5.117


def true_health(x: np.ndarray, region: Cutting, health: dict[str, str]) -> dict[str, str]:
    """Add two faults the file alone cannot show: a channel that ignores the cut, and one stuck at
    its limit while cutting."""
    out = dict(health)
    if not region.clear or region.start < 1000:
        return out
    air, cut = x[: min(region.start, 4000)], x[region.start : region.stop]
    for i, name in enumerate(CHANNELS):
        if out.get(name, "ok") != "ok":
            continue
        if name in FORCES and (np.abs(cut[:, i]) >= RAIL).mean() > 0.02:
            out[name] = "railed"
        elif cut[:, i].std() < 1.3 * air[:, i].std() + 1e-9:
            out[name] = "unresponsive"
    return out


def describe(x: np.ndarray, health: dict[str, str], spacing: float | None = None) -> dict[str, float]:
    """Features of one recording. A dead or frozen channel gives NaN, never a made-up value."""
    region = cutting_region(x)
    health = true_health(x, region, health)
    out: dict[str, float] = {"clear": float(region.clear)}
    seg = x[region.start : region.stop].astype(np.float64)
    air = x[: max(2 * BLOCK, min(region.start, 4000))].astype(np.float64)
    out["seconds_cut"] = (region.stop - region.start) / 1650.0
    for i, name in enumerate(CHANNELS):
        ok = health.get(name, "ok") == "ok" and region.clear
        c = seg[:, i]
        out |= {
            f"{name}.{k}": (v if ok else np.nan) for k, v in _channel(c, air[:, i], name, spacing).items()
        }
    if region.clear:
        fx, fy, fz = seg[:, 2], seg[:, 3], seg[:, 4]
        for a, b, label in ((fx, fy, "fx_fy"), (fx, fz, "fx_fz"), (fy, fz, "fy_fz")):
            names = label.split("_")
            ok = all(health.get(n, "ok") == "ok" for n in names)
            out[f"corr.{label}"] = float(np.corrcoef(a, b)[0, 1]) if ok and a.std() and b.std() else np.nan
    else:
        out |= {f"corr.{k}": np.nan for k in ("fx_fy", "fx_fz", "fy_fz")}
    return out


def _channel(c: np.ndarray, air: np.ndarray, name: str, spacing: float | None) -> dict[str, float]:
    ac = c - c.mean()
    sd = float(ac.std()) + 1e-9
    lo, hi = np.percentile(c, [0.5, 99.5])
    out = {
        "l.std": np.log(sd),
        "l.air_ratio": np.log(sd / (float(air.std()) + 1e-9)),
        "l.p2p": np.log(float(hi - lo) + 1e-9),
        "kurt": float(np.clip(kurtosis(ac[::2]), -5, 50)),
        "skew": float(np.clip(skew(ac[::2]), -10, 10)),
        "l.crest": np.log((float(np.abs(ac).max()) + 1e-9) / sd),
    }
    if name in FORCES:
        out["shift"] = float(c.mean() - air.mean())  # the force offset drifts; the step does not
    # steadiness: does the level wander within the cut?
    k = len(c) // 10
    parts = np.log(ac[: k * 10].reshape(10, k).std(axis=1) + 1e-9) if k else np.zeros(10)
    out["wander"] = float(parts.std())
    out["trend"] = float(parts[-3:].mean() - parts[:3].mean())
    f, p = welch(ac, fs=1.0, nperseg=min(4096, len(ac)))
    p = p[1:]
    f = f[1:]
    total = p.sum() + 1e-12
    out["centroid"] = float((f * p).sum() / total)
    out["spread"] = float(np.sqrt(((f - out["centroid"]) ** 2 * p).sum() / total))
    q = p / total
    out["entropy"] = float(-(q * np.log(q + 1e-15)).sum())
    for j in range(len(BANDS) - 1):
        m = (f >= BANDS[j]) & (f < BANDS[j + 1])
        out[f"l.band{j}"] = float(np.log(p[m].sum() + 1e-12))
    if spacing:
        # share of energy on the first rotation harmonics
        near = np.zeros_like(f, dtype=bool)
        for h in range(1, 7):
            near |= np.abs(f - h * spacing) < 0.0008
        out["harmonic_share"] = float(p[near].sum() / total)
    else:
        out["harmonic_share"] = np.nan
    coeffs = pywt.wavedec(ac, WAVELET, level=LEVEL)
    for j, w in enumerate(coeffs):
        out[f"l.wave{j}"] = float(np.log(np.mean(w**2) + 1e-12))
    return out


def relative(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Change from the tool's own first usable cuts, plus a short trailing mean. Past only.

    ``df`` holds one tool, sorted by cut, one row per cut.
    """
    if not df["cut"].is_monotonic_increasing:
        raise ValueError("cuts must be in order")
    v = df[cols].to_numpy(float)
    ref = np.full_like(v, np.nan)
    for j in range(v.shape[1]):
        seen: list[float] = []
        for i in range(len(v)):
            if len(seen) < EARLY and np.isfinite(v[i, j]):
                seen.append(v[i, j])
            ref[i, j] = np.median(seen) if seen else np.nan
    rel = pd.DataFrame(v - ref, columns=[f"r.{c}" for c in cols], index=df.index)
    trail = rel.rolling(TRAIL, min_periods=1).mean().add_prefix("t")
    return pd.concat([rel, trail], axis=1)
