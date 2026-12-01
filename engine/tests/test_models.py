from __future__ import annotations

import numpy as np
import pytest

from secondlook import calibrate, gate, leakage, truth
from secondlook.gated import gated
from secondlook.models import Lab, tool_weights
from secondlook.stats import ratio_interval, tool_interval
from tests.conftest import TOOLS, make_tools

ALL = frozenset(TOOLS)


def test_every_tool_weighs_the_same():
    w = tool_weights(np.array([1] * 10 + [2] * 90))
    assert w[:10].sum() == pytest.approx(w[10:].sum())


def test_fusion_beats_the_mean_on_a_tool_it_never_saw(lab):
    train = ALL - {3}
    st = gate.fresh_states(lab, lab.outputs(train, 3))
    err = gate.mae(st.y, lab.fuse(train, st))
    assert err < 0.5 * gate.mae(st.y, np.full(len(st.y), lab.base(train).mean))


def test_changing_the_held_out_tool_does_not_change_the_models(tools_df):
    fast = {"n_estimators": 20, "n_jobs": 2}
    a = Lab(tools_df, sensor_params=fast)
    changed = tools_df.copy()
    changed.loc[changed["tool"] == 3, "wear"] = 999.0
    b = Lab(changed, sensor_params=fast)
    train = ALL - {3}
    x = a.by[3]
    pa, pb = a.outputs(train, 3, x), b.outputs(train, 3, x)
    for col in ("sensor", "photo", "opencv", "cut_model"):
        np.testing.assert_array_equal(pa[col], pb[col])


def test_fitting_order_does_not_matter(tools_df):
    fast = {"n_estimators": 20, "n_jobs": 2}
    a, b = Lab(tools_df, sensor_params=fast), Lab(tools_df, sensor_params=fast)
    train = ALL - {2}
    b.base(ALL - {1})
    np.testing.assert_allclose(a.outputs(train, 2)["sensor"], b.outputs(train, 2)["sensor"])


def test_a_photo_from_the_future_is_refused(lab):
    out = lab.outputs(ALL - {1}, 1)
    with pytest.raises(leakage.LeakError, match="future"):
        lab.states(out, np.array([4]), np.array([5]))


def test_missing_photo_and_missing_sensors_still_give_an_answer(lab):
    train = ALL - {1}
    f = lab.by[1].copy()
    f[lab.s_cols] = np.nan
    out = lab.outputs(train, 1, f)
    shot = int(out.loc[out["photo"].notna(), "cut"].iloc[5])
    st = lab.states(out, np.array([shot, shot]), np.array([shot, -1]))
    assert np.isfinite(lab.fuse(train, st)).all()


def test_swapping_photos_hurts(lab):
    train = ALL - {2}
    st = gate.fresh_states(lab, lab.outputs(train, 2))
    rng = np.random.default_rng(0)
    alt = lab.outputs(train, 2, gate.swapped(lab, train, 2, "other tool", rng))
    st2 = lab.states(alt, st.cut, st.cut.copy())
    assert gate.mae(st.y, lab.fuse(train, st2)) > gate.mae(st.y, lab.fuse(train, st)) + 5


def test_shuffled_labels_leave_no_skill(tools_df):
    lab = Lab(tools_df, shuffle=True, sensor_params={"n_estimators": 40, "n_jobs": 2})
    train = ALL - {4}
    st = gate.fresh_states(lab, lab.outputs(train, 4))
    err = gate.mae(st.y, lab.fuse(train, st))
    assert err > 0.85 * gate.mae(st.y, np.full(len(st.y), np.nanmean(st.y)))


def test_ranges_cover_and_narrow_with_a_fresh_photo(lab):
    train = ALL - {5}
    b = calibrate.bands(lab, train)
    out = lab.outputs(train, 5)
    st = gate.fresh_states(lab, out)
    p = lab.fuse(train, st)
    lo, hi = b.range(p, st)
    assert np.mean((st.y >= lo) & (st.y <= hi)) > 0.7
    none = lab.states(out, st.cut, np.full(len(st.cut), -1))
    lo0, hi0 = b.range(lab.fuse(train, none), none)
    assert np.mean(hi - lo) < np.mean(hi0 - lo0)


def test_probability_rises_with_wear_and_horizon(lab):
    train = ALL - {5}
    b = calibrate.bands(lab, train)
    st = gate.fresh_states(lab, lab.outputs(train, 5))
    p = b.p_at_least(np.linspace(0, 400, len(st.y)), st, 200.0)
    assert p[0] < 0.05
    assert p[-1] > 0.95
    pred = lab.fuse(train, st)
    assert (b.p_within(pred, st, 200, 10) >= b.p_at_least(pred, st, 200) - 1e-9).all()
    rem = b.remaining(pred, st, 200.0)
    assert (np.diff(rem, axis=1) >= 0).all()


def test_disagreement_widens_the_range(lab):
    train = ALL - {5}
    b = calibrate.bands(lab, train)
    out = lab.outputs(train, 5).copy()
    st = gate.fresh_states(lab, out)
    st.x["sensor_at_photo"] = st.x["photo"] + b.gap_limit + 50
    assert b.disagreement(st).all()
    b.inflate = 2.0
    p = np.full(len(st.y), 100.0)
    lo, hi = b.range(p, st)
    st.x["sensor_at_photo"] = st.x["photo"]
    lo2, hi2 = b.range(p, st)
    assert (hi - lo).mean() > 1.5 * (hi2 - lo2).mean()


def test_crossing_needs_confirmation():
    c = np.arange(6)
    assert truth.crossing(c, np.array([50, 250, 60, 210, 220, 230]), 200) == 3
    assert truth.crossing(c, np.array([50, 250, 60, 70, 80, 90]), 200) is None
    assert truth.crossing(c, np.array([50, 60, np.nan, 70, np.nan, 210]), 200) == 5


def test_intervals_resample_tools():
    m, lo, hi = tool_interval(np.array([1.0, 1.0, 1.0]))
    assert (m, lo, hi) == (1.0, 1.0, 1.0)
    r, lo, hi = ratio_interval(np.array([1, 0]), np.array([1, 1]))
    assert r == 0.5
    assert (lo, hi) == (0.0, 1.0)


def test_gate_summary_reports_every_run():
    rows = gate.run_seed(make_tools(TOOLS[:4], n=30), TOOLS[:4], 0, sensor_params={"n_estimators": 10})
    s = gate.summary(rows)
    assert s["tools"] == 4
    assert len(s["runs"]) == 1
    assert "late fusion - average" in s["paired"]


def test_gated_network_never_weighs_a_missing_source(lab):
    train = ALL - {1}
    out = lab.outputs(train, 1)
    st = lab.states(out, np.array([10, 20]), np.array([-1, -1]))
    p, share = gated(lab, train).predict(st)
    assert np.isfinite(p).all()
    np.testing.assert_allclose(share[:, 0], 1.0, atol=1e-5)
