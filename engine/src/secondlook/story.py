"""Turn one held-out tool into the numbers the interface needs. Only real model output goes in.

The interface re-prices every state in the browser, so the file holds what each (cut, last photo)
state believes, not what was decided. Decisions from Python are stored beside it and the web tests
check that the browser reaches the same ones.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pandas as pd
import polars as pl
import xgboost as xgb

from secondlook import calibrate, evaluate, policy, truth
from secondlook.models import Lab, Tools
from secondlook.paths import PROCESSED
from secondlook.sensors import features as sf

CHANNELS = ("acc", "sound", "fx", "fy", "fz")
BUCKETS = 220
TRACE_CHANNELS = (1, 2)  # sound, fx
COST_SETS: tuple[dict[str, float], ...] = (
    {},
    {"photo": 4.0},
    {"photo": 0.25},
    {"worn_cut": 16.0},
    {"early_cut": 0.1},
    {"early_cut": 2.0},
)


def r(v: np.ndarray, digits: int = 0) -> list[Any]:
    a = np.round(np.asarray(v, float), digits)
    out: list[Any] = [None if not np.isfinite(x) else (int(x) if digits == 0 else float(x)) for x in a]
    return out


def channel_push(lab: Lab, tools: Tools, tool: int) -> np.ndarray:
    """How far each channel moved the sensor estimate from its base, in micrometers (tree SHAP)."""
    f = lab.by[tool]
    model = lab.base(tools).sensor
    contrib = model.get_booster().predict(xgb.DMatrix(f[lab.s_cols]), pred_contribs=True)[:, :-1]
    out = np.zeros((len(f), len(CHANNELS) + 1))
    for j, col in enumerate(lab.s_cols):
        where = [i for i, c in enumerate(CHANNELS) if f".{c}." in col]
        out[:, where[0] if where else len(CHANNELS)] += contrib[:, j]
    return out


def states(t: policy.Table) -> dict[str, Any]:
    reasons = sorted(set(t.reason))
    return {
        "photos": [int(c) for c in t.photos],
        "pred": r(t.pred), "low": r(t.low), "high": r(t.high),
        "pNow": r(t.p_now * 100), "pSoon": r(t.p_horizon * 100),
        "first": r(t.remaining[:, 0]), "mid": r(t.remaining[:, 1]), "last": r(t.remaining[:, 2]),
        "disagree": [int(v) for v in t.disagree],
        "reasons": reasons, "reason": [reasons.index(v) for v in t.reason],
        "worn": r(t.worn_ahead, 2), "useful": r(t.useful_ahead, 1),
        "wornAfter": r(t.worn_after.ravel(), 2), "usefulAfter": r(t.useful_after.ravel(), 1),
        "points": policy.POINTS, "window": policy.WINDOW,
    }  # fmt: skip


def replays(t: policy.Table, cross: int | None, cautions: tuple[float, ...]) -> list[dict[str, Any]]:
    out = []
    for c in COST_SETS:
        costs = policy.Costs(**c)
        for look, k in itertools.product(("policy", "never", "always", "every"), cautions):
            o = policy.replay(t, cross, costs, look, look, caution=k)
            row: dict[str, Any] = {"caution": k, "costs": costs.__dict__, "look": look, "photos": o.photos}
            row |= {"cost": round(o.cost, 4), "changeAt": o.change_at, "worn": o.worn_cuts}
            row |= {"unused": o.unused_cuts, "missed": o.missed, "log": [list(v) for v in o.log]}
            out.append(row)
    return out


def traces(tool: int, frame: pd.DataFrame, out: Path) -> dict[str, Any]:
    """Minimum and maximum per bucket: every spike survives the downsampling."""
    folder = PROCESSED / "matwi" / f"set{tool:02d}" / "signals"
    n = len(frame)
    data = np.full((n, len(TRACE_CHANNELS), BUCKETS, 2), np.nan, np.float32)
    region = np.zeros((n, 2))
    for i, path in enumerate(frame["signal_path"]):
        if not isinstance(path, str) or not (folder / path).exists():
            continue
        x = pl.read_parquet(folder / path).to_numpy()
        g = sf.cutting_region(x)
        region[i] = (g.start / len(x), g.stop / len(x)) if g.clear else (0, 0)
        edges = np.linspace(0, len(x), BUCKETS + 1).astype(int)
        for k, ch in enumerate(TRACE_CHANNELS):
            c = x[:, ch] - np.median(x[:, ch])
            data[i, k, :, 0] = np.minimum.reduceat(c, edges[:-1])
            data[i, k, :, 1] = np.maximum.reduceat(c, edges[:-1])
    scale = np.nanpercentile(np.abs(data), 99.8, axis=(0, 2, 3))
    q = np.clip(np.round(data / scale[None, :, None, None] * 120), -127, 127)
    q = np.where(np.isfinite(q), q, -128).astype(np.int8)
    (out / f"trace_{tool:02d}.bin").write_bytes(q.tobytes())
    return {
        "buckets": BUCKETS, "channels": [CHANNELS[c] for c in TRACE_CHANNELS],
        "scale": [round(float(s), 3) for s in scale],
        "region": [[round(float(v), 4) for v in p] for p in region],
    }  # fmt: skip


def pictures(tool: int, frame: pd.DataFrame, out: Path, quality: int = 70) -> int:
    """Edge crops as WebP, named by tool and cut. No metadata: they are re-encoded from pixels."""
    folder = PROCESSED / "matwi" / f"set{tool:02d}" / "crops"
    n = 0
    for cut, crop in zip(frame["cut"], frame["crop"], strict=True):
        if not isinstance(crop, str):
            continue
        img = cv2.imread(str(folder / crop))
        if img is None:
            continue
        cv2.imwrite(str(out / f"t{tool:02d}_c{int(cut):03d}.webp"), img, [cv2.IMWRITE_WEBP_QUALITY, quality])
        n += 1
    return n


def tool_story(lab: Lab, tools: Tools, tool: int, role: str, material: str, rpm: float) -> dict[str, Any]:
    t = policy.build_table(lab, tools, tool)
    f = lab.by[tool]
    labels = f[["tool", "cut", "wear_true"]].rename(columns={"wear_true": "wear"})
    cross = truth.crossings(labels)[tool]
    out = lab.outputs(tools, tool)
    push = channel_push(lab, tools, tool)
    b = calibrate.bands(lab, tools)
    care = policy.choose_caution(evaluate.train_tables(lab, tools), policy.Costs())
    return {
        "caution": care,
        "tool": tool, "role": role, "material": material, "rpm": None if np.isnan(rpm) else rpm,
        "trainedOn": sorted(tools), "n": t.n_cuts, "limit": truth.MAIN_LIMIT, "cross": cross,
        "wear": r(f["wear_true"].to_numpy(float)), "wearType": f["wear_type"].fillna("").tolist(),
        "time": [str(v)[:19] for v in f["sensor_time"]],
        "photoState": [
            "ok" if ok else ("none" if not isinstance(img, str) else str(why or "rejected"))
            for ok, img, why in zip(f["photo_ok"], f["image"], f["photo_reason"], strict=True)
        ],
        "sharpness": r(f["cv.sharpness"].to_numpy(float)), "dead": f["dead"].fillna("").tolist(),
        "sensor": r(out["sensor"].to_numpy(float)), "photo": r(out["photo"].to_numpy(float)),
        "opencv": r(out["opencv"].to_numpy(float)), "cutModel": r(out["cut_model"].to_numpy(float)),
        "push": [r(row) for row in push], "pushNames": [*CHANNELS, "between channels"],
        "gapLimit": round(b.gap_limit, 1), "inflate": round(b.inflate, 2),
        "states": states(t), "replays": replays(t, cross, (1.0,) if care == 1.0 else (1.0, care)),
    }  # fmt: skip


def write(obj: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8", newline="\n"
    )
