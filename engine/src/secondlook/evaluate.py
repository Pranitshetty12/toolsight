"""Every table in docs/EVALUATION.md comes from here. Nothing is typed in by hand.

``run`` evaluates held-out tools: each one is predicted by models that never saw it. With ``train``
given, all evaluated tools share that fixed training set (the final run); otherwise leave-one-out.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np
import pandas as pd

from secondlook import calibrate, policy, truth
from secondlook.gate import fresh_states, mae
from secondlook.models import Lab, State, Tools
from secondlook.stats import ratio_interval, tool_interval

LIMIT = truth.MAIN_LIMIT
SWEEP = {
    "photo": (0.25, 0.5, 1.0, 2.0, 4.0, 8.0),
    "worn_cut": (1.0, 2.0, 4.0, 8.0, 16.0),
    "early_cut": (0.1, 0.25, 0.5, 1.0, 2.0),
}
POLICIES = (
    "never look", "always look", "every 10th cut", "random looks", "sensor threshold", "cut number",
    "look policy", "look policy, no caution", "perfect hindsight",
)  # fmt: skip


# ---- wear ----------------------------------------------------------------------------------------
def wear_rows(lab: Lab, train: Tools, tool: int, seed: int) -> list[dict[str, Any]]:
    """One row per labelled cut with a usable photo, with every model's estimate."""
    out = lab.outputs(train, tool)
    st = fresh_states(lab, out)
    b = calibrate.bands(lab, train)
    o = out.set_index("cut")
    types = lab.by[tool].set_index("cut")["wear_type"].reindex(st.cut).fillna("not given").to_numpy()
    none = lab.states(out, st.cut, np.full(len(st.cut), -1))
    shots = out.loc[out["photo"].notna(), "cut"].to_numpy()
    i = np.searchsorted(shots, st.cut - 12, side="right") - 1
    old = lab.states(out, st.cut, np.where(i >= 0, shots[np.maximum(i, 0)], -1))
    pf, pn, po = lab.fuse(train, st), lab.fuse(train, none), lab.fuse(train, old)
    late = lab.late(train, st)
    lo, hi = b.range(pf, st)
    lo0, hi0 = b.range(pn, none)
    lo1, hi1 = b.range(po, old)
    dis = b.disagreement(st)
    cross = true_crossing(lab, tool)
    rem = b.remaining(pf, st, LIMIT)
    rows = []
    for k in range(len(st.y)):
        c = int(st.cut[k])
        rows.append(
            {
                "seed": seed, "tool": tool, "cut": c, "wear": st.y[k], "type": types[k],
                "cut number": o["cut_model"].loc[c], "sensors": st.x["sensor"].iloc[k],
                "photo": st.x["photo"].iloc[k], "opencv": o["opencv"].loc[c],
                "average": pf[k], "late fusion": late[k], "no photo": pn[k], "old photo": po[k],
                "low": lo[k], "high": hi[k], "low_none": lo0[k], "high_none": hi0[k],
                "low_old": lo1[k], "high_old": hi1[k], "has_old": bool(old.photo_cut[k] >= 0),
                "disagree": bool(dis[k]), "p_worn": b.p_at_least(pf[k : k + 1], _one(st, k), LIMIT)[0],
                "rem_low": rem[k, 0], "rem_mid": rem[k, 1], "rem_high": rem[k, 2],
                "rem_true": np.nan if cross is None or c >= cross else cross - c,
                "crossed_tool": cross is not None, "n_dead": o["n_dead"].loc[c],
            }
        )  # fmt: skip
    return rows


def _one(st: State, k: int) -> State:
    return State(
        st.tool[k : k + 1], st.cut[k : k + 1], st.photo_cut[k : k + 1], st.x.iloc[k : k + 1], st.y[k : k + 1]
    )


