"""Where things live. Override the data root with SECONDLOOK_DATA."""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("SECONDLOOK_DATA", REPO / "data"))
RAW = DATA / "raw"
ZIPS = DATA / "zips"
PROCESSED = DATA / "processed"
SOURCES = REPO / "data" / "sources"
