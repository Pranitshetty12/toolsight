from __future__ import annotations

import numpy as np
import pytest

from secondlook.sensors import features as f
from secondlook.sensors import rate

FS = 51200 / 31


def recording(rpm: float = 3705, start: int = 15000, stop: int = 60000, n: int = 80000, seed: int = 0):
    rng = np.random.default_rng(seed)
    t = np.arange(n) / FS
    x = rng.normal(0, 0.01, (n, 5))
    x[:, 4] += 2.7
    comb = sum(np.sin(2 * np.pi * rpm / 60 * h * t + h) / h for h in range(1, 7))
    for c in range(5):
        x[start:stop, c] += (0.3 * comb + rng.normal(0, 0.1, n))[start:stop]
    x[start:stop, 4] += 0.1
    return x


@pytest.mark.parametrize("rpm", [2547, 2866, 3184, 3705])
def test_sampling_rate_is_recovered_from_the_rotation_comb(rpm):
    x = recording(rpm)
    spacing, margin = rate.comb_spacing(x[18000:58000])
    assert rate.implied_rate(spacing, rpm) == pytest.approx(FS, rel=0.004)
    assert margin > 1.0


def test_air_cutting_is_removed():
    r = f.cutting_region(recording())
    assert r.clear
    assert 14500 <= r.start <= 20000
    assert 55000 <= r.stop <= 60500


def test_a_recording_that_never_cuts_says_so():
    x = np.random.default_rng(0).normal(size=(40000, 5))
    r = f.cutting_region(x)
    assert not r.clear
    d = f.describe(x, {})
    assert np.isnan(d["fx.l.std"])


def test_dead_railed_and_deaf_channels_become_missing():
    x = recording()
    x[:, 2] = 0.5
    x[16000:59000, 4] = 5.117
    x[:, 3] = np.random.default_rng(1).normal(0, 0.01, len(x))
    h = f.true_health(x, f.cutting_region(x), {"fx": "frozen"})
    assert h["fx"] == "frozen"
    assert h["fz"] == "railed"
    assert h["fy"] == "unresponsive"
    d = f.describe(x, {"fx": "frozen"})
    assert all(np.isnan(v) for k, v in d.items() if k.startswith(("fx.", "fy.", "fz.")))
    assert np.isfinite(d["sound.l.std"])


def test_force_shift_ignores_the_drifting_offset():
    a, b = recording(), recording()
    b[:, 4] -= 1.3
    da, db = f.describe(a, {}), f.describe(b, {})
    assert da["fz.shift"] == pytest.approx(db["fz.shift"], abs=1e-6)


def test_louder_cut_gives_a_larger_level():
    x, y = recording(), recording()
    y[15000:60000, 1] *= 2
    assert f.describe(y, {})["sound.l.std"] > f.describe(x, {})["sound.l.std"] + 0.5