def wear_tables(rows: pd.DataFrame) -> dict[str, Any]:
    names = ["cut number", "sensors", "photo", "opencv", "average", "late fusion", "no photo", "old photo"]
    res: dict[str, Any] = {"rows": int(len(rows) / rows["seed"].nunique()), "mae": {}}
    err = rows[["seed", "tool", "wear", "type"]].copy()
    for n in names:
        err[n] = (rows[n] - rows["wear"]).abs()
    worn = err["wear"] >= LIMIT
    for label, e in (("all", err), ("worn", err[worn]), ("not worn", err[~worn])):
        per = e.groupby("tool")[names].mean()
        res["mae"][label] = {
            n: dict(
                zip(
                    ("mean", "low", "high"),
                    (round(v, 1) for v in tool_interval(per[n].to_numpy())),
                    strict=True,
                )
            )
            | {"tools": int(per[n].notna().sum())}
            for n in names
        }
    res["bias_worn"] = {
        n: round(
            float((rows[n] - rows["wear"])[rows["wear"] >= LIMIT].groupby(rows["tool"]).mean().mean()), 1
        )
        for n in names
    }
    res["by_type"] = {
        str(t): {n: round(float(g.groupby("tool")[n].mean().mean()), 1) for n in names}
        | {"photos": int(len(g) / rows["seed"].nunique()), "tools": int(g["tool"].nunique())}
        for t, g in err.groupby("type")
    }
    res["per_tool"] = {
        int(t): {n: round(float(g[n].mean()), 1) for n in names}
        | {"photos": int(len(g) / rows["seed"].nunique())}
        for t, g in err.groupby("tool")
    }
    single = min(("sensors", "photo"), key=lambda k: res["mae"]["all"][k]["mean"])
    per = err.groupby("tool")[names].mean()
    res["best_single"] = single
    res["gain"] = {
        f"average - {n}": [round(v, 1) for v in tool_interval((per["average"] - per[n]).to_numpy())]
        for n in ("cut number", "sensors", "photo", "late fusion", "opencv")
    }
    res["runs"] = [
        {"seed": int(str(s)), **{n: round(float(g.groupby("tool")[n].mean().mean()), 2) for n in names}}
        for s, g in err.groupby("seed")
    ]
    return res


def coverage_tables(rows: pd.DataFrame) -> dict[str, Any]:
    inside = (rows["wear"] >= rows["low"]) & (rows["wear"] <= rows["high"])
    inside0 = (rows["wear"] >= rows["low_none"]) & (rows["wear"] <= rows["high_none"])
    worn = rows["wear"] >= LIMIT
    res: dict[str, Any] = {"target": calibrate.LEVEL}
    for label, m in (
        ("all", np.ones(len(rows), bool)),
        ("worn", worn.to_numpy()),
        ("not worn", ~worn.to_numpy()),
    ):
        g = rows[m]["tool"]
        res[label] = {
            "with photo": [round(v, 3) for v in tool_interval(inside[m].groupby(g).mean().to_numpy())],
            "no photo": [round(v, 3) for v in tool_interval(inside0[m].groupby(g).mean().to_numpy())],
            "width with photo": round(float((rows["high"] - rows["low"])[m].groupby(g).mean().mean()), 1),
            "width no photo": round(
                float((rows["high_none"] - rows["low_none"])[m].groupby(g).mean().mean()), 1
            ),
            "tools": int(g.nunique()),
        }
    old = rows["has_old"]
    in_old = (rows["wear"] >= rows["low_old"]) & (rows["wear"] <= rows["high_old"])
    res["trust"] = {
        name: {
            "inside": round(float(ok[m].groupby(rows["tool"][m]).mean().mean()), 3),
            "photos": int(m.sum() / rows["seed"].nunique()),
            "tools": int(rows["tool"][m].nunique()),
        }
        for name, ok, m in (
            ("fresh photo", inside, np.ones(len(rows), bool)),
            ("older photo", in_old, old.to_numpy(bool)),
            ("no photo", inside0, np.ones(len(rows), bool)),
        )
    }
    d = rows["disagree"]
    e = (rows["average"] - rows["wear"]).abs()
    res["disagreement"] = {
        "share": round(float(d.mean()), 3),
        "mae when they agree": round(float(e[~d].mean()), 1),
        "mae when they disagree": round(float(e[d].mean()), 1) if d.any() else None,
        "coverage when they disagree": round(float(inside[d].mean()), 3) if d.any() else None,
    }
    r = rows[rows["rem_true"].notna()]
    far = r["rem_true"].clip(upper=calibrate.MAX_AHEAD + 1)
    ok = (far >= r["rem_low"]) & (far <= r["rem_high"])
    res["remaining"] = {
        "tools": int(r["tool"].nunique()),
        "coverage of 10-90% range": [
            round(v, 3) for v in tool_interval(ok.groupby(r["tool"]).mean().to_numpy())
        ],
        "median width in cuts": round(float((r["rem_high"] - r["rem_low"]).median()), 1) if len(r) else None,
    }
    return res


