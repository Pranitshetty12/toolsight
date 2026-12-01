"""Read MATWI's label files into two tidy tables: recordings and photos.

The published rows already join a photo to a recording. That join is kept only as
``published_sensor`` so it can be audited; the project pairs by time (see ``pairing.py``).
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from secondlook.paths import RAW

COLUMNS = [
    "ImageName", "SensorName", "Set", "ImageID", "SensorID", "wear", "type",
    "ImageDateTime", "SensorDateTime", "ImageFile", "SensorFile",
]  # fmt: skip
TYPES = {"flank_wear", "adhesion", "flank_wear+adhesion"}


class LabelError(ValueError):
    """labels.csv or sets.csv is not what the README describes."""


def read_labels(path: Path | None = None) -> pd.DataFrame:
    df = pd.read_csv(path or RAW / "matwi" / "labels.csv")
    if list(df.columns) != COLUMNS:
        raise LabelError(f"unexpected columns {list(df.columns)}")
    bad = set(df["type"].dropna()) - TYPES
    if bad:
        raise LabelError(f"unknown wear types {sorted(bad)}")
    if (df["wear"].dropna() < 0).any():
        raise LabelError("negative wear")
    df["tool"] = df["Set"].astype(int)
    df["image_time"] = pd.to_datetime(df["ImageDateTime"])
    df["sensor_time"] = pd.to_datetime(df["SensorDateTime"])
    return df


def recordings(df: pd.DataFrame) -> pd.DataFrame:
    """One row per sensor file, numbered by start time inside its tool. ``cut`` starts at 0."""
    r = df.dropna(subset=["SensorName"]).drop_duplicates(["tool", "SensorName"])
    r = r.sort_values(["tool", "sensor_time"], kind="stable")
    out = r[["tool", "SensorName", "sensor_time"]].rename(columns={"SensorName": "sensor"})
    out["cut"] = out.groupby("tool").cumcount()
    return out.reset_index(drop=True)


def photos(df: pd.DataFrame) -> pd.DataFrame:
    """One row per photo. A photo listed twice with different wear is an error, not an average."""
    p = df.dropna(subset=["ImageName"]).copy()
    spread = p.groupby(["tool", "ImageName"])["wear"].nunique()
    p["conflicting"] = p.set_index(["tool", "ImageName"]).index.map(spread > 1)
    p = p.sort_values(["tool", "image_time"], kind="stable").drop_duplicates(["tool", "ImageName"])
    out = p[["tool", "ImageName", "image_time", "wear", "type", "SensorName", "conflicting"]].rename(
        columns={"ImageName": "image", "SensorName": "published_sensor", "type": "wear_type"}
    )
    out.loc[out["conflicting"], "wear"] = float("nan")
    return out.reset_index(drop=True)


def _number(text: object) -> float:
    """'185/148' is two feeds in one run: the settings changed, so the value is unknown."""
    s = str(text).strip()
    return float(s) if re.fullmatch(r"\d+(\.\d+)?", s) else float("nan")


def read_sets(path: Path | None = None) -> pd.DataFrame:
    df = pd.read_csv(path or RAW / "matwi" / "sets.csv", index_col=0)
    out = pd.DataFrame(
        {
            "tool": [int(i.split()[1]) for i in df.index],
            "vc": [_number(v) for v in df["Vc"]],
            "rpm": [_number(v) for v in df["n"]],
            "fz": [_number(v) for v in df["fz"]],
            "vf": [_number(v) for v in df["Vf"]],
            "ap": [_number(v) for v in df["Ap"]],
            "material": [str(m).replace(" ", "").upper() for m in df["material"]],
            "teeth": df["z"].astype(int).to_list(),
            "coating_note": df["Coating"].fillna("").to_list(),
        }
    )
    return out.reset_index(drop=True)
