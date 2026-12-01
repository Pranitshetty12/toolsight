"""Uploads are untrusted. Nothing is written to disk under a name a client chose, and nothing is kept.

Order matters: size first, then the bytes that say what the file is, then the header that says how big
it will become, and only then a decode.
"""

from __future__ import annotations

import io
import time
from collections import OrderedDict, deque
from typing import Any

import numpy as np
from PIL import Image

from secondlook.ingest import process
from secondlook.sensors import features as sf
from secondlook.vision import accept, locate, measure

MAX_PHOTO = 12_000_000
MAX_CSV = 16_000_000
MAX_PIXELS = 25_000_000
MAX_LINE = 400
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class UploadError(ValueError):
    """The upload is refused; the message is safe to show."""


class RateLimit:
    """At most ``n`` calls per ``seconds`` for each client. Remembers a bounded number of clients."""

    def __init__(self, n: int = 20, seconds: float = 60.0, clients: int = 2000) -> None:
        self.n, self.seconds, self.clients = n, seconds, clients
        self.seen: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, client: str, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        q = self.seen.setdefault(client, deque())
        self.seen.move_to_end(client)
        while len(self.seen) > self.clients:
            self.seen.popitem(last=False)
        while q and t - q[0] > self.seconds:
            q.popleft()
        if len(q) >= self.n:
            return False
        q.append(t)
        return True


def photo(raw: bytes) -> dict[str, Any]:
    """Find the edge in an uploaded photo, judge it and measure it in pixels."""
    if len(raw) > MAX_PHOTO:
        raise UploadError("photo is larger than 12 MB")
    if raw[:3] != b"\xff\xd8\xff" and raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise UploadError("only JPEG and PNG photos are accepted")
    try:
        with Image.open(io.BytesIO(raw)) as head:
            if head.format not in ("JPEG", "PNG"):
                raise UploadError("only JPEG and PNG photos are accepted")
            w, h = head.size
            if w * h > MAX_PIXELS:
                raise UploadError("photo has too many pixels")
            if w < 600 or h < 400:
                raise UploadError("photo is too small to find a cutting edge")
            # converting to plain RGB keeps pixels and drops every metadata block
            rgb = np.asarray(head.convert("RGB"))
    except UploadError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise UploadError("photo could not be read") from exc
    img = rgb[..., ::-1].copy()
    corner = locate.find_corner(img)
    if not corner.found:
        return {"usable": False, "reason": measure.BAD.reason, "width": w, "height": h}
    crop = locate.crop_edge(img, corner)
    q = measure.quality(crop, corner)
    reason = accept.reason(q.sharpness, q.glare, q.strength)
    return {
        "usable": not reason,
        "reason": reason,
        "width": w,
        "height": h,
        "corner": [round(corner.x), round(corner.y)],
        "sharpness": round(q.sharpness, 1),
        "pixels": {k: round(float(v), 2) for k, v in measure.measure(crop, corner).__dict__.items()},
        "note": "Pixels of the photo, not micrometers: the image scale is not verified.",
    }


def recording(raw: bytes) -> dict[str, Any]:
    """Check an uploaded recording against the contract and report its health."""
    if len(raw) > MAX_CSV:
        raise UploadError("recording is larger than 16 MB")
    if b"\x00" in raw[:4096] or raw[:2] in (b"PK", b"\x1f\x8b", b"MZ"):
        raise UploadError("only plain CSV text is accepted")
    first = raw[: MAX_LINE + 1].split(b"\n", 1)[0]
    if len(first) > MAX_LINE:
        raise UploadError("a line is too long")
    if first.count(b",") != 5:
        raise UploadError("expected six columns: acceleration, sound, three forces, time")
    for cell in first.split(b",")[:5]:
        try:
            float(cell)
        except ValueError:
            raise UploadError("the first five columns must be numbers, without a header") from None
    try:
        x, dt = process.parse_signal(raw)
    except Exception as exc:  # the parser raises several unrelated types for bad text
        raise UploadError("recording does not meet the contract") from exc
    arr = x.to_numpy()
    region = sf.cutting_region(arr)
    health = sf.true_health(arr, region, process.channel_health(arr))
    return {
        "rows": len(arr),
        "spacing_us": round(dt, 2),
        "cutting": [region.start, region.stop] if region.clear else None,
        "channels": health,
        "usable": region.clear and sum(v == "ok" for v in health.values()) >= 2,
    }


def safe_cell(value: object) -> str:
    """Spreadsheets run cells that start like a formula. Put an apostrophe in front."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t") else text
