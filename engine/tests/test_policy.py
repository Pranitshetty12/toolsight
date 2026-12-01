from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from secondlook import evaluate
from secondlook import policy as p
from tests.conftest import TOOLS

ALL = frozenset(TOOLS)
C = p.Costs()


@pytest.fixture(scope="module")
def table(lab):
    return p.build_table(lab, ALL - {2}, 2)


def test_no_state_has_a_photo_from_the_future(table):
    assert (table.photo_cut <= table.cut).all()
    assert set(table.photo_cut[table.photo_cut >= 0]) <= set(table.photos.tolist())


def test_policy_cannot_see_a_photo_it_did_not_take(table, lab):
    """Garbling every photo after the run's last look must not change a single decision."""
    run = p.replay(table, None, C)
    taken = {c for c, a in run.log if a == p.PHOTO}
    f = lab.by[2].copy()
    hidden = ~f["cut"].isin(taken)
    f.loc[hidden, lab.e_cols + lab.cv_cols] = 50.0
    old = lab.by[2]
    lab.by[2] = f
    key = ("out2", ALL - {2})
    kept = lab._memo.pop(key, None)
    try:
        again = p.replay(p.build_table(lab, ALL - {2}, 2), None, C)
    finally:
        lab.by[2] = old
        if kept is not None:
            lab._memo[key] = kept
    assert again.log == run.log


def test_a_dear_photo_is_never_taken(table):
    run = p.replay(table, None, p.Costs(photo=1000))
    assert run.photos == 0 or all(a == p.UNSURE for _, a in run.log if a not in (p.PHOTO, p.CHANGE))


def test_a_free_photo_is_taken_more_often_than_a_dear_one(table):
    assert p.replay(table, None, p.Costs(photo=0.05)).photos >= p.replay(table, None, p.Costs(photo=4)).photos


def test_dearer_worn_cuts_never_change_the_tool_later(table):
    at = [p.replay(table, None, p.Costs(worn_cut=w), look="never").change_at for w in (1, 4, 16)]
    at = [table.n_cuts if a is None else a for a in at]
    assert at[0] >= at[1] >= at[2]


def test_unsure_is_never_called_keep(table):
    i = 0
    before = table.unsure[i]
    table.unsure[i] = True
    try:
        assert p.decide(table, i, C, can_look=True)[0] == p.UNSURE
        assert p.decide(table, i, C, can_look=False)[0] == p.UNSURE
    finally:
        table.unsure[i] = before


def test_settlement_prices_what_happened():
    late = p.settle(1, "x", 50, 30, 34, 2, 0, C)
    assert (late.worn_cuts, late.unused_cuts, late.missed) == (5, 0, True)
    assert late.cost == 2 * 1 + 5 * 4
    early = p.settle(1, "x", 50, 30, 19, 0, 0, C)
    assert (early.worn_cuts, early.unused_cuts, early.missed) == (0, 10, False)
    assert early.cost == 5
    never = p.settle(1, "x", 50, 30, None, 0, 0, C)
    assert never.worn_cuts == 20
    assert never.missed
    unworn = p.settle(1, "x", 50, None, None, 0, 0, C)
    assert unworn.cost == 0


@settings(max_examples=80, deadline=None)
@given(st.integers(1, 120), st.integers(0, 119), st.one_of(st.none(), st.integers(0, 119)))
def test_nothing_beats_perfect_hindsight(n, cross, at):
    cross = min(cross, n - 1)
    at = None if at is None else min(at, n - 1)
    best = p.hindsight(1, n, cross, C)
    assert p.settle(1, "x", n, cross, at, 0, 0, C).cost >= best.cost


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), 1e9])
def test_impossible_costs_are_refused(bad):
    with pytest.raises(ValueError, match="cost photo"):
        p.Costs(photo=bad)


def test_threshold_change_uses_only_the_past():
    s = np.array([10.0, 20, 30, 500, 500, 500])
    at = p.threshold_change(s, 150)
    assert at == 3
    assert p.threshold_change(s[: at + 1], 150) == at
    assert p.threshold_change(np.full(5, np.nan), 10) == 5


def test_caution_is_chosen_on_training_tools_only(lab):
    train = ALL - {2}
    inner = evaluate.train_tables(lab, train)
    assert sorted(t.tool for t, _ in inner) == sorted(train)
    assert p.choose_caution(inner, C) in p.CAUTIONS


def test_caution_never_changes_how_a_run_is_settled(table):
    a = p.replay(table, 40, C, caution=8.0)
    again = p.settle(2, "x", table.n_cuts, 40, a.change_at, a.photos, 0, C)
    assert a.cost == again.cost


def test_more_caution_never_keeps_the_tool_longer(table):
    at = [p.replay(table, None, C, look="never", caution=k).change_at for k in p.CAUTIONS]
    at = [table.n_cuts if a is None else a for a in at]
    assert at == sorted(at, reverse=True)


def test_no_label_claims_a_tool_is_safe():
    from secondlook.db.models import ACTIONS

    labels = {p.KEEP, p.PHOTO, p.CHANGE, p.UNSURE}
    assert labels == set(ACTIONS)
    for word in ("SAFE", "HEALTHY", "FINE", "GOOD", "OK"):
        assert not any(word in label.split() for label in labels)
