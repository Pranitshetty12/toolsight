"""One command for everything. JSON on stdout; exit 0 fine, 1 a check failed, 2 bad input."""

from __future__ import annotations

import argparse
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


def cmd_pack(a: argparse.Namespace) -> int:
    from secondlook import frame

    say({t: str(frame.pack(t).name) for t in a.tools})
    return 0


def cmd_gate(a: argparse.Namespace) -> int:
    from secondlook import frame, gate

    dev = split().development
    res = gate.run(frame.load(dev), dev, tuple(range(a.seeds)))
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "gate.json").write_text(gate.dump(res), encoding="utf-8", newline="\n")
    say(res["checks"])
    return 0 if all(res["checks"].values()) else 1


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="secondlook", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("ingest", help="process downloaded sets and audit the pairing")
    s.add_argument("tools", type=int, nargs="*")
    s.set_defaults(run=cmd_ingest)
    s = sub.add_parser("pack", help="shrink built features into data/features")
    s.add_argument("tools", type=int, nargs="+")
    s.set_defaults(run=cmd_pack)
    s = sub.add_parser("gate", help="controls and comparisons on development tools")
    s.add_argument("--seeds", type=int, default=5)
    s.set_defaults(run=cmd_gate)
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
