"""The models, and the nesting that keeps every one of them blind to its test tool.

``Lab`` holds the cut table and fits on sets of training tools. Anything fitted is remembered under the
exact set of tools it was allowed to see, so nothing can quietly be reused across a fold.

    base(S)        sensor, photo, OpenCV and cut-number models fitted on tools S
    oof(S)         their predictions for each tool b in S from base(S - b)
    fusion(S)      stackers fitted on oof(S)
    fusion_oof(S)  fusion predictions for each tool b in S from fusion(S - b)
    bands(S)       ranges and probabilities calibrated on fusion_oof(S)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from secondlook import leakage

Tools = frozenset[int]
XGB_SENSOR: dict[str, Any] = {
    "n_estimators": 220, "max_depth": 3, "learning_rate": 0.05, "subsample": 0.7, "colsample_bytree": 0.3,
    "min_child_weight": 8, "reg_lambda": 5.0, "n_jobs": 6, "tree_method": "hist",
}  # fmt: skip
XGB_FUSE: dict[str, Any] = {
    "n_estimators": 120, "max_depth": 3, "learning_rate": 0.06, "subsample": 0.8, "colsample_bytree": 0.9,
    "min_child_weight": 20, "reg_lambda": 5.0, "n_jobs": 6, "tree_method": "hist",
}  # fmt: skip
AGES = (0, 0, 1, 3, 6, 12, 25)  # photo ages each training cut is shown with, besides 'no photo'
FUSE_COLS = ["sensor", "photo", "has_photo", "age", "sensor_at_photo", "drift", "anchored", "n_dead", "sharp"]
EDGE_FEATURES = 512  # encoder stage 3 over the first two thirds of the edge, the part that cuts


def tool_weights(tools: np.ndarray) -> np.ndarray:
    """Every tool counts the same, however many cuts it made."""
    _, inv, n = np.unique(tools, return_inverse=True, return_counts=True)
    w = 1.0 / n[inv]
    return np.asarray(w * len(tools) / w.sum())


@dataclass
class Base:
    sensor: Any
    photo: Any
    opencv: Any
    cut: Any
    mean: float


@dataclass
class State:
    """What is known at some (tool, cut): the sensors now and the last photo, if any."""

    tool: np.ndarray
    cut: np.ndarray
    photo_cut: np.ndarray  # -1: none yet
    x: pd.DataFrame
    y: np.ndarray


class PhotoModel:
    """Ridge on the encoder's edge features and the OpenCV measurements."""

    def __init__(self, cols: list[str], alpha: float) -> None:
        self.cols, self.alpha = cols, alpha

    def fit(self, df: pd.DataFrame, y: np.ndarray, w: np.ndarray) -> PhotoModel:
        x = df[self.cols].to_numpy(float)
        self.fill = np.nan_to_num(np.nanmedian(x, axis=0))
        self.scale = StandardScaler().fit(self._filled(x))
        z = np.clip(self.scale.transform(self._filled(x)), -6, 6)
        self.ridge = Ridge(self.alpha).fit(z, y, sample_weight=w)
        self.lo, self.hi = 0.0, float(y.max()) * 1.3
        return self

    def _filled(self, x: np.ndarray) -> np.ndarray:
        return np.where(np.isfinite(x), x, self.fill)

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        z = np.clip(self.scale.transform(self._filled(df[self.cols].to_numpy(float))), -6, 6)
        return np.clip(self.ridge.predict(z), self.lo, self.hi)