# ---- warning ---------------------------------------------------------------------------------------
def warn_states(lab: Lab, train: Tools, tool: int, look: bool) -> tuple[pd.DataFrame, np.ndarray, State]:
    out = lab.outputs(train, tool)
    c = out["cut"].to_numpy()
    shots = out.loc[out["photo"].notna(), "cut"].to_numpy()
    if look and len(shots):
        i = np.searchsorted(shots, c, side="right") - 1
        when = np.where(i >= 0, shots[np.maximum(i, 0)], -1)
    else:
        when = np.full(len(c), -1)
    st = lab.states(out, c, when)
    return out, lab.fuse(train, st), st


def alarm_level(p: np.ndarray, y: np.ndarray, target: float = 0.85) -> float:
    """Highest threshold on training tools that still reaches the target recall."""
    if not y.any():
        return 0.5
    return float(max(0.02, np.quantile(p[y], 1 - target)))


def train_level(lab: Lab, train: Tools, horizon: int, limit: float) -> float:
    b = calibrate.bands(lab, train)
    cross = truth.crossings(pd.concat([lab.by[t] for t in train]), limit)
    ps, ys = [], []
    for t, (st, pred) in lab.fusion_oof(train).items():
        before = st.cut <= (cross[t] if cross[t] is not None else 10**9)
        ps.append(b.p_within(pred, st, limit, horizon)[before])
        ys.append(truth.within_horizon(st.cut, cross[t], horizon)[before])
    return alarm_level(np.concatenate(ps), np.concatenate(ys))


def warning_rows(lab: Lab, train: Tools, tool: int, horizon: int, limit: float, look: bool) -> dict[str, Any]:
    cross = true_crossing(lab, tool, limit)
    _, pred, st = warn_states(lab, train, tool, look)
    p = calibrate.bands(lab, train).p_within(pred, st, limit, horizon)
    level = train_level(lab, train, horizon, limit)
    before = st.cut <= (cross if cross is not None else 10**9)
    y = truth.within_horizon(st.cut, cross, horizon)[before]
    a = (p >= level)[before]
    window = y & (st.cut[before] >= 0)
    return {
        "tool": tool, "crossed": cross is not None, "cross": cross, "positives": int(y.sum()),
        "caught": int((a & y).sum()), "alarms": int(a.sum()), "false_alarms": int((a & ~y).sum()),
        "cuts": int(before.sum()), "any_in_window": bool((a & window).any()), "level": round(level, 3),
        "first_alarm": int(st.cut[before][a][0]) if a.any() else None,
    }  # fmt: skip


def warning_table(rows: list[dict[str, Any]]) -> dict[str, Any]:
    d = pd.DataFrame(rows)
    d = d.groupby("tool").mean(numeric_only=True).reset_index()  # over seeds
    r = ratio_interval(d["caught"].to_numpy(), d["positives"].to_numpy())
    p = ratio_interval(d["caught"].to_numpy(), d["alarms"].to_numpy())
    crossed = d["crossed"] > 0
    return {
        "recall": [round(v, 3) for v in r],
        "precision": [round(v, 3) for v in p],
        "target": "recall 0.85 at precision 0.70",
        "target_met": bool(r[0] >= 0.85 and p[0] >= 0.70),
        "tools that crossed": int(crossed.sum()),
        "of them warned in the window": round(float(d.loc[crossed, "any_in_window"].sum()), 1),
        "missed": round(float(crossed.sum() - d.loc[crossed, "any_in_window"].sum()), 1),
        "false alarms per tool": round(float(d["false_alarms"].mean()), 1),
        "false alarms per tool that never crossed": round(float(d.loc[~crossed, "false_alarms"].mean()), 1)
        if (~crossed).any()
        else None,
        "cuts judged": int(d["cuts"].sum()),
    }


