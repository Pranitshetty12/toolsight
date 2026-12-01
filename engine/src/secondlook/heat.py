"""What moved the photo model: cover one patch at a time and see how far the estimate travels.

These maps explain the model. They are not proof of where the wear is. Two sanity tests decide whether
they may be shown at all:

* a model trained on shuffled labels must give clearly different maps;
* covering the three highest patches together must move the estimate more than three random ones.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from secondlook.models import Lab, Tools
from secondlook.paths import PROCESSED, RAW
from secondlook.vision import locate
from secondlook.vision.encoder import Encoder, prepare_weights

COLS, ROWS = 6, 4


def covered(crop: np.ndarray, cells: list[int]) -> np.ndarray:
    out = crop.copy()
    h, w = crop.shape[:2]
    blur = cv2.GaussianBlur(crop, (0, 0), 25)
    for k in cells:
        r, c = divmod(k, COLS)
        y, x = slice(r * h // ROWS, (r + 1) * h // ROWS), slice(c * w // COLS, (c + 1) * w // COLS)
        out[y, x] = blur[y, x]
    return out


def estimate(model: Any, lab: Lab, row: Any, features: np.ndarray) -> np.ndarray:
    x = np.repeat(row[lab.e_cols + lab.cv_cols].to_numpy(float), len(features), axis=0)
    x[:, : len(lab.e_cols)] = features[:, : len(lab.e_cols)]
    z = np.clip(model.scale.transform(model._filled(x)), -6, 6)
    return np.asarray(model.ridge.predict(z))


def tool_maps(
    lab: Lab, shuffled: Lab, tools: Tools, tool: int, every: int = 10
) -> tuple[list[dict[str, Any]], list[dict[str, float]]]:
    enc = Encoder(prepare_weights(RAW / "weights"))
    rng = np.random.default_rng(tool)
    real, fake = lab.base(tools).photo, shuffled.base(tools).photo
    f = lab.by[tool]
    f = f[f["photo_ok"] & (f["cut"] % every == 0)]
    maps, checks = [], []
    for i in range(len(f)):
        row = f.iloc[[i]]
        path = PROCESSED / "matwi" / f"set{tool:02d}" / "crops" / str(row["crop"].iloc[0])
        img = cv2.imread(str(path))
        if img is None:
            continue
        crop = locate.isolate(locate.relight(img), float(row["slope"].iloc[0]))
        pics = [crop] + [covered(crop, [k]) for k in range(COLS * ROWS)]
        feats = enc.encode(pics)
        a, b = estimate(real, lab, row, feats), estimate(fake, lab, row, feats)
        grid, other = a[0] - a[1:], b[0] - b[1:]
        top = [int(k) for k in np.argsort(-np.abs(grid))[:3]]
        rand = [int(k) for k in rng.choice(COLS * ROWS, 3, replace=False)]
        joint = estimate(real, lab, row, enc.encode([covered(crop, top), covered(crop, rand)]))
        checks.append(
            {
                "like_shuffled": float(np.corrcoef(np.abs(grid), np.abs(other))[0, 1]),
                "top": float(abs(a[0] - joint[0])),
                "random": float(abs(a[0] - joint[1])),
            }
        )
        grid_r = [int(v) for v in np.round(grid)]
        maps.append({"cut": int(row["cut"].iloc[0]), "grid": grid_r, "cols": COLS, "rows": ROWS})
    return maps, checks


def verdict(checks: list[dict[str, float]]) -> dict[str, Any]:
    like = float(np.nanmean([c["like_shuffled"] for c in checks]))
    wins = float(np.mean([c["top"] > c["random"] for c in checks]))
    return {
        "photos": len(checks),
        "similarity to a shuffled-label model": round(like, 2),
        "top patches matter more than random ones": round(wins, 2),
        "shown": bool(like < 0.5 and wins > 0.7),
    }
