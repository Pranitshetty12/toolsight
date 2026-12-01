"""docs/RESULTS.md, rebuilt from the result files. Nothing in it is typed by hand."""

from __future__ import annotations

import json
from typing import Any

from secondlook.paths import REPO

WEAR = ["cut number", "opencv", "photo", "sensors", "average", "late fusion", "no photo", "old photo"]


def get(name: str) -> dict[str, Any] | None:
    f = REPO / "results" / f"{name}.json"
    return dict(json.loads(f.read_text(encoding="utf-8"))) if f.exists() else None


def span(v: list[Any]) -> str:
    return "not applicable" if v[0] is None else f"{v[0]} ({v[1]} to {v[2]})"


def table(head: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "@@".join(out) + "@@"


def evaluation(title: str, r: dict[str, Any]) -> str:
    w, pol = r["wear"], r["policy"]
    text = (
        f"## {title}@@@@Tools {', '.join(map(str, r['tools']))}; seeds {r['seeds']}; {w['rows']} photos.@@@@"
    )
    text += "Mean absolute error in µm, 95% interval over tools.@@@@"
    rows = []
    for n in WEAR:
        cells = [w["mae"][k][n] for k in ("all", "worn", "not worn")]
        bias = w["bias_worn"][n]
        rows.append([n, *[span([c["mean"], c["low"], c["high"]]) for c in cells], bias])
    text += table(["estimate", "all photos", "worn (>= 200)", "not worn", "bias on worn"], rows) + "@@"
    text += table(["difference", "µm"], [[k, span(v)] for k, v in w["gain"].items()]) + "@@"
    types = [[k, v["photos"], v["tools"], *[v[n] for n in WEAR[:6]]] for k, v in w["by_type"].items()]
    text += table(["wear type", "photos", "tools", *WEAR[:6]], types) + "@@"
    per = [[k, v["photos"], *[v[n] for n in WEAR[:6]]] for k, v in w["per_tool"].items()]
    text += table(["tool", "photos", *WEAR[:6]], per) + "@@"
    runs = [[v["seed"], *[v[n] for n in WEAR[:6]]] for v in w["runs"]]
    text += "Every seed.@@@@" + table(["seed", *WEAR[:6]], runs) + "@@"
    c = r["coverage"]
    cov = [
        [k, span(c[k]["with photo"]), span(c[k]["no photo"]), c[k]["tools"]]
        for k in ("all", "worn", "not worn")
    ]
    text += (
        "Coverage of the 90% range.@@@@" + table(["readings", "with photo", "no photo", "tools"], cov) + "@@"
    )
    warn = [
        [
            k,
            span(v["recall"]),
            span(v["precision"]),
            v["tools that crossed"],
            v["missed"],
            v["false alarms per tool"],
        ]
        for k, v in r["warning"].items()
    ]
    head = ["warning", "recall", "precision", "crossed", "missed", "false alarms per tool"]
    text += table(head, warn) + "@@"
    rules = sorted(pol["policies"].items(), key=lambda kv: kv[1]["cost"][0])
    keys = ["photos per tool", "worn cuts per tool", "unused cuts per tool", "worn tools missed"]
    text += table(
        ["rule", "cost per tool", *keys], [[k, span(v["cost"]), *[v[x] for x in keys]] for k, v in rules]
    )
    text += "@@" + table(
        ["look policy minus", "cost"], [[k, span(v)] for k, v in pol["look policy minus"].items()]
    )
    if r.get("sweep"):
        sweep = [
            [
                knob,
                x["value"],
                x["look policy"],
                f"{x['best rival']} {x['best rival cost']}",
                "yes" if x["wins"] else "no",
            ]
            for knob, xs in r["sweep"].items()
            for x in xs
        ]
        text += "@@" + table(["cost changed", "value", "look policy", "best rival", "policy wins"], sweep)
    return text + "@@"


def build() -> str:
    text = "# Results@@@@Rebuilt by `secondlook report` from `results/*.json`. Costs are assumptions.@@@@"
    gate = get("gate")
    if gate:
        text += "## Gate (development tools)@@@@"
        text += (
            table(["check", "passed"], [[k, "yes" if v else "NO"] for k, v in gate["checks"].items()]) + "@@"
        )
        keep = [
            "mean",
            "cut number",
            "sensors",
            "photo",
            "opencv",
            "average",
            "late fusion",
            "late fusion + cut",
        ]
        keep += ["gated network", "control: other tool (average)", "control: other stage (average)"]
        m = gate["mae"]
        rows = [[k, span(list(m[k].values())), span(list(m[k + "|worn"].values()))] for k in keep if k in m]
        text += table(["model", "error µm", "worn tools"], rows) + "@@"
        text += (
            table(["difference", "µm"], [[k, span(list(v.values()))] for k, v in gate["paired"].items()])
            + "@@"
        )
        text += f"Shuffled labels: {gate['shuffled']}.@@@@"
    for name, title in (
        ("development", "Development tools, held out in turn"),
        ("final", "Locked tools, opened once"),
    ):
        r = get(name)
        text += evaluation(title, r) if r else f"## {title}@@@@Not measured yet.@@@@"
    final = get("final")
    if final:
        text += "Frozen by hash before opening: " + json.dumps(final["frozen"]) + "@@@@"
    shift = get("shift")
    if shift:
        rows = [
            [
                x["name"],
                x["tools"],
                span(x["average"]),
                x["sensors"],
                x["photo"],
                x["coverage"],
                x["cant_tell"],
            ]
            for x in shift["rows"]
        ]
        head = ["trained on, tested on", "tools", "average µm", "sensors", "photo", "coverage", "can't tell"]
        text += "## Unfamiliar material and tools@@@@" + table(head, rows) + "@@"
    tuning = get("tuning")
    if tuning:
        text += f"## Tuning@@@@{tuning['trials per fold']} Optuna trials inside each fold's training tools. "
        text += f"Tuned minus default sensor model: {span(tuning['tuned minus default, µm'])} µm.@@@@"
    nona = get("nonastreda")
    if nona:
        rows = [[x["name"], span([x["mean"], x["low"], x["high"]]), x["worn"]] for x in nona["rows"]]
        text += "## Nonastreda (never mixed with the numbers above)@@@@" + nona["sentence"] + "@@@@"
        text += table(["estimate", "error µm", "worn"], rows)
    return text.replace("@@", chr(10))


def write() -> str:
    path = REPO / "docs" / "RESULTS.md"
    path.write_text(build(), encoding="utf-8", newline=chr(10))
    return str(path)