# ---- policies --------------------------------------------------------------------------------------
def tuned_cut(lab: Lab, train: Tools, costs: policy.Costs) -> int:
    cross = truth.crossings(pd.concat([lab.by[t] for t in train]))
    grid = range(5, 220, 5)
    total = {
        n: sum(policy.fixed_change(t, len(lab.by[t]), cross[t], n, costs, "x").cost for t in train)
        for n in grid
    }
    return min(total, key=lambda n: (total[n], -n))


def tuned_level(lab: Lab, train: Tools, costs: policy.Costs) -> float:
    cross = truth.crossings(pd.concat([lab.by[t] for t in train]))
    sens = {t: lab.outputs(train - {t}, t)["sensor"].to_numpy() for t in train}
    total = {}
    for level in range(60, 320, 10):
        total[float(level)] = sum(
            policy.fixed_change(
                t, len(sens[t]), cross[t], policy.threshold_change(sens[t], level), costs, "x"
            ).cost
            for t in train
        )  # fmt: skip
    return min(total, key=lambda k: (total[k], -k))


def train_tables(lab: Lab, train: Tools) -> list[tuple[policy.Table, int | None]]:
    """Each training tool as a new tool would look: predicted by models that did not see it."""
    res = []
    for t in sorted(train):
        key = (f"table{t}", train - {t})
        if key not in lab._memo:
            lab._memo[key] = policy.build_table(lab, train - {t}, t)
        res.append((lab._memo[key], true_crossing(lab, t)))
    return res


def outcomes(lab: Lab, train: Tools, t: policy.Table, cross: int | None, costs: policy.Costs, seed: int,
             fixed: bool = True) -> list[policy.Outcome]:  # fmt: skip
    inner = train_tables(lab, train)
    care = policy.choose_caution(inner, costs)
    care_never = policy.choose_caution(inner, costs, "never")
    run = policy.replay(t, cross, costs, caution=care)
    rng = np.random.default_rng(seed)
    at = frozenset(int(c) for c in rng.choice(t.n_cuts, min(run.photos, t.n_cuts), replace=False))
    res = [
        policy.replay(t, cross, costs, "never look", "never", caution=care_never),
        policy.replay(t, cross, costs, "always look", "always", caution=care),
        policy.replay(t, cross, costs, "every 10th cut", "every", caution=care),
        policy.replay(t, cross, costs, "random looks", "random", random_at=at, caution=care),
        run,
        policy.replay(t, cross, costs, "look policy, no caution"),
        policy.hindsight(t.tool, t.n_cuts, cross, costs),
    ]
    if fixed:
        n = tuned_cut(lab, train, costs)
        res.append(policy.fixed_change(t.tool, t.n_cuts, cross, n, costs, "cut number"))
        sensor = lab.outputs(train, t.tool)["sensor"].to_numpy()
        level = tuned_level(lab, train, costs)
        res.append(
            policy.fixed_change(
                t.tool, t.n_cuts, cross, policy.threshold_change(sensor, level), costs, "sensor threshold"
            )
        )
    return res


