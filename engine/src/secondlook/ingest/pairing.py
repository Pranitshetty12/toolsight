"""Pair each photo with the recording just before it, and say why.

A photo shows the tool *after* a cut, so it belongs to the latest recording of the same tool that
started before the photo was taken. The published join is compared with this rule and every
disagreement is listed in the audit.
"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd

#: A photo taken long after the last recording shows a tool that may have cut unrecorded.
MAX_GAP_S = 20 * 60


def pair(recs: pd.DataFrame, pics: pd.DataFrame, max_gap_s: float = MAX_GAP_S) -> pd.DataFrame:
    """Return photos with ``sensor``, ``cut``, ``gap_s`` and a ``reason`` for each decision.

    The result never depends on the published pairing or on wear.
    """
    left = pics.sort_values("image_time", kind="stable")
    right = recs.sort_values("sensor_time", kind="stable")
    out = pd.merge_asof(
        left,
        right,
        left_on="image_time",
        right_on="sensor_time",
        by="tool",
        direction="backward",
        allow_exact_matches=False,
    )
    out["gap_s"] = (out["image_time"] - out["sensor_time"]).dt.total_seconds()
    out = out.sort_values(["tool", "image_time"], kind="stable").reset_index(drop=True)
    reason = pd.Series("latest recording started before the photo", index=out.index)
    none = out["sensor"].isna()
    far = out["gap_s"] > max_gap_s
    # Two photos after one recording: only the first directly follows the cut. The later one is
    # kept as a photo of the same cut but flagged, because its own recording is missing.
    again = (~none) & out.duplicated(["tool", "sensor"], keep="first")
    reason[again] = "second photo after the same recording: another insert, or a cut that was not recorded"
    reason[far] = f"no recording in the {int(max_gap_s)} s before the photo"
    reason[none] = "no recording of this tool before the photo"
    out["reason"] = reason
    out["paired"] = ~(none | far | again)
    unpaired = none | far | again
    out["nearest_cut"] = out["cut"]
    out.loc[unpaired, ["sensor", "cut"]] = None
    out["published_agrees"] = (out["published_sensor"] == out["sensor"]).where(
        out["published_sensor"].notna() & out["sensor"].notna()
    )
    return out


def audit(recs: pd.DataFrame, pairs: pd.DataFrame) -> dict[str, Any]:
    """Counts per tool, plus how far the published join is from the time rule."""
    tools: dict[str, Any] = {}
    start = recs.set_index(["tool", "sensor"])["cut"]
    for tool, p in pairs.groupby("tool"):
        ok = p[p["paired"]]
        both = ok.dropna(subset=["published_agrees"])
        off = both[both["published_agrees"] == False]  # noqa: E712
        shift = [
            int(c - start.get((tool, s), c)) for c, s in zip(off["cut"], off["published_sensor"], strict=True)
        ]
        n_rec = int((recs["tool"] == tool).sum())
        tools[str(tool)] = {
            "recordings": n_rec,
            "photos": len(p),
            "paired": len(ok),
            "photos_without_recording": int((~p["paired"]).sum()),
            "recordings_without_photo": n_rec - int(ok["sensor"].nunique()),
            "labelled_photos": int(p["wear"].notna().sum()),
            "published_pairs_checked": len(both),
            "published_pairs_wrong": len(off),
            "published_pairs_late_by_cuts": {str(k): shift.count(k) for k in sorted(set(shift))},
            "median_gap_s": round(float(ok["gap_s"].median()), 1) if len(ok) else None,
        }
    total = {
        k: sum(t[k] for t in tools.values())
        for k in (
            "recordings", "photos", "paired", "photos_without_recording", "recordings_without_photo",
            "labelled_photos", "published_pairs_checked", "published_pairs_wrong",
        )
    }  # fmt: skip
    return {
        "rule": f"latest recording before the photo, at most {MAX_GAP_S} s",
        "total": total,
        "tools": tools,
    }


def to_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=1, sort_keys=False) + "\n"
