"""One command for everything. JSON on stdout; exit 0 fine, 1 a check failed, 2 bad input."""

from __future__ import annotations

import argparse
import hashlib
import json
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


def cmd_pack(a: argparse.Namespace) -> int:
    from secondlook import frame

    say({t: str(frame.pack(t).name) for t in a.tools})
    return 0


SHARDS = REPO / "runs" / "shards"


def save(name: str, obj: Any, folder: Path | None = None) -> None:
    folder = folder or RESULTS
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=1, default=lambda v: v.item() if hasattr(v, "item") else str(v))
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
        export.media(tools)
    if any(export.OUT.glob("tool_*.json")):
        say(export.index()["landing"])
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
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        a = parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    try:
        return int(a.run(a))
    except (ValueError, KeyError, FileNotFoundError) as exc:
        print(json.dumps({"error": type(exc).__name__, "detail": str(exc)[:300]}), file=sys.stderr)
        return 2


def entry() -> None:
    raise SystemExit(main())


__all__ = ["Path", "entry", "main"]
