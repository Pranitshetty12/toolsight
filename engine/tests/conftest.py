from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from secondlook.models import Lab

TOOLS = (1, 2, 3, 4, 5)


def make_tools(tools=TOOLS, n: int = 60, seed: int = 0) -> pd.DataFrame:
    """Synthetic tools whose wear is visible in photos and, less clearly, audible in sensors."""
    rng = np.random.default_rng(seed)
    parts = []
    for t in tools:
        rate = rng.uniform(2.5, 6.5)
        wear = 25 + rate * np.arange(n) + rng.normal(0, 6, n)
        d = pd.DataFrame({"tool": t, "cut": np.arange(n), "wear": wear.round(-1)})
        d["photo_ok"] = rng.random(n) > 0.08
        d.loc[rng.random(n) < 0.05, "wear"] = np.nan
        d["dead"] = ""
        for c in ("acc", "sound", "fx", "fy", "fz"):
            for k in range(3):
                v = wear / 100 + rng.normal(0, 0.45, n)
                d[f"s.{c}.f{k}"] = v + rng.normal(0, 1)
                d[f"r.s.{c}.f{k}"] = v - v[:3].mean()
        e = np.outer(wear / 100, rng.normal(0, 0, 12) + np.linspace(-1, 1, 12)) + rng.normal(0, 0.15, (n, 12))
        for j in range(12):
            d[f"e.{j}"] = e[:, j]
        d["cv.bright"] = wear / 300 + rng.normal(0, 0.2, n)
        d["cv.sharpness"] = 10 + rng.normal(0, 1, n)
        bad = ~d["photo_ok"]
        d.loc[bad, [c for c in d if c.startswith(("e.", "cv."))]] = np.nan
        parts.append(d)
    return pd.concat(parts, ignore_index=True)


@pytest.fixture(scope="session")
def tools_df() -> pd.DataFrame:
    return make_tools()


@pytest.fixture(scope="session")
def lab(tools_df) -> Lab:
    fast = {"n_estimators": 60, "n_jobs": 2}
    return Lab(tools_df, sensor_params=fast, photo_alpha=10.0)  # few synthetic photo features
