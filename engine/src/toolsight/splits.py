"""Which tools may be learned from, which are locked away, and which are out of scope.

Every rule reads only ``sets.csv`` (metadata). No label, photo or score is used.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterator
from dataclasses import dataclass

import pandas as pd

SALT = "second-look"  # the old project name; changing it would draw different final tools
FINAL_SHARE = 0.25


@dataclass(frozen=True)
class Split:
    development: tuple[int, ...]
    final: tuple[int, ...]
    excluded: dict[int, str]

    @property
    def digest(self) -> str:
        body = {
            "development": self.development,
            "final": self.final,
            "excluded": {str(k): v for k, v in sorted(self.excluded.items())},
        }
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def exclusions(sets: pd.DataFrame) -> dict[int, str]:
    out: dict[int, str] = {}
    for r in sets.itertuples():
        tool = int(str(r.tool))
        if pd.isna(r.vc) or pd.isna(r.fz) or pd.isna(r.rpm):
            out[tool] = "cutting settings are not recorded"
        elif pd.isna(r.vf):
            out[tool] = "feed was changed during the run"
        elif str(r.coating_note):
            out[tool] = "insert coating recorded as different"
        elif r.teeth != 1:
            out[tool] = "more than one insert: a photo shows one of them, the sensors hear all"
    return out


def draw(sets: pd.DataFrame) -> Split:
    """Within each material, hash the tool number and lock away the lowest quarter (rounded up)."""
    out = exclusions(sets)
    final: list[int] = []
    for _, g in sets[~sets["tool"].isin(out)].groupby("material"):
        order = sorted(g["tool"], key=lambda t: hashlib.sha256(f"{SALT}:{t}".encode()).hexdigest())
        final += [int(t) for t in order[: math.ceil(FINAL_SHARE * len(order))]]
    dev = [int(t) for t in sets["tool"] if t not in out and t not in final]
    return Split(tuple(sorted(dev)), tuple(sorted(final)), out)


def leave_one_out(tools: tuple[int, ...]) -> Iterator[tuple[int, tuple[int, ...]]]:
    """(held-out tool, training tools)."""
    for t in tools:
        yield t, tuple(x for x in tools if x != t)
