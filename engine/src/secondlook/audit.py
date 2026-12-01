"""What the sensor files really contain, set by set: the sampling rate and the broken channels."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from secondlook.ingest.labels import read_sets
from secondlook.paths import PROCESSED

#: The rate that makes the rotation comb agree with the published spindle speed in most sets. It is
#: 51200 / 31, a rate the usual vibration input modules can produce.
TRUE_RATE = 51200 / 31


def sensors(tools: list[int]) -> dict[str, Any]:
    sets = read_sets().set_index("tool")
    out: dict[str, Any] = {}
    for t in tools:
        folder = PROCESSED / "matwi" / f"set{t:02d}"
        d = pd.read_parquet(folder / "features.parquet")
        s = json.loads((folder / "summary.json").read_text())
        spacing = float(d["spacing"].iloc[0])
        rpm = float(sets["rpm"][t])
        bad: dict[str, int] = {}
        for text in d["dead"].fillna("recording missing"):
            for item in filter(None, text.split(",")):
                bad[item] = bad.get(item, 0) + 1
        implied = rpm / 60 / spacing if np.isfinite(rpm * spacing) else float("nan")
        measured = spacing * TRUE_RATE * 60
        out[str(t)] = {
            "recordings": len(d),
            "timestamp_rate_hz": round(1e6 / float(np.median([r["dt_us"] for r in s["signals"]])), 1),
            "published_rpm": None if np.isnan(rpm) else rpm,
            "rpm_heard": None if np.isnan(measured) else round(measured),
            "implied_rate_hz": None if np.isnan(implied) else round(implied, 1),
            "speed_agrees": None if np.isnan(implied) else bool(abs(implied / TRUE_RATE - 1) < 0.01),
            "bad_channels": dict(sorted(bad.items(), key=lambda kv: -kv[1])),
            "photos_usable": int(d["photo_ok"].sum()),
            "photo_rejections": {
                k: int(v) for k, v in d["photo_reason"].dropna().value_counts().items() if k
            },
            "quarantined": s["quarantine"],
        }
    return {"true_rate_hz": round(TRUE_RATE, 1), "sets": out}
