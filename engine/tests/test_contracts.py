from __future__ import annotations

import pandera.errors
import pytest

from secondlook import contracts, frame
from secondlook.paths import REPO

TOOLS = sorted(int(p.stem[3:]) for p in (REPO / "data" / "features").glob("set*.parquet"))


@pytest.fixture
def packed():
    import pandas as pd

    return pd.read_parquet(frame.PACKED / f"set{TOOLS[0]:02d}.parquet")


@pytest.mark.parametrize("tool", TOOLS)
def test_every_packed_file_meets_the_contract(tool):
    assert len(frame.load_one(tool)) > 40


@pytest.mark.parametrize(
    ("column", "value"),
    [("wear", -5.0), ("wear", 9999.0), ("cv.glare", 1.5), ("wear_type", "rust"), ("cut", -1)],
)
def test_impossible_values_are_refused(packed, column, value):
    packed.loc[3, column] = value
    with pytest.raises(pandera.errors.SchemaErrors):
        contracts.check(packed)


def test_a_photo_before_its_recording_is_refused(packed):
    i = packed["image_time"].first_valid_index()
    packed.loc[i, "image_time"] = packed.loc[i, "sensor_time"]
    with pytest.raises(pandera.errors.SchemaErrors, match="after its recording"):
        contracts.check(packed)


def test_two_tools_in_one_file_are_refused(packed):
    packed.loc[0, "tool"] = 99
    with pytest.raises(pandera.errors.SchemaErrors, match="one tool"):
        contracts.check(packed)