def policy_table(rows: Iterable[policy.Outcome]) -> dict[str, Any]:
    d = pd.DataFrame([{k: v for k, v in r.__dict__.items() if k != "log"} for r in rows])
    d["missed"] = d["missed"].astype(float)
    per = d.groupby(["policy", "tool"]).mean(numeric_only=True).reset_index()
    res = {}
    for name, g in per.groupby("policy"):
        res[str(name)] = {
            "cost": [round(v, 1) for v in tool_interval(g["cost"].to_numpy())],
            "photos per tool": round(float(g["photos"].mean()), 1),
            "worn cuts per tool": round(float(g["worn_cuts"].mean()), 1),
            "unused cuts per tool": round(float(g["unused_cuts"].mean()), 1),
            "worn tools missed": round(float(g["missed"].sum()), 1),
            "tools": len(g),
        }
    wide = per.pivot(index="tool", columns="policy", values="cost")
    base = wide["look policy"]
    paired = {
        str(c): [round(v, 1) for v in tool_interval((base - wide[c]).to_numpy())]
        for c in wide.columns
        if c != "look policy"
    }
    return {"policies": res, "look policy minus": paired, "per_tool": wide.round(1).to_dict(orient="index")}


def sweep_table(rows: list[dict[str, Any]]) -> dict[str, Any]:
    d = pd.DataFrame(rows)
    res: dict[str, Any] = {}
    for (knob, value), g in d.groupby(["knob", "value"]):
        mean = g.groupby("policy")["cost"].mean()
        rivals = mean.drop(["look policy", "look policy, no caution", "perfect hindsight"])
        res.setdefault(str(knob), []).append(
            {
                "value": float(value), "look policy": round(float(mean["look policy"]), 1),
                "best rival": str(rivals.idxmin()), "best rival cost": round(float(rivals.min()), 1),
                "wins": bool(mean["look policy"] <= rivals.min()),
                "all": {str(k): round(float(v), 1) for k, v in mean.items()},
            }
        )  # fmt: skip
    return res


# ---- the whole run ---------------------------------------------------------------------------------
def true_crossing(lab: Lab, tool: int, limit: float = LIMIT) -> int | None:
    f = lab.by[tool][["tool", "cut", "wear_true"]].rename(columns={"wear_true": "wear"})
    return truth.crossings(f, limit)[tool]


WARNINGS = ((10, 200.0), (5, 200.0), (20, 200.0), (10, 150.0), (10, 300.0))


def shard(
    df: pd.DataFrame, tools: tuple[int, ...], seed: int, *, train: tuple[int, ...] | None = None,
    final: tuple[int, ...] = (), **kw: Any,
) -> dict[str, Any]:  # fmt: skip
    """Everything one seed has to say, as plain JSON."""
    wear: list[dict[str, Any]] = []
    warn: list[dict[str, Any]] = []
    outs: list[dict[str, Any]] = []
    sw: list[dict[str, Any]] = []
    lab = Lab(df, seed=seed, final=final, **kw)
    for t in tools:
        s: Tools = frozenset(train) if train else frozenset(tools) - {t}
        wear += wear_rows(lab, s, t, seed)
        for look in (True, False):
            for h, lim in WARNINGS:
                row = warning_rows(lab, s, t, h, lim, look)
                warn.append({"look": look, "horizon": h, "limit": lim, "seed": seed} | row)
        table = policy.build_table(lab, s, t)
        cross = true_crossing(lab, t)
        outs += [o.__dict__ for o in outcomes(lab, s, table, cross, policy.Costs(), seed)]
        if seed == 0:
            for knob, values in SWEEP.items():
                for v in values:
                    for o in outcomes(lab, s, table, cross, policy.Costs(**{knob: v}), seed):
                        sw.append({"knob": knob, "value": v, "policy": o.policy, "cost": o.cost})
        print(f"seed {seed} tool {t} done", flush=True)
    res: dict[str, Any] = {"seed": seed, "tools": list(tools), "wear": wear, "warn": warn, "outs": outs}
    return res | {"sweep": sw}