@dataclass
class Lab:
    df: pd.DataFrame
    final: tuple[int, ...] = ()
    seed: int = 0
    sensor_params: dict[str, Any] = field(default_factory=dict)
    use_cut: bool = False
    keep: str = "average"  # which fusion gives the estimate: average | late
    loss: str = "squared"  # squared | weighted | quantile | asymmetric
    photo_alpha: float = 3000.0
    guard: bool = True
    shuffle: bool = False

    def __post_init__(self) -> None:
        self.df = self.df.sort_values(["tool", "cut"]).reset_index(drop=True)
        self.df["wear_true"] = self.df["wear"]
        if self.shuffle:  # control: labels carry no information; scores are still taken on wear_true
            has = self.df["wear"].notna()
            rng = np.random.default_rng(self.seed + 99)
            self.df.loc[has, "wear"] = rng.permutation(self.df.loc[has, "wear"].to_numpy())
        self.by = {int(t): g.reset_index(drop=True) for t, g in self.df.groupby("tool")}
        self.s_cols = [
            c for c in self.df.columns
            if c.startswith(("r.s.", "tr.s.")) and not leakage.BANNED.search(c)
        ]  # fmt: skip
        self.e_cols = [c for c in self.df.columns if c.startswith("e.")][:EDGE_FEATURES]
        self.cv_cols = [c for c in self.df.columns if c.startswith("cv.")]
        self._memo: dict[tuple[str, Tools], Any] = {}

    # ---- data ------------------------------------------------------------------------------------
    def labelled(self, tools: Tools) -> pd.DataFrame:
        d = pd.concat([self.by[t] for t in sorted(tools)], ignore_index=True)
        d = d[d["wear"].notna()].reset_index(drop=True)
        return d

    def _memoized(self, kind: str, tools: Tools, make: Any) -> Any:
        key = (kind, tools)
        if key not in self._memo:
            self._memo[key] = make()
        return self._memo[key]

    def high_wear(self, y: np.ndarray) -> np.ndarray:
        """Weights that make rare worn cuts count up to three times as much."""
        if self.loss != "weighted":
            return np.ones(len(y))
        return np.asarray(1 + 2 * np.clip(y - 150, 0, 150) / 150)

    def objective(self) -> dict[str, Any]:
        if self.loss == "quantile":
            return {"objective": "reg:quantileerror", "quantile_alpha": 0.6}
        if self.loss == "asymmetric":
            return {"objective": asymmetric}
        return {}

    # ---- base models -----------------------------------------------------------------------------
    def base(self, tools: Tools) -> Base:
        return self._memoized("base", tools, lambda: self._fit_base(tools))

    def _fit_base(self, tools: Tools) -> Base:
        d = self.labelled(tools)
        y, g = d["wear"].to_numpy(float), d["tool"].to_numpy()
        w = tool_weights(g)
        xs = d[self.s_cols]
        if self.guard:
            rest = [t for t in self.by if t not in tools]
            leakage.check(xs, y, g, rest, self.final)
            leakage.columns(self.e_cols + self.cv_cols)
            leakage.locked(g.tolist(), self.final)
        w = w * self.high_wear(y)
        params = XGB_SENSOR | self.sensor_params | self.objective()
        sensor = xgb.XGBRegressor(
            **params, random_state=self.seed, base_score=float(np.average(y, weights=w))
        )
        # A second copy with one channel removed teaches the model to live without it.
        rng = np.random.default_rng(self.seed)
        gone = xs.copy()
        channel = np.array(["acc", "sound", "fx", "fy", "fz"])[rng.integers(0, 5, len(gone))]
        for c in np.unique(channel):
            cols = [k for k in self.s_cols if f".{c}." in k or c in k.split(".")[-1].split("_")]
            gone.loc[channel == c, cols] = np.nan
        sensor.fit(pd.concat([xs, gone]), np.r_[y, y], sample_weight=np.r_[w, 0.5 * w])
        p = d[d["photo_ok"]]
        py, pw = p["wear"].to_numpy(float), tool_weights(p["tool"].to_numpy())
        pw = pw * self.high_wear(py)
        photo = PhotoModel(self.e_cols + self.cv_cols, self.photo_alpha).fit(p, py, pw)
        opencv = PhotoModel(self.cv_cols, 30.0).fit(p, py, pw)
        cut = IsotonicRegression(out_of_bounds="clip").fit(d["cut"].to_numpy(float), y, sample_weight=w)
        return Base(sensor, photo, opencv, cut, float(np.average(y, weights=w)))

    def outputs(self, tools: Tools, tool: int, frame: pd.DataFrame | None = None) -> pd.DataFrame:
        """Base predictions for every cut of one tool the models did not train on."""
        leakage.tools(tools, [tool])
        if frame is None:
            key = (f"out{tool}", tools)
            if key not in self._memo:
                self._memo[key] = self._outputs(tools, self.by[tool])
            return self._memo[key]
        return self._outputs(tools, frame)

    def _outputs(self, tools: Tools, f: pd.DataFrame) -> pd.DataFrame:
        b = self.base(tools)
        out = f[["tool", "cut", "wear", "wear_true", "photo_ok"]].copy()
        out["sensor"] = np.clip(b.sensor.predict(f[self.s_cols]), 0, None)
        out["sensor"] = out["sensor"].where(f[self.s_cols].notna().any(axis=1))
        for name, m in (("photo", b.photo), ("opencv", b.opencv)):
            out[name] = np.nan
            ok = f["photo_ok"].to_numpy(bool)
            if ok.any():
                out.loc[ok, name] = m.predict(f[ok])
        out["cut_model"] = b.cut.predict(f["cut"].to_numpy(float))
        out["mean"] = b.mean
        out["n_dead"] = (
            f["dead"].fillna("").map(lambda s: len([p for p in s.split(",") if p])) if "dead" in f else 0
        )
        out["sharp"] = f.get("cv.sharpness", np.nan)
        out["wear_fit"] = f["wear"]
        return out

    def oof(self, tools: Tools) -> dict[int, pd.DataFrame]:
        return {t: self.outputs(tools - {t}, t) for t in sorted(tools)}

    # ---- states ----------------------------------------------------------------------------------
    def states(self, out: pd.DataFrame, cut: np.ndarray, photo_cut: np.ndarray) -> State:
        """Assemble fusion inputs. ``photo_cut`` must never be later than ``cut``."""
        if (photo_cut > cut).any():
            raise leakage.LeakError("a state uses a photo from the future")
        o = out.set_index("cut")
        s_now = o["sensor"].reindex(cut).to_numpy()
        s_now = np.where(np.isfinite(s_now), s_now, o["sensor"].ffill().reindex(cut).to_numpy())
        has = photo_cut >= 0
        at = np.where(has, photo_cut, cut)
        photo = np.where(has, o["photo"].reindex(at).to_numpy(), np.nan)
        s_at = np.where(has, o["sensor"].ffill().reindex(at).to_numpy(), np.nan)
        drift = s_now - s_at
        x = pd.DataFrame(
            {
                "sensor": s_now,
                "photo": photo,
                "has_photo": has.astype(float),
                "age": np.where(has, cut - photo_cut, np.nan),
                "sensor_at_photo": s_at,
                "drift": drift,
                "anchored": photo + drift,
                "n_dead": o["n_dead"].reindex(cut).to_numpy(float),
                "sharp": np.where(has, o["sharp"].reindex(at).to_numpy(), np.nan),
                "cut": cut.astype(float),
                "cut_model": o["cut_model"].reindex(cut).to_numpy(),
            }
        )
        y = o["wear_fit"].reindex(cut).to_numpy(float)
        return State(np.full(len(cut), int(out["tool"].iloc[0])), cut, photo_cut, x, y)

    def training_states(self, out: pd.DataFrame, rng: np.random.Generator) -> State:
        """Each labelled cut, seen with no photo and with photos of several ages."""
        lab = out[out["wear"].notna()]["cut"].to_numpy()
        shots = out[out["photo"].notna()]["cut"].to_numpy()
        cuts, when = [lab], [np.full(len(lab), -1)]
        for age in AGES:
            want = lab - (age if age < 2 else rng.integers(max(1, age // 2), age + 1, len(lab)))
            i = np.searchsorted(shots, want, side="right") - 1
            ok = i >= 0
            cuts.append(lab[ok])
            when.append(shots[i[ok]])
        st = self.states(out, np.concatenate(cuts), np.concatenate(when))
        # and some with the sensors silent, so a photo on its own can be read
        mute = np.flatnonzero((st.photo_cut >= 0) & (st.cut - st.photo_cut <= 3))[::3]
        quiet = st.x.iloc[mute].copy()
        quiet[["sensor", "sensor_at_photo", "drift", "anchored"]] = np.nan
        quiet = quiet.astype(float)
        quiet["n_dead"] = 5.0
        return State(
            np.r_[st.tool, st.tool[mute]], np.r_[st.cut, st.cut[mute]],
            np.r_[st.photo_cut, st.photo_cut[mute]],
            pd.concat([st.x, quiet], ignore_index=True), np.r_[st.y, st.y[mute]],
        )  # fmt: skip

    # ---- fusion ----------------------------------------------------------------------------------
    @property
    def fuse_cols(self) -> list[str]:
        return FUSE_COLS + (["cut", "cut_model"] if self.use_cut else [])

    def fusion(self, tools: Tools) -> Any:
        return self._memoized("fusion", tools, lambda: self._fit_fusion(tools))

    def stacked(self, tools: Tools) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
        rng = np.random.default_rng(self.seed)
        parts = [self.training_states(o, rng) for o in self.oof(tools).values()]
        x = pd.concat([p.x for p in parts], ignore_index=True)
        return x, np.concatenate([p.y for p in parts]), np.concatenate([p.tool for p in parts])

    def _fit_fusion(self, tools: Tools) -> Any:
        x, y, g = self.stacked(tools)
        w = tool_weights(g)
        params = dict(XGB_FUSE)
        cols = self.fuse_cols
        params["monotone_constraints"] = {
            c: 1 for c in cols if c in ("sensor", "photo", "anchored", "cut_model")
        }
        w = w * self.high_wear(y)
        params |= self.objective()
        model = xgb.XGBRegressor(**params, random_state=self.seed, base_score=float(np.average(y, weights=w)))
        model.fit(x[cols], y, sample_weight=w)
        return model

    def fuse(self, tools: Tools, st: State) -> np.ndarray:
        """The kept estimate. Falls back to the training mean when nothing at all is known."""
        if self.keep == "late":
            return self.late(tools, st)
        p = self.average(st)
        return np.where(np.isfinite(p), p, self.base(tools).mean)

    def late(self, tools: Tools, st: State) -> np.ndarray:
        return np.clip(self.fusion(tools).predict(st.x[self.fuse_cols]), 0, None)

    @staticmethod
    def average(st: State) -> np.ndarray:
        """The simplest fusion: the mean of what the sensors say now and what the last photo said, moved
        on by how far the sensor estimate has moved since."""
        x = st.x
        moved = np.where(np.isfinite(x["anchored"]), x["anchored"], x["photo"])
        a = np.stack([x["sensor"].to_numpy(float), np.clip(moved, 0, None)], axis=1)
        with np.errstate(invalid="ignore"):
            n = np.isfinite(a).sum(axis=1)
            return np.where(n > 0, np.nansum(a, axis=1) / np.maximum(n, 1), np.nan)

    def fusion_oof(self, tools: Tools) -> dict[int, tuple[State, np.ndarray]]:
        def make() -> dict[int, tuple[State, np.ndarray]]:
            res = {}
            for t in sorted(tools):
                s = tools - {t}
                st = self.training_states(self.outputs(s, t), np.random.default_rng(self.seed + t))
                res[t] = (st, self.fuse(s, st))
            return res

        return self._memoized("fusion_oof", tools, make)


def asymmetric(y_true: np.ndarray, y_pred: np.ndarray, sample_weight: Any = None) -> tuple[Any, Any]:
    """Squared error, three times as costly when a worn tool is called less worn than it is."""
    err = y_pred - y_true
    k = np.where((err < 0) & (y_true >= 150), 3.0, 1.0)
    w = 1.0 if sample_weight is None else sample_weight
    return k * err * w, k * np.ones_like(err) * w
