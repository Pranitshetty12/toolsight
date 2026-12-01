"""The gate at M3: does fusion use both sources, and are the controls working?

Development tools only. Every number is per held-out tool, averaged over tools.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from secondlook import leakage
from secondlook.gated import gated
from secondlook.models import Lab, State, Tools
from secondlook.stats import tool_interval

SEEDS = (0, 1, 2, 3, 4)


def fresh_states(lab: Lab, out: pd.DataFrame) -> State:
    """Every labelled cut with a usable photo, seen with that photo."""
    m = out["wear_true"].notna() & out["photo"].notna()
    c = out.loc[m, "cut"].to_numpy()
    st = lab.states(out, c, c.copy())
    st.y = out.loc[m, "wear_true"].to_numpy(float)
    return st


def mae(y: np.ndarray, p: np.ndarray) -> float:
    e = np.abs(y - p)
    return float(np.nanmean(e)) if np.isfinite(e).any() else float("nan")


def swapped(lab: Lab, tools: Tools, tool: int, how: str, rng: np.random.Generator) -> pd.DataFrame:
    """The held-out tool's table with its photos replaced. Labels and sensors stay."""
    f = lab.by[tool].copy()
    ok = np.flatnonzero(f["photo_ok"].to_numpy(bool))
    cols = lab.e_cols + lab.cv_cols
    if how == "other tool":
        others = pd.concat([lab.by[t] for t in lab.by if t != tool])
        others = others[others["photo_ok"]]
        f.loc[ok, cols] = others.iloc[rng.integers(0, len(others), len(ok))][cols].to_numpy()
    elif how == "other stage":
        f.loc[ok, cols] = f.loc[np.roll(ok, len(ok) // 2), cols].to_numpy()
    elif how == "blank":
        f["photo_ok"] = False
    elif how == "silent sensors":
        f[lab.s_cols] = np.nan
        f["dead"] = "acc:test,sound:test,fx:test,fy:test,fz:test"
    return f


def run_seed(df: pd.DataFrame, tools: tuple[int, ...], seed: int, **kw: Any) -> list[dict[str, Any]]:
    lab = Lab(df, seed=seed, **kw)
    with_cut = Lab(df, seed=seed, use_cut=True, **kw)
    with_cut._memo = {}
    rows = []
    for t in tools:
        train = frozenset(tools) - {t}
        with_cut._memo |= {k: v for k, v in lab._memo.items() if k[0] == "base" or k[0].startswith("out")}
        out = lab.outputs(train, t)
        st = fresh_states(lab, out)
        o = out.set_index("cut")
        row: dict[str, Any] = {"seed": seed, "tool": t, "n": len(st.y), "worn": int((st.y >= 200).sum())}
        preds = {
            "mean": o["mean"].reindex(st.cut).to_numpy(),
            "cut number": o["cut_model"].reindex(st.cut).to_numpy(),
            "sensors": st.x["sensor"].to_numpy(),
            "photo": st.x["photo"].to_numpy(),
            "opencv": o["opencv"].reindex(st.cut).to_numpy(),
            "average": lab.average(st),
            "late fusion": lab.late(train, st),
            "late fusion + cut": with_cut.late(train, st),
            "gated network": gated(lab, train).predict(st)[0],
        }
        none = lab.states(out, st.cut, np.full(len(st.cut), -1))
        preds["late fusion, no photo"] = lab.late(train, none)
        shots = out.loc[out["photo"].notna(), "cut"].to_numpy()
        i = np.searchsorted(shots, st.cut - 12, side="right") - 1
        old = lab.states(out, st.cut, np.where(i >= 0, shots[np.maximum(i, 0)], -1))
        preds["late fusion, old photo"] = lab.late(train, old)
        preds["average, old photo"] = lab.fuse(train, old)
        rng = np.random.default_rng(seed)
        for how in ("other tool", "other stage", "silent sensors"):
            alt = lab.outputs(train, t, swapped(lab, train, t, how, rng))
            st2 = lab.states(alt, st.cut, st.cut.copy())
            preds[f"control: {how}"] = lab.late(train, st2)
            preds[f"control: {how} (average)"] = lab.fuse(train, st2)
            if how != "silent sensors":
                preds[f"control: {how} (photo model)"] = st2.x["photo"].to_numpy()
        for k, p in preds.items():
            row[k] = mae(st.y, p)
            w = st.y >= 200
            row[f"{k}|worn"] = mae(st.y[w], p[w]) if w.any() else np.nan
        rows.append(row)
    return rows


def planted_leak(df: pd.DataFrame, tools: tuple[int, ...]) -> str:
    """Plant the label as a feature and confirm training refuses."""
    bad = df.copy()
    bad["r.s.planted"] = bad["wear"] * 1.0001
    try:
        Lab(bad).base(frozenset(tools[1:]))
    except leakage.LeakError as exc:
        return str(exc)
    return ""


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    d = pd.DataFrame(rows)
    per = d.groupby("tool").mean(numeric_only=True)
    names = [c for c in per.columns if c not in ("seed", "n", "worn")]
    res: dict[str, Any] = {"tools": len(per), "seeds": int(d["seed"].nunique()), "mae": {}, "paired": {}}
    for k in names:
        m, lo, hi = tool_interval(per[k].to_numpy())
        res["mae"][k] = {"mean": round(m, 1), "low": round(lo, 1), "high": round(hi, 1)}
    single = min(("sensors", "photo"), key=lambda k: per[k].mean())
    res["best_single"] = single
    for a, b in (
        ("late fusion", single), ("late fusion", "cut number"), ("late fusion", "average"),
        ("average", single), ("photo", "cut number"), ("sensors", "cut number"), ("photo", "opencv"),
        ("late fusion + cut", "late fusion"), ("gated network", "late fusion"),
        ("control: other tool", "late fusion"),
        ("control: other stage", "late fusion"), ("late fusion, no photo", "late fusion"),
        ("control: silent sensors", "late fusion"), ("average", "gated network"),
        ("control: other tool (average)", "average"), ("control: other stage (average)", "average"),
        ("average, old photo", "average"),
    ):  # fmt: skip
        m, lo, hi = tool_interval((per[a] - per[b]).to_numpy())
        res["paired"][f"{a} - {b}"] = {"diff": round(m, 1), "low": round(lo, 1), "high": round(hi, 1)}
    res["per_tool"] = {
        int(t): {k: round(float(v), 1) for k, v in r.items()} for t, r in per[names].iterrows()
    }
    res["runs"] = [
        {"seed": int(s), **{k: round(float(g[k].mean()), 2) for k in ("sensors", "photo", "late fusion")}}
        for s, g in d.groupby("seed")
    ]
    return res


def shard(df: pd.DataFrame, tools: tuple[int, ...], seed: int, loss: str = "squared") -> dict[str, Any]:
    """One seed's rows, plus the shuffled-label control for the first two seeds."""
    res: dict[str, Any] = {"seed": seed, "rows": run_seed(df, tools, seed, loss=loss)}
    main = loss == "squared"
    res["shuffled"] = run_seed(df, tools, seed, shuffle=True) if seed < 2 and main else []
    res["planted_leak"] = planted_leak(df, tools) if seed == 0 else ""
    return res


def merge(shards: list[dict[str, Any]]) -> dict[str, Any]:
    shards = sorted(shards, key=lambda s: s["seed"])
    res = summary([r for s in shards for r in s["rows"]])
    if not any(s["shuffled"] for s in shards):
        return res  # a loss variant: only the comparison is wanted
    sh = pd.DataFrame([r for s in shards for r in s["shuffled"]]).groupby("tool").mean(numeric_only=True)
    res["shuffled"] = {k: round(float(sh[k].mean()), 1) for k in ("mean", "sensors", "photo", "late fusion")}
    res["planted_leak"] = "".join(s["planted_leak"] for s in shards)
    p = res["paired"]
    res["checks"] = {
        "photo of another tool hurts": p["control: other tool - late fusion"]["low"] > 0,
        "photo of another stage hurts": p["control: other stage - late fusion"]["diff"] > 0,
        "both hurt the kept average": p["control: other tool (average) - average"]["low"] > 0
        and p["control: other stage (average) - average"]["diff"] > 0,
        "blank photo hurts": p["late fusion, no photo - late fusion"]["diff"] > 0,
        "shuffled labels remove skill": res["shuffled"]["late fusion"] >= 0.97 * res["shuffled"]["mean"],
        "planted leak is caught": bool(res["planted_leak"]),
    }
    return res


def dump(res: dict[str, Any]) -> str:
    return json.dumps(res, indent=1) + "\n"
