"""Ranges, probabilities and forecasts, calibrated on tools the estimate was not fitted on.

Everything rests on one object: the spread of (truth - estimate) over out-of-fold training tools,
each tool counted equally. It is kept per kind of state (no photo, fresh photo, older photo) because a
fresh photo really is worth more than an old one.

Where this breaks: ranges assume a new tool behaves like one drawn from the same pool. With eight
training tools that pool is small, so 90% is a target and the measured coverage is what counts.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from secondlook.models import Lab, State, Tools, tool_weights

BUCKETS = ("no photo", "fresh photo", "older photo", "old photo")
FRESH, OLDER = 2, 10
MAX_AHEAD = 40
LEVEL = 0.90
SMOOTH = 0.12  # score units; avoids steps in probabilities made of few tools


def bucket(has_photo: np.ndarray, age: np.ndarray) -> np.ndarray:
    a = np.nan_to_num(age, nan=0.0)
    return np.where(has_photo < 0.5, 0, np.where(a <= FRESH, 1, np.where(a <= OLDER, 2, 3)))


def scale(pred: np.ndarray) -> np.ndarray:
    """Errors grow with wear."""
    return np.asarray(20.0 + 0.25 * np.clip(pred, 0, None))


def weighted_quantile(v: np.ndarray, w: np.ndarray, q: float) -> float:
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return float(np.interp(q * c[-1], c - w[o] / 2, v[o]))


def compress(v: np.ndarray, w: np.ndarray, points: int = 150) -> np.ndarray:
    """The same distribution as equally likely points: many times faster to evaluate."""
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return np.asarray(np.interp((np.arange(points) + 0.5) / points * c[-1], c - w[o] / 2, v[o]))


def _tail(scores: np.ndarray, w: np.ndarray, at: np.ndarray) -> np.ndarray:
    """P(score >= at), as a smoothed, tool-weighted share."""
    out = np.empty(len(at))
    for i in range(0, len(at), 512):
        z = (at[i : i + 512, None] - scores[None, :]) / SMOOTH
        out[i : i + 512] = (w[None, :] / (1 + np.exp(np.clip(z * 1.7, -40, 40)))).sum(axis=1)
    return out / w.sum()


@dataclass
class Growth:
    intercept: float
    slope: float
    scores: np.ndarray
    weights: np.ndarray


@dataclass
class Bands:
    scores: list[np.ndarray]
    weights: list[np.ndarray]
    low: list[float]
    high: list[float]
    growth: dict[int, Growth]
    gap_limit: float  # expected |sensors - photo|, 95th percentile
    inflate: float  # how much wider ranges must be when the two disagree
    novelty_limit: float
    centre: np.ndarray
    spread: np.ndarray

    def disagreement(self, st: State) -> np.ndarray:
        gap = np.abs(st.x["sensor_at_photo"] - st.x["photo"]).to_numpy(float)
        fresh = np.nan_to_num(st.x["age"].to_numpy(float), nan=1e9) <= OLDER
        return np.asarray(fresh & (np.nan_to_num(gap) > self.gap_limit))

    def range(self, pred: np.ndarray, st: State) -> tuple[np.ndarray, np.ndarray]:
        b = bucket(st.x["has_photo"].to_numpy(), st.x["age"].to_numpy(float))
        k = np.where(self.disagreement(st), self.inflate, 1.0)
        lo = np.array(self.low)[b] * k
        hi = np.array(self.high)[b] * k
        s = scale(pred)
        return np.clip(pred + lo * s, 0, None), np.clip(pred + hi * s, 0, None)

    def p_at_least(self, pred: np.ndarray, st: State, limit: float) -> np.ndarray:
        b = bucket(st.x["has_photo"].to_numpy(), st.x["age"].to_numpy(float))
        at = (limit - pred) / scale(pred)
        out = np.zeros(len(pred))
        for i in range(len(BUCKETS)):
            m = b == i
            if m.any():
                out[m] = _tail(self.scores[i], self.weights[i], at[m])
        return out

    def p_within(self, pred: np.ndarray, st: State, limit: float, ahead: int) -> np.ndarray:
        """P(wear reaches the limit ``ahead`` cuts from now)."""
        now = self.p_at_least(pred, st, limit)
        if ahead <= 0:
            return now
        g = self.growth[min(self.growth, key=lambda h: abs(h - ahead))]
        rate = pred / (st.cut + 5.0)
        future = pred + np.clip(g.intercept + g.slope * rate * ahead, 0, None)
        return np.maximum(now, _tail(g.scores, g.weights, (limit - future) / scale(pred)))

    def remaining(self, pred: np.ndarray, st: State, limit: float) -> np.ndarray:
        """Cuts until the limit as (earliest, middle, latest); MAX_AHEAD + 1 means 'more than that'."""
        hs = sorted(self.growth)
        curve = np.stack([self.p_within(pred, st, limit, h) for h in [0, *hs]], axis=1)
        curve = np.maximum.accumulate(curve, axis=1)
        grid = np.array([0, *hs], float)
        out = np.full((len(pred), 3), MAX_AHEAD + 1.0)
        for j, q in enumerate((0.1, 0.5, 0.9)):
            hit = curve >= q
            any_hit = hit.any(axis=1)
            out[any_hit, j] = grid[hit[any_hit].argmax(axis=1)]
        return out

    def novelty(self, raw: np.ndarray) -> np.ndarray:
        return mean_distance(raw, self.centre, self.spread)


def raw_matrix(lab: Lab, tools: list[int]) -> tuple[np.ndarray, np.ndarray]:
    cols = [c for c in lab.df.columns if c.startswith("s.") and c not in ("s.clear", "s.seconds_cut")]
    parts = [lab.by[t][cols].to_numpy(float) for t in tools]
    return np.concatenate(parts), np.concatenate(
        [np.full(len(p), t) for p, t in zip(parts, tools, strict=True)]
    )


def mean_distance(x: np.ndarray, centre: np.ndarray, spread: np.ndarray) -> np.ndarray:
    """Mean distance from the training sounds over the channels that are alive."""
    z = np.clip(np.abs((x - centre) / spread), 0, 8)
    n = np.isfinite(z).sum(axis=1)
    return np.asarray(np.where(n > 0, np.nansum(z, axis=1) / np.maximum(n, 1), np.nan))


def _stats(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    c = np.nanmedian(x, axis=0)
    s = np.nanmedian(np.abs(x - c), axis=0) * 1.48
    return c, np.where(np.isfinite(s) & (s > 1e-9), s, 1.0)


def bands(lab: Lab, tools: Tools) -> Bands:
    return lab._memoized("bands", tools, lambda: _bands(lab, tools))


def _bands(lab: Lab, tools: Tools) -> Bands:
    rows = lab.fusion_oof(tools)
    pred = np.concatenate([p for _, p in rows.values()])
    y = np.concatenate([s.y for s, _ in rows.values()])
    has = np.concatenate([s.x["has_photo"].to_numpy() for s, _ in rows.values()])
    age = np.concatenate([s.x["age"].to_numpy(float) for s, _ in rows.values()])
    g = np.concatenate([s.tool for s, _ in rows.values()])
    cut = np.concatenate([s.cut for s, _ in rows.values()])
    gap = np.concatenate(
        [np.abs(s.x["sensor_at_photo"] - s.x["photo"]).to_numpy(float) for s, _ in rows.values()]
    )
    r = (y - pred) / scale(pred)
    b = bucket(has, age)
    scores, weights, low, high = [], [], [], []
    for i in range(len(BUCKETS)):
        m = (b == i) & np.isfinite(r)
        w = tool_weights(g[m])
        scores.append(compress(r[m], w))
        weights.append(np.ones(len(scores[-1])))
        low.append(weighted_quantile(r[m], w, (1 - LEVEL) / 2))
        high.append(weighted_quantile(r[m], w, 1 - (1 - LEVEL) / 2))
    fresh = np.isfinite(gap) & (b >= 1) & (b <= 2)
    limit = weighted_quantile(gap[fresh], tool_weights(g[fresh]), 0.95)
    far, near = fresh & (gap > limit), fresh & (gap <= limit)
    q_far = weighted_quantile(np.abs(r[far]), tool_weights(g[far]), 0.9) if far.any() else 0.0
    q_near = weighted_quantile(np.abs(r[near]), tool_weights(g[near]), 0.9)
    growth = {h: _growth(lab, g, cut, pred, h) for h in (*range(1, 11), 12, 15, 20, 25, 30, MAX_AHEAD)}
    order = sorted(tools)
    x, gx = raw_matrix(lab, order)
    centre, spread = _stats(x)
    away = []
    for t in order:
        c, s = _stats(x[gx != t])
        away.append(float(np.nanpercentile(mean_distance(x[gx == t], c, s), 90)))
    return Bands(
        scores, weights, low, high, growth, limit, float(np.clip(q_far / max(q_near, 1e-6), 1.0, 3.0)),
        float(max(away)), centre, spread,
    )  # fmt: skip


def _growth(lab: Lab, g: np.ndarray, cut: np.ndarray, pred: np.ndarray, h: int) -> Growth:
    """How far the truth moves past the estimate ``h`` cuts later, on out-of-fold training tools."""
    later = np.full(len(pred), np.nan)
    for t in np.unique(g):
        f = lab.by[int(t)]
        med = f["wear"].rolling(5, center=True, min_periods=1).median().to_numpy(float)
        when = cut[g == t] + h
        ok = when < len(med)
        v = np.full(len(when), np.nan)
        v[ok] = med[when[ok]]
        later[g == t] = v
    m = np.isfinite(later)
    rate = pred[m] / (cut[m] + 5.0) * h
    w = tool_weights(g[m])
    d = later[m] - pred[m]
    mr, md = np.average(rate, weights=w), np.average(d, weights=w)
    slope = np.average((rate - mr) * (d - md), weights=w) / (np.average((rate - mr) ** 2, weights=w) + 50.0)
    slope = float(np.clip(slope, 0.0, 1.5))
    inter = float(md - slope * mr)
    future = pred[m] + np.clip(inter + slope * rate, 0, None)
    points = compress((later[m] - future) / scale(pred[m]), w)
    return Growth(inter, slope, points, np.ones(len(points)))
