"""Is the running system still seeing what it was trained on? Four simple watches, each with a reason."""

from __future__ import annotations

import threading
from collections import deque
from typing import Any

import numpy as np
import pandas as pd

from secondlook.calibrate import Bands, mean_distance


class Latency:
    """Recent response times. Bounded, safe to share between threads."""

    def __init__(self, keep: int = 500) -> None:
        self.ms: deque[float] = deque(maxlen=keep)
        self.lock = threading.Lock()

    def add(self, ms: float) -> None:
        with self.lock:
            self.ms.append(ms)

    def summary(self) -> dict[str, float | int | None]:
        with self.lock:
            v = np.array(self.ms)
        if not len(v):
            return {"calls": 0, "p50_ms": None, "p95_ms": None}
        return {
            "calls": len(v),
            "p50_ms": round(float(np.percentile(v, 50)), 1),
            "p95_ms": round(float(np.percentile(v, 95)), 1),
        }


def watch(name: str, value: float, limit: float, text: str) -> dict[str, Any]:
    ok = bool(np.isfinite(value) and value <= limit)
    return {"watch": name, "value": round(float(value), 3), "limit": limit, "ok": ok, "text": text}


def drift(recent: pd.DataFrame, bands: Bands, cols: list[str]) -> dict[str, Any]:
    d = mean_distance(recent[cols].to_numpy(float), bands.centre, bands.spread)
    share = float(np.mean(np.nan_to_num(d, nan=1e9) > bands.novelty_limit))
    return watch("sound drift", share, 0.2, "share of cuts that sound unlike every training tool")


def cameras(recent: pd.DataFrame) -> dict[str, Any]:
    has = recent["image"].notna()
    bad = float((~recent.loc[has, "photo_ok"]).mean()) if has.any() else float("nan")
    return watch("photos rejected", bad, 0.1, "share of photos that were unusable")


def channels(recent: pd.DataFrame) -> dict[str, Any]:
    dead = recent["dead"].fillna("")
    share = float((dead != "").mean())
    worst = dead[dead != ""].str.split(",").explode().str.split(":").str[0].value_counts()
    text = "share of cuts with a broken channel"
    if len(worst):
        text += f", mostly {worst.index[0]}"
    return watch("broken channels", share, 0.1, text)


def report(recent: pd.DataFrame, bands: Bands, latency: Latency) -> dict[str, Any]:
    cols = [c for c in recent.columns if c.startswith("s.") and c not in ("s.clear", "s.seconds_cut")]
    watches = [drift(recent, bands, cols), cameras(recent), channels(recent)]
    lat = latency.summary()
    if lat["p95_ms"] is not None:
        watches.append(watch("latency p95", float(lat["p95_ms"]), 500.0, "milliseconds"))
    return {"cuts": len(recent), "ok": all(w["ok"] for w in watches), "watches": watches, "latency": lat}
