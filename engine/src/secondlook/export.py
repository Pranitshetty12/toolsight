"""Write the files the interface reads into ``web/public/data``."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from secondlook import frame, policy, story
from secondlook.ingest.labels import read_sets
from secondlook.models import Lab
from secondlook.paths import REPO

OUT = REPO / "web" / "public" / "data"
RESULTS = REPO / "results"


def landing(stories: list[dict[str, Any]]) -> dict[str, Any]:
    """Two tools for the landing game, by a written rule.

    Wrong: among tools that crossed, the one where the look policy cost most over perfect hindsight.
    Right: among the rest of the tools that crossed, the median one by the same measure.
    """
    scored = []
    for s in stories:
        if s["cross"] is None:
            continue
        run = next(
            r for r in s["replays"]
            if r["look"] == "policy" and r["caution"] == s["caution"]
            and r["costs"] == policy.Costs().__dict__
        )  # fmt: skip
        scored.append((run["cost"], s["tool"]))
    scored.sort()
    wrong = scored.pop()
    right = scored[len(scored) // 2]
    return {
        "rule": landing.__doc__,
        "right": right[1],
        "wrong": wrong[1],
        "costs": {str(t): c for c, t in [*scored, wrong]},
    }


def run(
    tools: tuple[int, ...], train: tuple[int, ...] | None, role: str, photos: tuple[int, ...], out: Path = OUT
) -> list[dict[str, Any]]:
    sets = read_sets(REPO / "data" / "features" / "sets.csv").set_index("tool")
    everything = tuple(sorted(set(tools) | set(train or ())))
    lab = Lab(frame.load(everything), seed=0)
    (out / "photos").mkdir(parents=True, exist_ok=True)
    done = []
    for t in tools:
        s = frozenset(train) if train else frozenset(tools) - {t}
        st = story.tool_story(lab, s, t, role, str(sets["material"][t]), float(sets["rpm"][t]))
        st["trace"] = story.traces(t, lab.by[t], out)
        st["photosShipped"] = t in photos
        if t in photos:
            story.pictures(t, lab.by[t], out / "photos")
        story.write(st, out / f"tool_{t:02d}.json")
        done.append(st)
        print(f"story {t}", flush=True)
    return done


def index(out: Path = OUT) -> dict[str, Any]:
    files = sorted(out.glob("tool_*.json"))
    stories = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    dev = [s for s in stories if s["role"] == "development"]
    idx = {
        "tools": [
            {k: s[k] for k in ("tool", "role", "material", "n", "cross", "limit", "caution", "photosShipped")}
            for s in stories
        ],
        "landing": landing(dev),
        "costs": policy.Costs().__dict__,
        "attribution": "Photos and signals: MATWI, De Pauw, Jacobs, Goedemé, KU Leuven, "
        "doi:10.48804/GK6LHH, CC BY-SA 4.0, cropped and downsampled.",
    }
    story.write(idx, out / "index.json")
    results = out / "results"
    results.mkdir(exist_ok=True)
    for f in sorted(RESULTS.glob("*.json")):
        shutil.copy(f, results / f.name)
    return idx
