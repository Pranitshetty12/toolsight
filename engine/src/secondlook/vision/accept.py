"""Is a photo good enough to use? Decided from the photo alone, never from wear.

The limits came from looking at the quality scores of development photos: a small group at a
sharpness of 3 or less is visibly out of focus, the rest start at 4.
"""

from __future__ import annotations

import pandas as pd

MIN_SHARPNESS = 3.5
MAX_GLARE = 0.45
MIN_STRENGTH = 4.0


def reason(sharpness: float, glare: float, strength: float) -> str:
    """Empty when the photo can be used."""
    if not strength >= MIN_STRENGTH:
        return "cutting edge too faint"
    if not sharpness >= MIN_SHARPNESS:
        return "out of focus"
    if not glare <= MAX_GLARE:
        return "glare hides the edge"
    return ""


def apply(df: pd.DataFrame) -> pd.DataFrame:
    """Set ``photo_ok`` and ``photo_reason`` for rows that have a photo with a found edge."""
    out = df.copy()
    has = out["cv.sharpness"].notna()
    cols = ["cv.sharpness", "cv.glare", "strength"]
    why = [reason(*v) for v in out.loc[has, cols].itertuples(index=False)]
    out.loc[has, "photo_reason"] = why
    out["photo_ok"] = has & out["photo_reason"].eq("")
    return out
