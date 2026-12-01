"""Measure the worn part of the edge with OpenCV, in pixels, and score the photo itself.

There are no wear masks and no verified scale in the data, so nothing here is called a segmentation
and nothing is in micrometers. The measurement compares the edge near the corner, which cuts, with
the same edge further along, which did not.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import cv2
import numpy as np

from secondlook.vision.locate import CROP, Corner

DEPTH = 150  # rows below the edge that are examined
ABOVE = 30
CUT_ZONE = (10, 300)  # columns right of the corner that may have cut
REF_ZONE = (360, 530)  # columns that did not


@dataclass(frozen=True)
class Measured:
    land_p50: float
    land_p90: float
    land_max: float
    area: float
    white_p90: float
    white_mean: float
    shine_p50: float
    shine_p90: float
    shine_area: float
    light_ratio: float
    recession_p90: float
    built_up: float  # material standing above the edge line
    bright: float  # share of the cut zone that shines
    rough: float
    edge_contrast: float


@dataclass(frozen=True)
class Quality:
    sharpness: float
    glare: float
    debris: float
    strength: float
    ok: bool
    reason: str


BAD = Quality(0, 0, 0, 0, False, "cutting edge not found")
MIN_SHARPNESS = 2.0
MAX_GLARE = 0.45
MIN_STRENGTH = 1.2


def unroll(crop: np.ndarray, corner: Corner) -> tuple[np.ndarray, np.ndarray]:
    """Straighten the edge: row ABOVE of the result is the cutting edge in every column.

    Returns the straightened gray image and the edge row per column in the crop.
    """
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    g = cv2.GaussianBlur(gray, (0, 0), 1.5).astype(np.float32)
    h, w = g.shape
    left, up = CROP[0], CROP[1]
    xs = np.arange(left, w)
    start = up + corner.slope * (xs - left)
    step = np.zeros_like(g)
    step[4:-4] = np.clip(g[8:] - g[:-8], 0, 40)
    # follow the strongest dark-to-bright step near the line, as the smoothest path (dynamic program)
    reach = 45
    cost = np.zeros((2 * reach + 1, len(xs)), np.float32)
    for j, (x, s) in enumerate(zip(xs, start, strict=True)):
        rows = np.clip(round(float(s)) + np.arange(-reach, reach + 1), 0, h - 1)
        cost[:, j] = -step[rows, x]
    total = cost.copy()
    back = np.zeros(cost.shape, np.int8)
    for j in range(1, len(xs)):
        prev = total[:, j - 1]
        opts = np.stack([np.r_[np.inf, prev[:-1]] + 1.5, prev, np.r_[prev[1:], np.inf] + 1.5])
        k = opts.argmin(axis=0)
        total[:, j] += opts[k, np.arange(len(prev))]
        back[:, j] = k - 1
    path = np.zeros(len(xs), int)
    path[-1] = int(total[:, -1].argmin())
    for j in range(len(xs) - 1, 0, -1):
        path[j - 1] = path[j] + back[path[j], j]
    edge = np.round(start).astype(int) + path - reach
    rows2 = edge[None, :] + np.arange(-ABOVE, DEPTH)[:, None]
    flat = gray[np.clip(rows2, 0, h - 1), np.broadcast_to(xs, rows2.shape)]
    return flat, edge


def measure(crop: np.ndarray, corner: Corner) -> Measured:
    flat, edge = unroll(crop, corner)
    f = cv2.GaussianBlur(flat, (0, 0), 1.2).astype(np.float32)
    n = f.shape[1]
    a, z = CUT_ZONE[0], min(CUT_ZONE[1], n)
    ra, rz = REF_ZONE[0], min(REF_ZONE[1], n)
    body = f[ABOVE:]
    # Slow lighting differs along the edge, so each column is compared with its own deeper part and
    # the texture with the uncut stretch of edge.
    slow = cv2.GaussianBlur(body, (0, 0), 25)
    detail = body - slow
    ref_sd = float(np.median(np.abs(detail[:, ra:rz])) * 1.48 + 5.0)
    tex = cv2.boxFilter(np.abs(detail), -1, (9, 5))
    tex_ref = np.median(tex[:, ra:rz], axis=1)
    changed = np.asarray((tex - tex_ref[:, None]) > 1.5 * ref_sd, dtype=np.uint8)
    closed = cv2.morphologyEx(changed, cv2.MORPH_CLOSE, np.ones((7, 5), np.uint8))
    # only what touches the edge counts as the wear land
    zone = closed[:, a:z].astype(np.uint8)
    count, lab = cv2.connectedComponents(zone)
    touching = set(np.unique(lab[:6])) - {0} if count > 1 else set()
    land = np.isin(lab, list(touching))
    depth = np.where(land.any(axis=0), land.shape[0] - np.argmax(land[::-1], axis=0), 0).astype(float)
    # A worn flat reflects the light: rows under the edge that outshine the uncut edge.
    white = (body[:80, a:z] > 175).sum(axis=0).astype(float)
    ref_level = float(np.percentile(body[:, ra:rz], 90))
    above = (body[:, a:z] > 1.3 * ref_level).astype(np.uint8)
    shine = cv2.morphologyEx(above, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    shine_depth = shine.sum(axis=0).astype(float)
    xs = np.arange(len(edge))
    m, c = np.polyfit(xs[ra:rz], edge[ra:rz], 1)
    drop = edge[a:z] - (m * xs[a:z] + c)
    built = np.clip(-drop, 0, None)
    return Measured(
        land_p50=float(np.percentile(depth, 50)),
        land_p90=float(np.percentile(depth, 90)),
        land_max=float(depth.max()),
        area=float(land.sum()) / 1000.0,
        white_p90=float(np.percentile(white, 90)),
        white_mean=float(white.mean()),
        shine_p50=float(np.percentile(shine_depth, 50)),
        shine_p90=float(np.percentile(shine_depth, 90)),
        shine_area=float(shine.sum()) / 1000.0,
        light_ratio=float(np.percentile(body[:40, a:z], 90) / (ref_level + 1.0)),
        recession_p90=float(np.percentile(np.clip(drop, 0, None), 90)),
        built_up=float(np.percentile(built, 90)),
        bright=float((body[:60, a:z] > 200).mean()),
        rough=float(np.median(tex[:40, a:z]) / (np.median(tex[:40, ra:rz]) + 1.0)),
        edge_contrast=float(f[ABOVE + 8, a:z].mean() - f[max(0, ABOVE - 15), a:z].mean()),
    )


def quality(crop: np.ndarray, corner: Corner) -> Quality:
    if not corner.found:
        return BAD
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    flat, _ = unroll(crop, corner)
    band = flat[ABOVE - 8 : ABOVE + 70]
    lap = cv2.Laplacian(cv2.GaussianBlur(band, (0, 0), 1.0), cv2.CV_32F)
    sharp = float(np.percentile(np.abs(lap), 97))
    glare = float((band >= 250).mean())
    up = gray[: CROP[1] - 20, CROP[0] + 60 :]
    debris = float((cv2.absdiff(up, cv2.GaussianBlur(up, (0, 0), 8)) > 18).mean())
    reason = ""
    if corner.strength < MIN_STRENGTH:
        reason = "cutting edge too faint"
    elif sharp < MIN_SHARPNESS:
        reason = "out of focus"
    elif glare > MAX_GLARE:
        reason = "glare hides the edge"
    return Quality(sharp, glare, debris, corner.strength, not reason, reason)


def as_row(m: Measured, q: Quality) -> dict[str, float]:
    row = {f"cv.{k}": float(v) for k, v in asdict(m).items()}
    row |= {"cv.sharpness": q.sharpness, "cv.glare": q.glare, "cv.debris": q.debris}
    return row
