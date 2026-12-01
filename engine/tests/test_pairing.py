from __future__ import annotations

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from secondlook.ingest import labels, pairing

T0 = pd.Timestamp("2023-01-01 08:00:00")


def recs(starts: list[float], tool: int = 1) -> pd.DataFrame:
    s = sorted(starts)
    return pd.DataFrame(
        {
            "tool": tool,
            "sensor": [f"r{i}" for i in range(len(s))],
            "sensor_time": [T0 + pd.Timedelta(seconds=x) for x in s],
            "cut": range(len(s)),
        }
    )


def pics(times: list[float], tool: int = 1, published: list[str | None] | None = None) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "tool": tool,
            "image": [f"p{i}" for i in range(len(times))],
            "image_time": [T0 + pd.Timedelta(seconds=x) for x in times],
            "wear": 30.0,
            "wear_type": "flank_wear",
            "published_sensor": published or [None] * len(times),
            "conflicting": False,
        }
    )


def test_photo_gets_the_recording_just_before_it():
    q = pairing.pair(recs([0, 100, 200]), pics([90, 190]))
    assert q["sensor"].tolist() == ["r0", "r1"]
    assert q["reason"].eq("latest recording started before the photo").all()


def test_photo_before_any_recording_is_kept_but_unpaired():
    q = pairing.pair(recs([100]), pics([50]))
    assert not q["paired"].any()
    assert q["reason"].iloc[0].startswith("no recording of this tool")


def test_photo_long_after_the_last_cut_is_not_paired():
    q = pairing.pair(recs([0]), pics([pairing.MAX_GAP_S + 1]))
    assert not q["paired"].any()


def test_second_photo_after_one_recording_is_flagged():
    q = pairing.pair(recs([0, 500]), pics([50, 60]))
    assert q["paired"].tolist() == [True, False]
    assert "another insert" in q["reason"].iloc[1]


def test_never_pairs_across_tools():
    r = pd.concat([recs([0], tool=1), recs([40], tool=2)])
    q = pairing.pair(r, pics([50], tool=1))
    assert q["sensor"].tolist() == ["r0"]
    assert q["sensor_time"].tolist() == [T0]


def test_audit_reports_a_published_pair_that_is_one_cut_late():
    r = recs([0, 100, 200])
    q = pairing.pair(r, pics([190, 290], published=["r0", "r2"]))
    a = pairing.audit(r, q)
    assert a["total"]["published_pairs_wrong"] == 1
    assert a["tools"]["1"]["published_pairs_late_by_cuts"] == {"1": 1}


@settings(max_examples=60, deadline=None)
@given(
    st.lists(st.integers(0, 5000), min_size=1, max_size=20, unique=True),
    st.lists(st.integers(0, 6000), min_size=1, max_size=20, unique=True),
)
def test_a_paired_recording_always_starts_before_and_nothing_lies_between(starts, times):
    r = recs(starts)
    q = pairing.pair(r, pics(times))
    for row in q[q["paired"]].itertuples():
        assert row.sensor_time < row.image_time
        between = (r["sensor_time"] > row.sensor_time) & (r["sensor_time"] < row.image_time)
        assert not between.any()


def test_changed_feed_is_unknown_not_averaged():
    assert pd.isna(labels._number("185/148"))
    assert pd.isna(labels._number("?"))
    assert labels._number("0.05") == 0.05


def test_photo_listed_twice_with_different_wear_loses_its_label():
    df = pd.DataFrame(
        {
            "tool": [1, 1],
            "ImageName": ["a", "a"],
            "image_time": [T0, T0],
            "wear": [30.0, 60.0],
            "type": ["flank_wear"] * 2,
            "SensorName": ["s", "t"],
        }
    )
    out = labels.photos(df)
    assert len(out) == 1
    assert pd.isna(out["wear"].iloc[0])
