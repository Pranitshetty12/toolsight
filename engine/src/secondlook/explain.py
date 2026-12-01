"""The five answers in plain words, from an exported story. Same wording as the web app."""

from __future__ import annotations

from typing import Any

import numpy as np

from secondlook import policy


def table(s: dict[str, Any]) -> policy.Table:
    """Rebuild the decision table from a story file."""
    t = s["states"]
    n, photos = int(s["n"]), np.array(t["photos"], int)
    cut, when = [], []
    for c in range(n):
        for p in [-1, *photos[photos <= c]]:
            cut.append(c)
            when.append(int(p))
    m = len(cut)
    if m != len(t["pred"]):
        raise ValueError("the story does not hold one row per state")
    f = lambda k: np.array(t[k], float)  # noqa: E731
    reason = np.array([t["reasons"][i] for i in t["reason"]], dtype=object)
    none = np.full(m, np.nan)
    return policy.Table(
        tool=int(s["tool"]), n_cuts=n, cut=np.array(cut), photo_cut=np.array(when), pred=f("pred"),
        low=f("low"), high=f("high"), p_now=f("pNow") / 100, p_horizon=f("pSoon") / 100,
        remaining=np.stack([f("first"), f("mid"), f("last")], axis=1), disagree=f("disagree") > 0,
        novel=np.zeros(m, bool), unsure=reason != "", reason=reason, worn_ahead=f("worn"),
        useful_ahead=f("useful"), worn_after=f("wornAfter").reshape(m, t["points"]),
        useful_after=f("usefulAfter").reshape(m, t["points"]), sensor=none, photo=none, photos=photos,
        rejected=np.array([], int),
        index={(c, p): i for i, (c, p) in enumerate(zip(cut, when, strict=True))},
    )  # fmt: skip


def far(v: float) -> str:
    return "more than 40" if v > 40 else str(int(v))


def explain(s: dict[str, Any], cut: int, photo_cut: int, costs: policy.Costs) -> dict[str, Any]:
    t = table(s)
    if (cut, photo_cut) not in t.index:
        raise ValueError(f"no photo of cut {photo_cut} can be known at cut {cut} of tool {s['tool']}")
    i = t.row(cut, photo_cut)
    action, prices = policy.decide(t, i, costs, can_look=photo_cut != cut, caution=s["caution"])
    limit = int(s["limit"])
    first, mid, last = (float(v) for v in t.remaining[i])
    if first > 40:
        nxt = "The limit is not in sight within 40 cuts."
    elif first == 0:
        nxt = f"It may already be at the limit; the middle guess is {far(mid)} cuts away."
    else:
        nxt = f"The limit is {far(mid)} cuts away as a middle guess, from {far(first)} to {far(last)}."
    heard = s["sensor"][photo_cut] if photo_cut >= 0 else None
    saw = s["photo"][photo_cut] if photo_cut >= 0 else None
    if heard is None or saw is None:
        why = "Only the sensors have been consulted."
    elif t.disagree[i]:
        why = (
            f"Sensors and photo differ by {abs(heard - saw)} µm, more than the {round(s['gapLimit'])} µm "
            "expected, so the range is widened."
        )
    else:
        gap = round(s["gapLimit"])
        why = f"Sensors and photo differ by {abs(heard - saw)} µm, within the {gap} µm expected."
    look = {
        policy.PHOTO: "A photo is worth its price right now.",
        policy.UNSURE: "The evidence is not good enough to price a look.",
    }.get(action, "A photo would cost more than it is expected to save.")
    push = sorted(zip(s["pushNames"], s["push"][cut], strict=True), key=lambda kv: -abs(kv[1]))
    return {
        "tool": s["tool"], "cut": cut, "photo_cut": photo_cut, "action": action,
        "reason": str(t.reason[i]), "prices": {k: round(v, 2) for k, v in prices.items()},
        "now": f"Worn to about {int(t.pred[i])} µm, "
        f"somewhere between {int(t.low[i])} and {int(t.high[i])} µm.",
        "next": nxt, "look": look, "why": why,
        "likely_past_limit": float(t.p_now[i]), "limit_um": limit,
        "evidence": {"heard_um": s["sensor"][cut], "saw_um": saw, "pushed_by": [list(p) for p in push[:3]]},
        "note": "Decision support on recorded laboratory data.",
    }  # fmt: skip
