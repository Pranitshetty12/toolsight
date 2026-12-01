"""Model versions on disk: safe formats, checked hashes, frozen checks before promotion, one-step rollback.

A version is a folder named by the hash of its contents. It holds an XGBoost JSON file and one
safetensors file of plain numbers. Nothing is ever unpickled. ``live.json`` names the live version and
the ones before it, and is replaced atomically.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import xgboost as xgb
from safetensors.numpy import load_file, save_file
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from secondlook import calibrate
from secondlook.models import Base, Lab, PhotoModel, Tools

FILES = ("sensor.json", "numbers.safetensors", "manifest.json")
MAX_BYTES = 50_000_000


class ModelError(RuntimeError):
    """The model folder is missing, changed or malformed."""


@dataclass
class Loaded:
    sha: str
    tools: Tools
    s_cols: list[str]
    e_cols: list[str]
    cv_cols: list[str]
    base: Base
    bands: calibrate.Bands


def _digest(folder: Path) -> str:
    """Covers every file, the list of training tools and features included."""
    h = hashlib.sha256()
    for name in FILES:
        h.update(name.encode())
        h.update((folder / name).read_bytes())
    return h.hexdigest()


def _photo_numbers(prefix: str, m: PhotoModel) -> dict[str, np.ndarray]:
    return {
        f"{prefix}.fill": np.asarray(m.fill, float),
        f"{prefix}.mean": np.asarray(m.scale.mean_, float),
        f"{prefix}.scale": np.asarray(m.scale.scale_, float),
        f"{prefix}.coef": np.asarray(m.ridge.coef_, float).ravel(),
        f"{prefix}.intercept": np.atleast_1d(np.asarray(m.ridge.intercept_, float)),
        f"{prefix}.bounds": np.array([m.lo, m.hi]),
    }


def _photo_model(prefix: str, n: dict[str, np.ndarray], cols: list[str]) -> PhotoModel:
    m = PhotoModel(cols, 0.0)
    m.fill = n[f"{prefix}.fill"]
    m.scale = StandardScaler()
    m.scale.mean_, m.scale.scale_ = n[f"{prefix}.mean"], n[f"{prefix}.scale"]
    m.scale.var_ = m.scale.scale_**2
    m.scale.n_features_in_ = len(cols)
    m.ridge = Ridge()
    m.ridge.coef_, m.ridge.intercept_ = n[f"{prefix}.coef"], float(n[f"{prefix}.intercept"][0])
    m.ridge.n_features_in_ = len(cols)
    m.lo, m.hi = (float(v) for v in n[f"{prefix}.bounds"])
    return m


def save(lab: Lab, tools: Tools, root: Path) -> str:
    """Write a version and return its hash."""
    base, b = lab.base(tools), calibrate.bands(lab, tools)
    tmp = root / "incoming"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    base.sensor.get_booster().save_model(str(tmp / "sensor.json"))
    numbers = _photo_numbers("photo", base.photo) | _photo_numbers("opencv", base.opencv)
    numbers |= {
        "cut.x": np.asarray(base.cut.X_thresholds_, float),
        "cut.y": np.asarray(base.cut.y_thresholds_, float),
    }
    numbers |= {"mean": np.array([base.mean]), "centre": b.centre, "spread": b.spread}
    numbers |= {"low": np.array(b.low), "high": np.array(b.high)}
    numbers |= {"limits": np.array([b.gap_limit, b.inflate, b.novelty_limit])}
    for i, s in enumerate(b.scores):
        numbers[f"scores.{i}"] = s
    for h, g in b.growth.items():
        numbers[f"growth.{h}"] = np.r_[g.intercept, g.slope, g.scores]
    save_file({k: np.ascontiguousarray(v) for k, v in numbers.items()}, str(tmp / "numbers.safetensors"))
    manifest = {
        "tools": sorted(tools), "seed": lab.seed, "s_cols": lab.s_cols,
        "e_cols": lab.e_cols, "cv_cols": lab.cv_cols,
    }  # fmt: skip
    (tmp / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8", newline="")
    sha = _digest(tmp)
    final = root / sha
    if final.exists():
        shutil.rmtree(tmp)
    else:
        tmp.replace(final)
    return sha


def load(sha: str, root: Path) -> Loaded:
    if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise ModelError("a model is named by its hash")
    folder = root / sha
    extra = {p.name for p in folder.glob("*")} - set(FILES) if folder.exists() else set()
    if not folder.exists() or extra or any(not (folder / f).exists() for f in FILES):
        raise ModelError("model folder is missing files or has extra ones")
    if sum((folder / f).stat().st_size for f in FILES) > MAX_BYTES:
        raise ModelError("model is too large")
    if _digest(folder) != sha:
        raise ModelError("model files do not match their hash")
    try:
        m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        n = load_file(str(folder / "numbers.safetensors"))
        booster = xgb.XGBRegressor()
        booster.load_model(str(folder / "sensor.json"))
        cut = IsotonicRegression(out_of_bounds="clip").fit(n["cut.x"], n["cut.y"])
        photo_cols = m["e_cols"] + m["cv_cols"]
        base = Base(
            booster, _photo_model("photo", n, photo_cols), _photo_model("opencv", n, m["cv_cols"]), cut,
            float(n["mean"][0]),
        )  # fmt: skip
        scores = [n[f"scores.{i}"] for i in range(len(calibrate.BUCKETS))]
        growth = {
            int(k.split(".")[1]): calibrate.Growth(float(v[0]), float(v[1]), v[2:], np.ones(len(v) - 2))
            for k, v in n.items()
            if k.startswith("growth.")
        }
        gap, inflate, novel = (float(v) for v in n["limits"])
        bands = calibrate.Bands(
            scores, [np.ones(len(s)) for s in scores], n["low"].tolist(), n["high"].tolist(), growth,
            gap, inflate, novel, n["centre"], n["spread"],
        )  # fmt: skip
    except ModelError:
        raise
    except Exception as exc:  # any malformed file is the same refusal
        raise ModelError(f"model could not be read: {type(exc).__name__}") from exc
    return Loaded(sha, frozenset(m["tools"]), m["s_cols"], m["e_cols"], m["cv_cols"], base, bands)


def attach(model: Loaded, lab: Lab) -> Tools:
    """Let a Lab predict with a loaded model instead of fitting one."""
    if lab.s_cols != model.s_cols or lab.e_cols != model.e_cols or lab.cv_cols != model.cv_cols:
        raise ModelError("the features do not match the ones this model was trained on")
    lab._memo[("base", model.tools)] = model.base
    lab._memo[("bands", model.tools)] = model.bands
    return model.tools


# ---- which version is live ---------------------------------------------------------------------------
def _state(root: Path) -> dict[str, Any]:
    p = root / "live.json"
    return dict(json.loads(p.read_text())) if p.exists() else {"live": None, "before": []}


def _write(root: Path, state: dict[str, Any]) -> None:
    tmp = root / "live.tmp"
    tmp.write_text(json.dumps(state, indent=1))
    tmp.replace(root / "live.json")


def live(root: Path) -> str | None:
    sha = _state(root)["live"]
    return None if sha is None else str(sha)


CHECKS = ("overall", "worn", "control")


def frozen_checks(candidate: dict[str, float], current: dict[str, float] | None) -> dict[str, bool]:
    """A new version may not be clearly worse on the frozen tools, and its control must still work.

    Both sides are errors measured on the same frozen held-out states: ``overall``, ``worn`` and
    ``swapped`` (error with another tool's photo).
    """
    out = {"control": candidate["swapped"] > candidate["overall"] + 3.0}
    for k in ("overall", "worn"):
        bad = not np.isfinite(candidate[k])
        out[k] = not bad and (current is None or candidate[k] <= current[k] + 3.0)
    return out


def promote(sha: str, root: Path, checks: dict[str, bool]) -> bool:
    """Make a version live only if every frozen check passed."""
    load(sha, root)
    if set(checks) != set(CHECKS) or not all(checks.values()):
        return False
    s = _state(root)
    if s["live"] == sha:
        return True
    before = [s["live"], *s["before"]] if s["live"] else s["before"]
    _write(root, {"live": sha, "before": before[:10]})
    return True


def rollback(root: Path) -> str:
    """Back to the version before. It is loaded and checked first, so a broken one is never made live."""
    s = _state(root)
    if not s["before"]:
        raise ModelError("there is no earlier version to go back to")
    target = s["before"][0]
    load(target, root)
    _write(root, {"live": target, "before": s["before"][1:]})
    return str(target)
