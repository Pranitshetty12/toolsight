"""Second test of the method, on other data: Nonastreda (Mendeley, CC BY 4.0).

Ten milling tools with four cutting edges each, force signals only, photos of each edge. One tool is
left out at a time; everything is retrained. Scores here are never mixed with MATWI's.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pandas as pd
import xgboost as xgb
from scipy.io import loadmat
from sklearn.isotonic import IsotonicRegression

from secondlook import leakage
from secondlook.models import XGB_SENSOR, PhotoModel, tool_weights
from secondlook.paths import RAW
from secondlook.sensors import features as sf
from secondlook.stats import tool_interval
from secondlook.vision import locate
from secondlook.vision.encoder import Encoder, prepare_weights

FOLDER = RAW / "nonastreda"
WORN = 120.0  # micrometers; about a fifth of the labels


def edge_strip(img: np.ndarray) -> np.ndarray:
    """The band just above the cutting edge, found as the strongest bright-to-dark row."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (900, 700), interpolation=cv2.INTER_AREA).astype(np.float32)
    row = np.median(cv2.GaussianBlur(g, (0, 0), 4), axis=1)
    step = row[:-20] - row[20:]
    edge = int(np.clip(np.argmax(step[200:640]) + 210, 260, 690))
    strip = g[edge - 220 : edge + 20].astype(np.uint8)
    return locate.relight(cv2.cvtColor(strip, cv2.COLOR_GRAY2BGR))


def force_features(x: np.ndarray) -> dict[str, float]:
    """Same descriptions as MATWI's force channels, on the louder half of the recording."""
    n = len(x) // 500
    level = x[: n * 500].reshape(n, 500, 3).std(axis=1).mean(axis=1)
    on = np.flatnonzero(level >= np.median(level))
    a, z = int(on.min()) * 500, (int(on.max()) + 1) * 500
    seg = x[a:z]
    out: dict[str, float] = {}
    for i, name in enumerate(("fx", "fy", "fz")):
        desc = sf._channel(seg[:, i].astype(np.float64), x[:1000, i].astype(np.float64), name, None)
        out |= {f"s.{name}.{k}": v for k, v in desc.items() if k != "harmonic_share"}
    return out


def build(cache: Path = RAW / "nonastreda_features.parquet") -> pd.DataFrame:
    if cache.exists():
        return pd.read_parquet(cache)
    lab = pd.read_csv(FOLDER / "labels_reg.csv")
    ids = lab["id"].str.extract(r"^T(\d+)R(\d+)B(\d+)$").astype(int)
    lab["tool"], lab["run"], lab["edge"] = ids[0], ids[1], ids[2]
    store = loadmat(str(FOLDER / "forces_xyz_raw.mat"))["baseDatastore"]
    forces = {str(r[0][0]).removesuffix(".jpg"): np.asarray(r[3], np.float32).T for r in store}
    rows, strips = [], []
    for r in lab.itertuples():
        row: dict[str, Any] = {"tool": r.tool, "run": r.run, "edge": r.edge, "wear": r.flank_wear}
        if r.id in forces:
            row |= force_features(forces[str(r.id)])
        img = cv2.imread(str(FOLDER / f"tool_{r.id}.jpg"))
        row["photo_ok"] = img is not None
        strips.append(edge_strip(img) if img is not None else np.zeros((240, 900, 3), np.uint8))
        rows.append(row)
    d = pd.DataFrame(rows)
    enc = Encoder(prepare_weights(RAW / "weights")).encode(strips)[:, :768]
    d = pd.concat([d, pd.DataFrame(enc, columns=[f"e.{i}" for i in range(768)])], axis=1)
    d = d.sort_values(["tool", "edge", "run"]).reset_index(drop=True)
    s_cols = [c for c in d if c.startswith("s.")]
    parts = [
        sf.relative(g.assign(cut=range(len(g))), s_cols).set_index(g.index)
        for _, g in d.groupby(["tool", "edge"])
    ]
    d = pd.concat([d, pd.concat(parts).sort_index()], axis=1)
    d.to_parquet(cache)
    return d


def evaluate(seeds: tuple[int, ...] = (0, 1, 2, 3, 4)) -> dict[str, Any]:
    d = build()
    s_cols = [c for c in d if c.startswith(("r.s.", "tr.s."))]
    e_cols = [c for c in d if c.startswith("e.")]
    names = ["cut number alone", "photo alone", "sensors alone", "fusion: average", "photo of another tool"]
    out = []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        for t in sorted(d["tool"].unique()):
            tr, te = d[(d["tool"] != t) & d["photo_ok"]], d[(d["tool"] == t) & d["photo_ok"]]
            y, g = tr["wear"].to_numpy(float), tr["tool"].to_numpy()
            w = tool_weights(g)
            leakage.check(tr[s_cols], y, g, [int(t)])
            leakage.columns(e_cols)
            m = xgb.XGBRegressor(**XGB_SENSOR, random_state=seed).fit(tr[s_cols], y, sample_weight=w)
            ph = PhotoModel(e_cols, 3000.0).fit(tr, y, w)
            cut = IsotonicRegression(out_of_bounds="clip").fit(tr["run"], y, sample_weight=w)
            sensors, photo = np.clip(m.predict(te[s_cols]), 0, None), ph.predict(te)
            swapped = ph.predict(tr.iloc[rng.integers(0, len(tr), len(te))])
            preds = [cut.predict(te["run"]), photo, sensors, (photo + sensors) / 2, (swapped + sensors) / 2]
            truth = te["wear"].to_numpy(float)
            row: dict[str, Any] = {"seed": seed, "tool": int(t)}
            for name, p in zip(names, preds, strict=True):
                row[name] = float(np.abs(p - truth).mean())
                worn = truth >= WORN
                row[f"{name}|worn"] = float(np.abs(p - truth)[worn].mean()) if worn.any() else np.nan
            out.append(row)
    per = pd.DataFrame(out).groupby("tool").mean(numeric_only=True)
    rows = []
    for name in names:
        v, lo, hi = (round(x, 1) for x in tool_interval(per[name].to_numpy()))
        worn = round(float(per[f"{name}|worn"].mean()), 1)
        rows.append({"name": name, "mean": v, "low": lo, "high": hi, "worn": worn})
    best = min(("photo alone", "sensors alone"), key=lambda n: per[n].mean())
    diff = [round(x, 1) for x in tool_interval((per["fusion: average"] - per[best]).to_numpy())]
    sure = diff[1] > 0 or diff[2] < 0
    verdict = (
        ("The average is clearly " + ("better" if diff[0] < 0 else "worse"))
        if sure
        else ("The average is not clearly different from")
    )
    tail = f"than {best}" if sure else best
    by_cut = [
        round(x, 1) for x in tool_interval((per["fusion: average"] - per["cut number alone"]).to_numpy())
    ]
    sentence = (
        f"{verdict} {tail}: {diff[0]} µm, 95% interval {diff[1]} to {diff[2]} over {len(per)} tools, "
        f"{len(d)} samples. Against cut number alone: {by_cut[0]} µm, {by_cut[1]} to {by_cut[2]}."
    )
    return {
        "samples": len(d), "tools": len(per), "seeds": len(seeds), "worn_limit": WORN, "rows": rows,
        "fusion minus best single": diff, "fusion minus cut number": by_cut,
        "best_single": best, "sentence": sentence,
        "photos_missing": int((~d["photo_ok"]).sum()),
    }  # fmt: skip
