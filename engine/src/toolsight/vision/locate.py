"""Find the tool corner in a photo and cut out the edge, the same way for every set.

The published per-set crops are not used: they would tell a model which set it is looking at.
The corner is where the cutting edge line meets the side of the insert, dark against a bright,
out-of-focus background.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

WORK_W = 1374  # search at this width
#: crop around the corner in half-size pixels: left, up, right, down
CROP = (60, 130, 540, 270)
CROP_SIZE = (600, 400)


@dataclass(frozen=True)
class Corner:
    x: float  # half-size pixels
    y: float
    slope: float  # of the cutting edge, rows per column
    strength: float  # brightness step along the edge line
    found: bool


def boundary(gray: np.ndarray) -> np.ndarray:
    """First dark column of every row, or the image width when the row stays bright."""
    g = cv2.GaussianBlur(gray, (0, 0), 2.0).astype(np.float32)
    w = g.shape[1]
    bg = np.median(g[:, : max(8, w // 14)], axis=1, keepdims=True)
    dark = g < 0.62 * bg
    # a run of dark pixels, so dust on the background does not count
    run = cv2.erode(dark.astype(np.uint8), np.ones((3, 9), np.uint8), anchor=(0, 1)).astype(bool)
    first = np.where(run.any(axis=1), run.argmax(axis=1), w)
    return first.astype(np.float32)


def find_line(small: np.ndarray, x0: int) -> tuple[float, float, float]:
    """The cutting edge: the dark-to-bright line that starts near ``x0`` and falls to the right.

    Returns (row at x0, slope, strength). Every candidate line is scored by the brightness step along
    it, so a chip or a speck on part of the edge does not decide the answer.
    """
    g = cv2.GaussianBlur(small, (0, 0), 1.6).astype(np.float32)
    gy = np.zeros_like(g)
    gy[3:-3] = g[6:] - g[:-6]
    gy = np.clip(gy, -25, 25)
    h, w = g.shape
    xs = np.arange(x0 + 30, min(w - 1, x0 + 330), 3)
    if len(xs) < 20:
        return 0.0, 0.0, 0.0
    slopes = np.arange(0.04, 0.42, 0.01)
    rows = np.arange(int(0.05 * h), int(0.85 * h))
    best: list[tuple[float, float, float]] = []
    for m in slopes:
        drop = np.rint(m * (xs - x0)).astype(int)
        yy = rows[:, None] + drop[None, :]
        ok = yy < h - 4
        val = np.where(ok, gy[np.minimum(yy, h - 1), xs[None, :]], 0.0)
        # share of the line that is a real step, times its mean height
        score = (val > 4).mean(axis=1) * np.clip(val, 0, None).mean(axis=1)
        i = int(np.argmax(score))
        best.append((float(score[i]), float(rows[i]), float(m)))
    top = max(best)
    return top[1], top[2], top[0]


def side_column(b: np.ndarray, r: int, fallback: int) -> float:
    """Where the insert's left side would meet row ``r``, from a robust line fitted below it."""
    ys = np.arange(r + 50, min(len(b) - 1, r + 240), 4)
    if len(ys) < 12:
        return float(fallback)
    xs = b[ys]
    i, j = np.triu_indices(len(ys), k=8)
    m = float(np.median((xs[j] - xs[i]) / (ys[j] - ys[i])))
    m = float(np.clip(m, -0.1, 0.5))
    return float(np.median(xs - m * (ys - r)))


def find_corner(photo: np.ndarray) -> Corner:
    """``photo`` is a half-size BGR image."""
    gray = cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY)
    scale = WORK_W / gray.shape[1]
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = small.shape
    b = boundary(small)
    pad = np.pad(b, 4, mode="edge")
    b = np.median(np.lib.stride_tricks.sliding_window_view(pad, 9), axis=1)
    inside = b[int(0.08 * h) : int(0.9 * h)]
    inside = inside[inside < 0.8 * w]
    if len(inside) < 0.3 * h:
        return Corner(0.0, 0.0, 0.0, 0.0, False)
    x0 = int(np.percentile(inside, 3))
    row, slope, strength = find_line(small, x0)
    if strength < 0.6:
        return Corner(0.0, 0.0, 0.0, 0.0, False)
    # the insert side at the line's height gives the corner's column
    r = int(np.clip(row, 5, h - 6))
    # fitted well below the corner, so a shiny or broken corner does not move the crop
    line = side_column(b, r, x0)
    # and, because a bright part can hide the side lower down, never right of what is seen here
    near = b[max(0, r - 12) : min(h, r + 75)]
    near = near[near < 0.8 * w]
    seen = float(np.percentile(near, 15)) if len(near) else float(x0)
    x = max(min(line, seen), seen - 80.0)
    y = row + slope * (x - x0)
    return Corner(x / scale, y / scale, slope, strength, True)


def crop_edge(photo: np.ndarray, corner: Corner) -> np.ndarray:
    """Fixed-size window placed by the corner. Outside the photo is filled by reflection."""
    left, up, right, down = CROP
    x0, y0 = round(corner.x) - left, round(corner.y) - up
    x1, y1 = round(corner.x) + right, round(corner.y) + down
    h, w = photo.shape[:2]
    pad = (max(0, -y0), max(0, y1 - h), max(0, -x0), max(0, x1 - w))
    if any(pad):
        photo = cv2.copyMakeBorder(photo, *pad, cv2.BORDER_REFLECT_101)
        x0, x1, y0, y1 = x0 + pad[2], x1 + pad[2], y0 + pad[0], y1 + pad[0]
    return photo[y0:y1, x0:x1]


BLANK = 110  # what the encoder sees where there is no edge


def isolate(crop: np.ndarray, slope: float) -> np.ndarray:
    """Keep only the edge: flatten everything above it, left of the insert, and far below.

    The blurred background and the holder say which camera setup this is. A patch map showed the photo
    model was using them, so they are removed before anything is encoded.
    """
    h, w = crop.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    left, up = CROP[0], CROP[1]
    depth = yy - (up + slope * (xx - left))
    side = xx - (left - 6 + 0.15 * (yy - up))
    keep = ((depth > -35) & (depth < 170) & (side > 0)).astype(np.float32)
    soft = cv2.GaussianBlur(keep, (0, 0), 3)[..., None]
    return np.asarray(crop * soft + BLANK * (1 - soft)).astype(np.uint8)


def relight(crop: np.ndarray) -> np.ndarray:
    """Even out slow lighting changes and fix the overall level, keeping fine texture."""
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB)
    light = lab[..., 0].astype(np.float32)
    lo, hi = np.percentile(light, [1, 99])
    flat = np.clip((light - lo) / max(hi - lo, 1.0), 0, 1) * 255
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
    lab[..., 0] = clahe.apply(flat.astype(np.uint8))
    out = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    # remove the camera's colour cast: it differs between sets and says nothing about wear
    gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
