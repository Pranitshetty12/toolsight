"""Where things live. Override the data root with TOOLSIGHT_DATA."""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("TOOLSIGHT_DATA", REPO / "data"))
RAW = DATA / "raw"
ZIPS = DATA / "zips"
PROCESSED = DATA / "processed"
SOURCES = REPO / "data" / "sources"
