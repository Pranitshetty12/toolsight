"""What a packed feature table must look like. Checked every time one is loaded."""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

from secondlook.ingest.labels import TYPES


def ordered(df: pd.DataFrame) -> bool:
    return bool(df["cut"].is_monotonic_increasing and df["cut"].is_unique)


def photo_after_cut(df: pd.DataFrame) -> bool:
    both = df["image_time"].notna() & df["sensor_time"].notna()
    return bool((df.loc[both, "image_time"] > df.loc[both, "sensor_time"]).all())


PACKED = pa.DataFrameSchema(
    {
        "tool": pa.Column(int, pa.Check.in_range(1, 999), coerce=True),
        "cut": pa.Column(int, pa.Check.ge(0), coerce=True),
        "sensor": pa.Column(str, unique=True),
        "wear": pa.Column(float, pa.Check.in_range(0, 5000), nullable=True, coerce=True),
        "wear_type": pa.Column(object, pa.Check.isin(sorted(TYPES)), nullable=True, required=False),
        "cv.sharpness": pa.Column(float, pa.Check.ge(0), nullable=True, coerce=True),
        "cv.glare": pa.Column(float, pa.Check.in_range(0, 1), nullable=True, coerce=True),
    },
    checks=[
        pa.Check(ordered, error="cuts must be in order and unique"),
        pa.Check(photo_after_cut, error="a photo must be taken after its recording started"),
        pa.Check(lambda d: d["tool"].nunique() == 1, error="one tool in one file"),
    ],
)


def check(df: pd.DataFrame) -> pd.DataFrame:
    return PACKED.validate(df, lazy=True)