def merge(shards: list[dict[str, Any]]) -> dict[str, Any]:
    shards = sorted(shards, key=lambda s: s["seed"])
    rows = pd.DataFrame([r for s in shards for r in s["wear"]])
    warn: dict[str, list[dict[str, Any]]] = {}
    for s in shards:
        for w in s["warn"]:
            look = "photo every cut" if w["look"] else "no photos"
            warn.setdefault(f"{look}, limit {int(w['limit'])}, horizon {w['horizon']}", []).append(w)
    fields = policy.Outcome.__dataclass_fields__
    outs = [policy.Outcome(**{k: o[k] for k in fields if k in o}) for s in shards for o in s["outs"]]
    sw = [r for s in shards for r in s["sweep"]]
    main = "photo every cut, limit 200, horizon 10"
    return {
        "tools": shards[0]["tools"], "seeds": [s["seed"] for s in shards],
        "wear": wear_tables(rows), "coverage": coverage_tables(rows),
        "warning": {k: warning_table(v) for k, v in warn.items()},
        "warning_per_tool": [w for w in warn[main] if w["seed"] == shards[0]["seed"]],
        "policy": policy_table(outs), "sweep": sweep_table(sw) if sw else {},
        "errors": mistakes(rows),
    }  # fmt: skip


def mistakes(rows: pd.DataFrame) -> dict[str, Any]:
    """The worst photo-backed estimates of the first seed, worn tools first."""
    d = rows[rows["seed"] == rows["seed"].min()].copy()
    d["error"] = d["average"] - d["wear"]
    worn = d[d["wear"] >= LIMIT].sort_values("error")
    cols = ["tool", "cut", "wear", "average", "low", "high", "type"]
    return {
        "underestimated worn": int((worn["error"] < -40).sum()),
        "worn photos": len(worn),
        "called worn but not": int(((d["average"] >= LIMIT) & (d["wear"] < LIMIT)).sum()),
        "worst": worn.head(12)[cols].round(1).to_dict(orient="records"),
    }


# ---- unfamiliar material and unfamiliar tools ----------------------------------------------------------
def shift_shard(
    df: pd.DataFrame, cases: list[tuple[str, tuple[int, ...], tuple[int, ...]]], seed: int
) -> dict[str, Any]:
    """Each case: (name, training tools, test tools). Reports error, coverage and CAN'T TELL."""
    lab = Lab(df, seed=seed)
    dev = sorted({t for _, train, _ in cases for t in train})
    rows = []
    for name, train, test in cases:
        for t in test:
            s: Tools = frozenset(train)
            st = fresh_states(lab, lab.outputs(s, t))
            p = lab.fuse(s, st)
            lo, hi = calibrate.bands(lab, s).range(p, st)
            table = policy.build_table(lab, s, t)
            first = table.photo_cut < 0
            rows.append(
                {
                    "case": name, "tool": t, "seed": seed, "average": mae(st.y, p),
                    "sensors": mae(st.y, st.x["sensor"].to_numpy()),
                    "photo": mae(st.y, st.x["photo"].to_numpy()),
                    "coverage": float(((st.y >= lo) & (st.y <= hi)).mean()),
                    "cant_tell": float(table.unsure[first].mean()),
                    "usual": _usual(lab, dev, t),
                }
            )  # fmt: skip
        print(name, flush=True)
    return {"seed": seed, "rows": rows}


def _usual(lab: Lab, dev: list[int], tool: int) -> float:
    if tool not in dev:
        return float("nan")
    s: Tools = frozenset(dev) - {tool}
    st = fresh_states(lab, lab.outputs(s, tool))
    return mae(st.y, lab.fuse(s, st))


def shift_merge(shards: list[dict[str, Any]]) -> dict[str, Any]:
    d = pd.DataFrame([r for s in shards for r in s["rows"]])
    per = d.groupby(["case", "tool"], sort=False).mean(numeric_only=True).reset_index()
    out = []
    for name, g in per.groupby("case", sort=False):
        usual = [round(v, 1) for v in tool_interval(g["usual"].to_numpy())]
        out.append(
            {
                "name": str(name), "tools": len(g),
                "average": [round(v, 1) for v in tool_interval(g["average"].to_numpy())],
                "sensors": round(float(g["sensors"].mean()), 1), "photo": round(float(g["photo"].mean()), 1),
                "usual": None if np.isnan(usual[0]) else usual,
                "coverage": round(float(g["coverage"].mean()), 3),
                "cant_tell": round(float(g["cant_tell"].mean()), 3),
            }
        )  # fmt: skip
    return {"rows": out, "seeds": len(shards)}
