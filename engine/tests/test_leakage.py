from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from secondlook import leakage, splits
from secondlook.gate import planted_leak
from secondlook.ingest import labels
from secondlook.models import Lab
from secondlook.sensors import features
from tests.conftest import make_tools

SETS = """,Vc,n,fz,Vf,Ae,Ap,material,crop,Coating,z
Set 1,?,?,?,?,1,1,CK45,"0, 0, 1, 1",,1
Set 2,120,2547,0.08,203,1,1,CK45,"0, 0, 1, 1",,1
Set 3,150,3184,0.05,159,1,1,CK45,"0, 0, 1, 1",,1
Set 4,174,3705,0.05,185,1,1,CK45,"0, 0, 1, 1",,1
Set 5,174,3705,0.04,148,1,1,RVS 304,"0, 0, 1, 1",,1
Set 6,174,3705,0.04,185/148,1,1,CK45,"0, 0, 1, 1",other,1
Set 7,150,3184,0.03,191,1,1,RVS304,"0, 0, 1, 1",,2
"""


@pytest.fixture
def sets(tmp_path):
    p = tmp_path / "sets.csv"
    p.write_text(SETS)
    return labels.read_sets(p)


def test_exclusions_follow_the_written_rules(sets):
    out = splits.exclusions(sets)
    assert set(out) == {1, 6, 7}
    assert "settings" in out[1]
    assert "feed" in out[6]
    assert "insert" in out[7]


def test_split_is_disjoint_complete_and_stable(sets):
    s = splits.draw(sets)
    assert not set(s.development) & set(s.final)
    assert set(s.development) | set(s.final) | set(s.excluded) == set(range(1, 8))
    assert s == splits.draw(sets)
    assert {5} <= set(s.final)  # the only RVS304 tool


@pytest.mark.parametrize(
    "name", ["tool", "Set", "ImageID", "image", "s.seconds_cut", "corner_x", "wear", "a.file", "sensor_time"]
)
def test_banned_columns_are_refused(name):
    with pytest.raises(leakage.LeakError, match="banned"):
        leakage.columns(["r.s.acc.kurt", name])


def test_honest_columns_pass():
    leakage.columns(["r.s.acc.kurt", "tr.s.fz.l.wave3", "cv.bright", "e.12"])


def test_a_tool_on_both_sides_is_refused():
    with pytest.raises(leakage.LeakError, match="both sides"):
        leakage.tools([1, 2, 3], [3])


def test_final_tools_are_locked():
    lab = Lab(make_tools(), final=(5,), sensor_params={"n_estimators": 5})
    with pytest.raises(leakage.LeakError, match="locked"):
        lab.base(frozenset({4, 5}))


def test_planted_label_is_caught(tools_df):
    assert "planted" in planted_leak(tools_df, (1, 2, 3, 4, 5))


def test_predicting_a_training_tool_is_refused(lab):
    with pytest.raises(leakage.LeakError, match="both sides"):
        lab.outputs(frozenset({1, 2}), 2)


def test_relative_features_use_only_the_past():
    rng = np.random.default_rng(1)
    h = pd.DataFrame({"cut": range(40), "s.a": rng.normal(size=40), "s.b": rng.normal(size=40)})
    h.loc[0:4, "s.b"] = np.nan
    for at in (0, 2, 5, 20, 39):
        leakage.past_only(lambda d: features.relative(d, ["s.a", "s.b"]), h, at)


def test_the_past_check_catches_a_feature_that_looks_ahead():
    h = pd.DataFrame({"cut": range(10), "s.a": np.arange(10.0)})
    with pytest.raises(leakage.LeakError, match="future"):
        leakage.past_only(lambda d: d[["s.a"]] - d["s.a"].mean(), h, 4)


def test_unordered_cuts_are_refused():
    with pytest.raises(ValueError, match="order"):
        features.relative(pd.DataFrame({"cut": [1, 0], "s.a": [1.0, 2.0]}), ["s.a"])
