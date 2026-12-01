from __future__ import annotations

import json
import pickle

import numpy as np
import pytest

from secondlook import calibrate, gate, monitor, registry
from secondlook.models import Lab
from tests.conftest import TOOLS, make_tools

ALL = frozenset(TOOLS)
GOOD = {"control": True, "overall": True, "worn": True}


@pytest.fixture(scope="module")
def saved(lab, tmp_path_factory):
    root = tmp_path_factory.mktemp("models")
    return root, registry.save(lab, ALL - {1}, root)


@pytest.fixture
def second(tmp_path, tools_df):
    root = tmp_path
    shas = [
        registry.save(Lab(tools_df, seed=s, sensor_params={"n_estimators": 8, "n_jobs": 2}), ALL - {1}, root)
        for s in (0, 1)
    ]
    return root, shas


def test_a_loaded_model_predicts_the_same(saved, lab, tools_df):
    root, sha = saved
    model = registry.load(sha, root)
    fresh = Lab(tools_df)
    tools = registry.attach(model, fresh)
    a, b = lab.outputs(tools, 1), fresh.outputs(tools, 1)
    for col in ("sensor", "photo", "opencv", "cut_model"):
        np.testing.assert_allclose(a[col], b[col], rtol=1e-4)
    st_a, st_b = gate.fresh_states(lab, a), gate.fresh_states(fresh, b)
    ra = calibrate.bands(lab, tools).range(lab.fuse(tools, st_a), st_a)
    rb = calibrate.bands(fresh, tools).range(fresh.fuse(tools, st_b), st_b)
    np.testing.assert_allclose(ra, rb, rtol=1e-3)


def test_saving_twice_gives_the_same_version(saved, lab):
    root, sha = saved
    assert registry.save(lab, ALL - {1}, root) == sha


@pytest.mark.parametrize("name", registry.FILES)
def test_a_changed_file_is_refused(saved, tmp_path, name):
    import shutil

    root, sha = saved
    shutil.copytree(root / sha, tmp_path / sha)
    p = tmp_path / sha / name
    raw = bytearray(p.read_bytes())
    raw[len(raw) // 2] ^= 1
    p.write_bytes(bytes(raw))
    with pytest.raises(registry.ModelError, match="hash"):
        registry.load(sha, tmp_path)


def test_a_pickle_is_never_opened(saved, tmp_path):
    class Bomb:
        def __reduce__(self):
            return (print, ("ran",))

    sha = "a" * 64
    (tmp_path / sha).mkdir()
    for f in registry.FILES:
        (tmp_path / sha / f).write_bytes(pickle.dumps(Bomb()))
    with pytest.raises(registry.ModelError):
        registry.load(sha, tmp_path)


@pytest.mark.parametrize("name", ["../evil", "a" * 63, "Z" * 64, ""])
def test_a_model_name_cannot_be_a_path(tmp_path, name):
    with pytest.raises(registry.ModelError, match="named by its hash"):
        registry.load(name, tmp_path)


def test_extra_files_are_refused(second):
    root, (sha, _) = second
    (root / sha / "extra.pkl").write_bytes(b"x")
    with pytest.raises(registry.ModelError, match="extra"):
        registry.load(sha, root)


def test_wrong_features_are_refused(saved):
    root, sha = saved
    other = make_tools()
    other["r.s.acc.f9"] = 1.0
    with pytest.raises(registry.ModelError, match="features"):
        registry.attach(registry.load(sha, root), Lab(other))


def test_promotion_needs_every_check(second):
    root, (a, b) = second
    assert registry.promote(a, root, GOOD)
    for k in GOOD:
        assert not registry.promote(b, root, GOOD | {k: False})
    assert not registry.promote(b, root, {"overall": True})
    assert registry.live(root) == a


def test_rollback_is_one_step_and_checked(second):
    root, (a, b) = second
    registry.promote(a, root, GOOD)
    registry.promote(b, root, GOOD)
    assert registry.live(root) == b
    assert registry.rollback(root) == a
    assert registry.live(root) == a
    with pytest.raises(registry.ModelError, match="no earlier"):
        registry.rollback(root)


def test_rollback_never_makes_a_broken_version_live(second):
    root, (a, b) = second
    registry.promote(a, root, GOOD)
    registry.promote(b, root, GOOD)
    (root / a / "numbers.safetensors").write_bytes(b"broken")
    with pytest.raises(registry.ModelError):
        registry.rollback(root)
    assert registry.live(root) == b


def test_frozen_checks_compare_with_the_live_version():
    now = {"overall": 50.0, "worn": 70.0, "swapped": 65.0}
    assert all(registry.frozen_checks(now, None).values())
    assert not registry.frozen_checks(now | {"worn": 80.0}, now)["worn"]
    assert not registry.frozen_checks(now | {"swapped": 51.0}, now)["control"]
    assert not registry.frozen_checks(now | {"overall": float("nan")}, None)["overall"]


def test_monitor_names_what_is_wrong(lab):
    b = calibrate.bands(lab, ALL - {1})
    f = lab.by[1].copy()
    f["image"] = "x"
    lat = monitor.Latency()
    lat.add(12.0)
    fine = monitor.report(f, b, lat)
    assert json.dumps(fine)
    f["dead"] = "fz:railed"
    f["photo_ok"] = False
    bad = monitor.report(f, b, lat)
    broken = {w["watch"]: w for w in bad["watches"] if not w["ok"]}
    assert {"photos rejected", "broken channels"} <= set(broken)
    assert "mostly fz" in broken["broken channels"]["text"]
