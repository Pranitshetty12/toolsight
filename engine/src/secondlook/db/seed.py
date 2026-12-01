"""Fill a fresh database from the sample that ships with the repository."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import pandas as pd
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from secondlook import explain, frame
from secondlook.db import load
from secondlook.ingest.labels import read_sets
from secondlook.paths import REPO
from secondlook.splits import draw

PHOTO_SIZE = (5496, 3672)  # every MATWI photo; checked while processing
SETS = REPO / "data" / "features" / "sets.csv"
EXPORTED = "exported" + "0" * 56  # marks estimates that came from exported story files


def bundle(tools: list[int]) -> dict[str, list[dict[str, Any]]]:
    """Rows for every table. Hashes are the first 20 hex digits kept in the packed features."""
    sets, split = read_sets(SETS).set_index("tool"), draw(read_sets(SETS))
    machine = {
        "id": 1,
        "name": "MATWI mill, KU Leuven",
        "source_doi": "10.48804/GK6LHH",
        "license": "CC BY-SA 4.0",
    }
    out: dict[str, list[dict[str, Any]]] = {"machine": [machine]}
    out |= {k: [] for k in ("tool", "cut", "image", "pair", "wear_label")}
    for t in tools:
        s = sets.loc[t]
        role = "development" if t in split.development else "final" if t in split.final else "excluded"
        row: dict[str, Any] = {"id": t, "machine_id": 1, "number": t, "role": role}
        row |= {"material": str(s["material"]), "teeth": int(s["teeth"])}
        row |= {k: None if pd.isna(s[k]) else float(s[k]) for k in ("vc", "rpm", "fz", "ap")}
        row["role_reason"] = split.excluded.get(t, "metadata rule in splits.py")
        out["tool"].append(row)
        for r in frame.load_one(t).itertuples():
            out["cut"].append({"tool_id": t, "number": int(r.cut), "started_at": r.sensor_time})
            if not isinstance(r.image, str) or not isinstance(r.crop, str):
                continue
            sha = Path(r.crop).stem
            image: dict[str, Any] = {"sha256": sha, "tool_id": t, "name": r.image, "path": r.crop}
            image |= {"taken_at": r.image_time, "width": PHOTO_SIZE[0], "height": PHOTO_SIZE[1]}
            image |= {
                "usable": bool(r.photo_ok),
                "reject_reason": None if r.photo_ok else str(r.photo_reason),
            }
            out["image"].append(image)
            gap = (r.image_time - r.sensor_time).total_seconds()
            pair: dict[str, Any] = {"image_sha256": sha, "tool_id": t, "cut_number": int(r.cut), "gap_s": gap}
            out["pair"].append(pair | {"reason": "latest recording started before the photo"})
            if pd.notna(r.wear):
                kind = r.wear_type if isinstance(r.wear_type, str) else None
                label = {"image_sha256": sha, "wear_um": float(r.wear), "wear_type": kind}
                out["wear_label"].append(label | {"source": "expert"})
    return out


def predictions(conn: Connection, story: dict[str, Any], model: str) -> int:
    """Estimates of one tool: with no photo, and with the photo of the same cut."""
    t = explain.table(story)
    if conn.execute(text("select 1 from prediction where tool_id = :t limit 1"), {"t": t.tool}).first():
        return 0
    rows = []
    for i in range(len(t.cut)):
        if t.photo_cut[i] not in (-1, t.cut[i]):
            continue
        row: dict[str, Any] = {"model_sha256": model, "tool_id": t.tool, "cut_number": int(t.cut[i])}
        row["photo_cut"] = None if t.photo_cut[i] < 0 else int(t.photo_cut[i])
        row |= {"wear": float(t.pred[i]), "p_worn": float(t.p_now[i])}
        row |= {"low": float(min(t.low[i], t.pred[i])), "high": float(max(t.high[i], t.pred[i]))}
        rows.append(row)
    conn.execute(load.table("prediction").insert(), rows)
    return len(rows)


def login(conn: Connection, password: str) -> None:
    """A login that may only do what the app role may do."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", password):
        raise ValueError("the app password may hold letters, digits, - and _, 8 to 64 of them")
    conn.execute(
        text(
            "do $$ begin if not exists (select from pg_roles where rolname = 'secondlook_login') "
            "then create role secondlook_login login in role secondlook_app; end if; end $$"
        )
    )
    # a password cannot be a bound parameter; the pattern above leaves nothing to escape
    conn.execute(text(f"alter role secondlook_login password '{password}'"))


def run(url: str, app_password: str | None) -> dict[str, Any]:
    cfg = Config(str(REPO / "engine" / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    data = Path(os.environ.get("SECONDLOOK_WEB_DATA", REPO / "web" / "public" / "data"))
    files = sorted(data.glob("tool_*.json"))
    live = (
        "insert into model_version (sha256, status, checks) values (:m, 'live', '{}') on conflict do nothing"
    )
    with create_engine(url).begin() as c:
        counts = load.load(c, bundle([int(f.stem.split("_")[1]) for f in files]))
        c.execute(text(live), {"m": EXPORTED})
        counts["prediction"] = sum(
            predictions(c, json.loads(f.read_text(encoding="utf-8")), EXPORTED) for f in files
        )
        if app_password:
            login(c, app_password)
    return {"rows added": counts}
