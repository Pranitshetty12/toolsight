"""One command for everything. JSON on stdout; exit 0 fine, 1 a check failed, 2 bad input."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

from secondlook.paths import PROCESSED, REPO, ZIPS

RESULTS = REPO / "results"


def say(obj: Any) -> None:
    print(json.dumps(obj, indent=1, default=str))


def split() -> Any:
    from secondlook.ingest.labels import read_sets
    from secondlook.splits import draw

    return draw(read_sets(REPO / "data" / "features" / "sets.csv"))


def cmd_ingest(a: argparse.Namespace) -> int:
    from secondlook.dataset import build_set
    from secondlook.ingest import labels, pairing
    from secondlook.ingest.process import process_set

    df = labels.read_labels()
    pairs = pairing.pair(labels.recordings(df), labels.photos(df))
    report = pairing.audit(labels.recordings(df), pairs)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "pairing_audit.json").write_text(pairing.to_json(report), encoding="utf-8", newline="\n")
    done = {}
    for t in a.tools:
        s: Any = process_set(t, ZIPS / f"Set{t}.zip", PROCESSED / "matwi")
        build_set(t)
        done[t] = {"signals": len(s["signals"]), "photos": len(s["photos"]), "bad": len(s["quarantine"])}
    say({"pairing": report["total"], "sets": done})
    return 0


def cmd_audit(a: argparse.Namespace) -> int:
    from secondlook import audit

    res = audit.sensors(a.tools or list(range(1, 18)))
    save("sensor_audit.json", res)
    say({t: r["speed_agrees"] for t, r in res["sets"].items()})
    return 0


def cmd_reencode(a: argparse.Namespace) -> int:
    from secondlook import dataset

    say({t: dataset.reencode(t) for t in a.tools})
    return 0


def cmd_pack(a: argparse.Namespace) -> int:
    from secondlook import frame

    say({t: str(frame.pack(t).name) for t in a.tools})
    return 0


SHARDS = REPO / "runs" / "shards"


def clean(v: Any) -> Any:
    """Plain JSON. A number that was not measured becomes null: NaN is not JSON and browsers refuse it."""
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, list | tuple):
        return [clean(x) for x in v]
    return v


def save(name: str, obj: Any, folder: Path | None = None) -> None:
    folder = folder or RESULTS
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(clean(obj), indent=1, allow_nan=False, default=str)
    (folder / name).write_text(text + "\n", encoding="utf-8", newline="\n")


def shards(kind: str) -> list[dict[str, Any]]:
    files = sorted(SHARDS.rglob(f"{kind}_*.json"))
    if not files:
        raise FileNotFoundError(f"no {kind} shards in {SHARDS}")
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def cmd_gate(a: argparse.Namespace) -> int:
    from secondlook import frame, gate

    dev = split().development
    if not a.merge:
        df = frame.load(dev)
        for seed in [a.seed] if a.seed is not None else range(5):
            save(f"gate-{a.loss}_{seed}.json", gate.shard(df, dev, seed, a.loss), SHARDS)
        if a.seed is not None:
            return 0
    res = gate.merge(shards(f"gate-{a.loss}")) | {"features": frame.digest(dev), "split": split().digest}
    save("gate.json" if a.loss == "squared" else f"loss_{a.loss}.json", res)
    checks = res.get("checks", {})
    say(checks)
    return 0 if all(checks.values()) else 1


def frozen() -> dict[str, str]:
    """Hashes of everything that could change a final number."""
    h = hashlib.sha256()
    for f in sorted((REPO / "engine" / "src").rglob("*.py")):
        h.update(f.relative_to(REPO).as_posix().encode())
        h.update(f.read_bytes().replace(b"\r\n", b"\n"))
    lock = (REPO / "engine" / "uv.lock").read_bytes().replace(b"\r\n", b"\n")
    prereg = (REPO / "docs" / "PREREGISTRATION.md").read_bytes().replace(b"\r\n", b"\n")
    return {
        "code": h.hexdigest(),
        "lock": hashlib.sha256(lock).hexdigest(),
        "preregistration": hashlib.sha256(prereg).hexdigest(),
        "split": split().digest,
    }


def cmd_evaluate(a: argparse.Namespace) -> int:
    from secondlook import evaluate, frame

    sp = split()
    dev, final = sp.development, sp.final
    kind = "final" if a.final else "dev"
    tools = final if a.final else dev
    if not a.merge:
        df = frame.load(dev + final if a.final else dev)
        kw: dict[str, Any] = {"train": dev, "final": final} if a.final else {}
        for seed in [a.seed] if a.seed is not None else range(5):
            save(f"{kind}_{seed}.json", evaluate.shard(df, tools, seed, loss=a.loss, **kw), SHARDS)
        if a.seed is not None:
            return 0
    res = evaluate.merge(shards(kind)) | {"features": frame.digest(tools), "split": sp.digest}
    if a.final:
        res["frozen"] = frozen()
    save("final.json" if a.final else "development.json", res)
    say(res["wear"]["mae"]["all"])
    return 0


def cmd_shift(a: argparse.Namespace) -> int:
    from secondlook import evaluate, frame

    sp = split()
    steel = tuple(t for t in sp.development if t <= 11)
    stainless = tuple(t for t in sp.development if t > 11)
    others = tuple(sorted(sp.excluded))
    cases = [
        ("steel, tested on stainless", steel, stainless),
        ("stainless, tested on steel", stainless, steel),
        *[(f"all nine, tested on set {t} ({sp.excluded[t]})", sp.development, (t,)) for t in others],
    ]
    if not a.merge:
        df = frame.load(sp.development + others)
        for seed in [a.seed] if a.seed is not None else range(5):
            save(f"shift_{seed}.json", evaluate.shift_shard(df, cases, seed), SHARDS)
        if a.seed is not None:
            return 0
    res = evaluate.shift_merge(shards("shift"))
    save("shift.json", res)
    say(res)
    return 0


def cmd_export(a: argparse.Namespace) -> int:
    from secondlook import export

    sp = split()
    tools = {"development": sp.development, "final": sp.final}.get(a.role, ())
    if a.what == "stories" and tools:
        export.stories(tools, sp.development if a.role == "final" else None, a.role)
    elif a.what == "media":
        export.media(tools, sp.development if a.role == "final" else None)
    if any(export.OUT.glob("tool_*.json")):
        say(export.index()["landing"])
    return 0


def cmd_nonastreda(a: argparse.Namespace) -> int:
    from secondlook import nonastreda

    res = nonastreda.evaluate()
    save("nonastreda.json", res)
    say(res)
    return 0


def cmd_seed(a: argparse.Namespace) -> int:
    from secondlook.db import seed

    say(seed.run(os.environ["SECONDLOOK_OWNER_DB"], os.environ.get("SECONDLOOK_APP_PASSWORD")))
    return 0


def cmd_serve(a: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("secondlook.api:app", host=a.host, port=a.port, log_level="warning", server_header=False)
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    from secondlook import report

    say({"written": report.write()})
    return 0


def cmd_tune(a: argparse.Namespace) -> int:
    from secondlook import frame, tune

    dev = split().development
    res = tune.run(frame.load(dev), dev)
    save("tuning.json", res)
    say(res["tuned minus default, µm"])
    return 0


def cmd_track(a: argparse.Namespace) -> int:
    from secondlook import tracking

    say(tracking.log(a.names))
    return 0


MODELS = REPO / "models"


def dev_lab(extra: tuple[int, ...] = ()) -> Any:
    from secondlook import frame
    from secondlook.models import Lab

    sp = split()
    return Lab(frame.load(tuple(sorted(set(sp.development) | set(extra)))), seed=0), frozenset(sp.development)


def cmd_train(a: argparse.Namespace) -> int:
    """Fit on all development tools, save a version, check it on frozen held-out states, promote it."""
    import numpy as np

    from secondlook import gate, registry

    lab, dev = dev_lab()
    sha = registry.save(lab, dev, MODELS)
    rng = np.random.default_rng(0)
    err: dict[str, list[float]] = {"overall": [], "worn": [], "swapped": []}
    for t in sorted(dev):
        s = dev - {t}
        st = gate.fresh_states(lab, lab.outputs(s, t))
        p = lab.fuse(s, st)
        alt = lab.states(lab.outputs(s, t, gate.swapped(lab, s, t, "other tool", rng)), st.cut, st.cut.copy())
        err["overall"].append(gate.mae(st.y, p))
        worn = st.y >= 200
        if worn.any():
            err["worn"].append(gate.mae(st.y[worn], p[worn]))
        err["swapped"].append(gate.mae(st.y, lab.fuse(s, alt)))
    scores = {k: float(np.mean(v)) for k, v in err.items()}
    scores_file = MODELS / "scores.json"
    known = json.loads(scores_file.read_text()) if scores_file.exists() else {}
    live = registry.live(MODELS)
    checks = registry.frozen_checks(scores, known.get(live) if live else None)
    known[sha] = scores
    save("scores.json", known, MODELS)
    promoted = registry.promote(sha, MODELS, checks)
    say({"model": sha, "scores": scores, "checks": checks, "promoted": promoted})
    return 0 if promoted else 1


def cmd_rollback(a: argparse.Namespace) -> int:
    from secondlook import registry

    say({"live": registry.rollback(MODELS)})
    return 0


def cmd_predict(a: argparse.Namespace) -> int:
    """Predict one packed tool with the live model, without fitting anything."""
    from secondlook import frame, policy, registry
    from secondlook.models import Lab

    sha = registry.live(MODELS)
    if sha is None:
        raise FileNotFoundError("no live model: run secondlook train first")
    model = registry.load(sha, MODELS)
    if a.tool in model.tools:
        raise ValueError(f"tool {a.tool} was used to train the live model")
    lab = Lab(frame.load((a.tool,)))
    tools = registry.attach(model, lab)
    t = policy.build_table(lab, tools, a.tool)
    i = t.row(a.cut, a.photo_cut)
    action, prices = policy.decide(t, i, policy.Costs(), can_look=a.photo_cut != a.cut)
    say(
        {
            "model": sha, "tool": a.tool, "cut": a.cut, "photo_cut": a.photo_cut, "action": action,
            "wear_um": round(float(t.pred[i])),
            "low": round(float(t.low[i])), "high": round(float(t.high[i])),
            "likely_past_limit": round(float(t.p_now[i]), 2), "prices": prices,
        }
    )  # fmt: skip
    return 0


def story_file(tool: int) -> Any:
    from secondlook import export

    return json.loads((export.OUT / f"tool_{tool:02d}.json").read_text(encoding="utf-8"))


def costs_of(a: argparse.Namespace) -> Any:
    from secondlook import policy

    return policy.Costs(a.photo_cost, a.worn_cost, a.early_cost)


def cmd_explain(a: argparse.Namespace) -> int:
    from secondlook import explain

    say(explain.explain(story_file(a.tool), a.cut, a.photo_cut, costs_of(a)))
    return 0


def cmd_replay(a: argparse.Namespace) -> int:
    from secondlook import explain, policy

    s = story_file(a.tool)
    o = policy.replay(explain.table(s), s["cross"], costs_of(a), a.look, a.look, caution=s["caution"])
    say(o.__dict__)
    return 0


def cmd_monitor(a: argparse.Namespace) -> int:
    from secondlook import calibrate, frame, monitor, registry

    sha = registry.live(MODELS)
    if sha is not None:
        bands = registry.load(sha, MODELS).bands
    else:
        lab, dev = dev_lab()
        bands = calibrate.bands(lab, dev)
    res = {str(t): monitor.report(frame.load_one(t), bands, monitor.Latency()) for t in a.tools}
    save("monitor.json", res)
    say({t: r["ok"] for t, r in res.items()})
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="secondlook", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("ingest", help="process downloaded sets and audit the pairing")
    s.add_argument("tools", type=int, nargs="*")
    s.set_defaults(run=cmd_ingest)
    s = sub.add_parser("audit", help="sampling rate and broken channels, set by set")
    s.add_argument("tools", type=int, nargs="*")
    s.set_defaults(run=cmd_audit)
    s = sub.add_parser("reencode", help="recompute encoder features from stored crops")
    s.add_argument("tools", type=int, nargs="+")
    s.set_defaults(run=cmd_reencode)
    s = sub.add_parser("pack", help="shrink built features into data/features")
    s.add_argument("tools", type=int, nargs="+")
    s.set_defaults(run=cmd_pack)
    for name, run, text in (
        ("gate", cmd_gate, "controls and comparisons on development tools"),
        ("evaluate", cmd_evaluate, "every table, on development tools"),
        ("shift", cmd_shift, "unfamiliar material and unfamiliar tools"),
    ):
        s = sub.add_parser(name, help=text)
        s.add_argument("--seed", type=int, help="run one seed and leave a shard")
        s.add_argument("--merge", action="store_true", help="only merge the shards")
        s.add_argument("--loss", default="squared")
        s.add_argument("--final", action="store_true", help="the locked tools, once, after freezing")
        s.set_defaults(run=run)
    s = sub.add_parser("export", help="write the interface's data files")
    s.add_argument("role", choices=["development", "final", "index"])
    s.add_argument("what", choices=["stories", "media", "index"], nargs="?", default="index")
    s.set_defaults(run=cmd_export)
    s = sub.add_parser("nonastreda", help="second test of the method on other data")
    s.set_defaults(run=cmd_nonastreda)
    s = sub.add_parser("seed", help="migrate and fill a database from the sample")
    s.set_defaults(run=cmd_seed)
    s = sub.add_parser("serve", help="the API and the web app")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(run=cmd_serve)
    s = sub.add_parser("tune", help="would tuning help? Optuna inside the training tools")
    s.set_defaults(run=cmd_tune)
    s = sub.add_parser("report", help="rebuild docs/RESULTS.md from the result files")
    s.set_defaults(run=cmd_report)
    s = sub.add_parser("track", help="log result files to a local MLflow store")
    s.add_argument("names", nargs="*", default=["gate", "development", "final"])
    s.set_defaults(run=cmd_track)
    s = sub.add_parser("train", help="fit on all development tools, check, and promote")
    s.set_defaults(run=cmd_train)
    s = sub.add_parser("rollback", help="make the previous model version live again")
    s.set_defaults(run=cmd_rollback)
    s = sub.add_parser("monitor", help="drift, camera, channels and latency")
    s.add_argument("tools", type=int, nargs="+")
    s.set_defaults(run=cmd_monitor)
    for name, run, text in (
        ("predict", cmd_predict, "one state of a packed tool, with the live model"),
        ("explain", cmd_explain, "the five answers for one state of an exported story"),
        ("replay", cmd_replay, "run a policy over one exported story"),
    ):
        s = sub.add_parser(name, help=text)
        s.add_argument("tool", type=int)
        if name != "replay":
            s.add_argument("cut", type=int)
            s.add_argument("--photo-cut", type=int, default=-1)
        else:
            s.add_argument("--look", choices=["policy", "never", "always", "every"], default="policy")
        s.add_argument("--photo-cost", type=float, default=1.0)
        s.add_argument("--worn-cost", type=float, default=4.0)
        s.add_argument("--early-cost", type=float, default=0.5)
        s.set_defaults(run=run)
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        a = parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    try:
        return int(a.run(a))
    except (ValueError, KeyError, FileNotFoundError, RuntimeError) as exc:
        print(json.dumps({"error": type(exc).__name__, "detail": str(exc)[:300]}), file=sys.stderr)
        return 2


def entry() -> None:
    raise SystemExit(main())


__all__ = ["Path", "entry", "main"]
