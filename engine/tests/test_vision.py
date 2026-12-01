from __future__ import annotations

import cv2
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from secondlook.vision import accept, locate, measure


def photo(x: int = 600, y: int = 400, slope: float = 0.2, wear: int = 0, shift: float = 1.0) -> np.ndarray:
    """A half-size photo: bright background, dark holder, a lit insert whose edge falls to the right."""
    rng = np.random.default_rng(0)
    h, w = 1836, 2748
    img = np.full((h, w), 170.0)
    img[:, x + 180 :] = 30
    yy, xx = np.mgrid[0:h, 0:w]
    side = x + 0.12 * (yy - y)
    insert = (yy > y + slope * (xx - x)) & (xx > side) & (yy < y + 800)
    img[insert] = 95 * shift
    img[insert & (xx < side + 60)] = 40
    if wear:
        land = insert & (yy < y + slope * (xx - x) + wear) & (xx > x + 80) & (xx < x + 280)
        img[land] = 200
    img = cv2.GaussianBlur(img, (0, 0), 2) + rng.normal(0, 3, (h, w))
    return cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def test_corner_is_found_wherever_the_camera_put_it():
    for x, y in ((600, 400), (900, 900), (1250, 520)):
        c = locate.find_corner(photo(x, y))
        assert c.found
        assert c.x == pytest.approx(x, abs=45)
        assert c.y == pytest.approx(y, abs=40)


def test_a_photo_without_a_tool_is_rejected_not_guessed():
    blank = np.full((1836, 2748, 3), 150, np.uint8)
    c = locate.find_corner(blank)
    assert not c.found
    assert measure.quality(blank, c).reason == "cutting edge not found"


def test_blur_lowers_sharpness_and_is_rejected():
    img = photo(wear=40)
    c = locate.find_corner(img)
    sharp = measure.quality(locate.crop_edge(img, c), c)
    soft_img = cv2.GaussianBlur(img, (0, 0), 14)
    c2 = locate.find_corner(soft_img)
    soft = measure.quality(locate.crop_edge(soft_img, c2), c2) if c2.found else measure.BAD
    assert accept.reason(sharp.sharpness, sharp.glare, sharp.strength) == ""
    assert accept.reason(soft.sharpness, soft.glare, soft.strength) == "out of focus"


@pytest.mark.parametrize("bad", [(float("nan"), 0, 9), (9, float("nan"), 9), (9, 0, float("nan"))])
def test_unknown_quality_is_rejected(bad):
    assert accept.reason(*bad) != ""


def test_a_wider_land_measures_wider():
    got = []
    for wear in (10, 30, 60):
        img = photo(wear=wear)
        c = locate.find_corner(img)
        got.append(measure.measure(locate.crop_edge(img, c), c).white_p90)
    assert got[0] < got[1] < got[2]


def test_relighting_removes_colour_and_level():
    a = locate.relight(locate.crop_edge(photo(), locate.Corner(600, 400, 0.2, 5, True)))
    b = locate.relight(locate.crop_edge(photo(shift=0.8), locate.Corner(600, 400, 0.2, 5, True)))
    assert np.abs(a.astype(float) - b).mean() < 12
    assert (a[..., 0] == a[..., 2]).all()


def test_the_background_cannot_reach_the_encoder():
    a = locate.crop_edge(photo(), locate.Corner(600, 400, 0.2, 5, True))
    b = a.copy()
    b[:80] = 255  # holder and background above the edge
    b[:, :30] = 0  # background left of the insert
    kept_a, kept_b = locate.isolate(a, 0.2), locate.isolate(b, 0.2)
    np.testing.assert_array_equal(kept_a[:60], kept_b[:60])
    np.testing.assert_array_equal(kept_a[:, :20], kept_b[:, :20])
    assert np.abs(kept_a[160:220, 150:300].astype(int) - a[160:220, 150:300]).max() <= 1


@settings(max_examples=25, deadline=None)
@given(st.floats(-50, 2800), st.floats(-50, 1900))
def test_crop_always_has_the_same_size(x, y):
    img = np.zeros((1836, 2748, 3), np.uint8)
    h, w = locate.crop_edge(img, locate.Corner(x, y, 0.2, 5, True)).shape[:2]
    assert (w, h) == locate.CROP_SIZE
