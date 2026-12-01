"""Break seven critical rules, one at a time, and require the suite to notice.

Each case patches the real code the way a careless change would and then runs the real test that guards
the rule. If that test still passes, the rule is not guarded and this file fails. Nothing is cleaned up
before the check: pytest's monkeypatch undoes the break after the assertion.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from secondlook import leakage, policy
from secondlook.ingest import pairing
from secondlook.models import Lab
from secondlook.sensors import features
from tests import test_leakage, test_models, test_pairing, test_policy
from tests.conftest import TOOLS

ALL = frozenset(TOOLS)


def caught(guard, *args) -> bool:
    try:
        guard(*args)
    except (AssertionError, leakage.LeakError, ValueError, IndexError):
        return True
    except pytest.fail.Exception:  # 'DID NOT RAISE'
        return True
    return False


def test_1_using_a_future_cut(monkeypatch):
    def peeking(df, cols):
        v = df[cols].to_numpy(float)
        ref = np.nanmedian(v, axis=0)  # the whole life, not the early cuts
        rel = pd.DataFrame(v - ref, columns=[f"r.{c}" for c in cols], index=df.index)
        return pd.concat([rel, rel.add_prefix("t")], axis=1)

    assert not caught(test_leakage.test_relative_features_use_only_the_past)
    monkeypatch.setattr(features, "relative", peeking)
    assert caught(test_leakage.test_relative_features_use_only_the_past)


def test_2_splitting_by_row(monkeypatch):
    """Training on rows of the held-out tool must be noticed."""
    assert not caught(test_leakage.test_a_tool_on_both_sides_is_refused)
    monkeypatch.setattr(leakage, "tools", lambda train, test: None)
    assert caught(test_leakage.test_a_tool_on_both_sides_is_refused)


def test_3_fitting_the_scaler_on_every_tool(monkeypatch, tools_df):
    real = Lab.labelled

    def everything(self, tools):
        return real(self, frozenset(self.by))

    assert not caught(test_models.test_changing_the_held_out_tool_does_not_change_the_models, tools_df)
    monkeypatch.setattr(Lab, "labelled", everything)
    assert caught(test_models.test_changing_the_held_out_tool_does_not_change_the_models, tools_df)


def test_4_letting_the_policy_see_a_hidden_photo(monkeypatch, lab):
    real = policy.Table.row

    def peek(self, cut, photo_cut):
        seen = self.photos[self.photos <= cut]
        return real(self, cut, int(seen[-1]) if len(seen) else -1)

    table = policy.build_table(lab, ALL - {2}, 2)
    assert not caught(test_policy.test_policy_cannot_see_a_photo_it_did_not_take, table, lab)
    monkeypatch.setattr(policy.Table, "row", peek)
    assert caught(test_policy.test_policy_cannot_see_a_photo_it_did_not_take, table, lab)


def test_5_pairing_the_wrong_photo(monkeypatch):
    real = pd.merge_asof

    def nearest(*a, **kw):
        kw["direction"] = "nearest"
        kw.pop("allow_exact_matches", None)
        return real(*a, **kw)

    assert not caught(test_pairing.test_photo_gets_the_recording_just_before_it)
    monkeypatch.setattr(pairing.pd, "merge_asof", nearest)
    assert caught(test_pairing.test_photo_gets_the_recording_just_before_it)


def test_6_skipping_cant_tell(monkeypatch, lab):
    table = policy.build_table(lab, ALL - {2}, 2)

    def sure(t, i, costs, *, can_look, caution=1.0):
        p = policy.prices(t, i, costs, caution)
        return min(p, key=p.__getitem__), p

    assert not caught(test_policy.test_unsure_is_never_called_keep, table)
    monkeypatch.setattr(policy, "decide", sure)
    assert caught(test_policy.test_unsure_is_never_called_keep, table)


def test_7_calling_keep_cutting_safe(monkeypatch):
    assert not caught(test_policy.test_no_label_claims_a_tool_is_safe)
    monkeypatch.setattr(policy, "KEEP", "SAFE TO CUT")
    assert caught(test_policy.test_no_label_claims_a_tool_is_safe)
