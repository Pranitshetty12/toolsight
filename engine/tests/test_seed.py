from __future__ import annotations

import json
import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from secondlook import api, explain, policy
from secondlook.db import seed

URL = os.environ.get("SECONDLOOK_TEST_DB")
TOOLS = sorted(int(p.stem.split("_")[1]) for p in api.DATA.glob("tool_*.json"))


def test_bundle_is_consistent():
    b = seed.bundle(TOOLS[:2])
    cuts = {(c["tool_id"], c["number"]) for c in b["cut"]}
    shas = [i["sha256"] for i in b["image"]]
    assert len(shas) == len(set(shas))
    assert all((p["tool_id"], p["cut_number"]) in cuts for p in b["pair"])
    assert all(p["gap_s"] > 0 for p in b["pair"])
    assert {w["image_sha256"] for w in b["wear_label"]} <= set(shas)


@pytest.mark.parametrize("bad", ["short", "has'quote-aaaa", "semi;colon-aaa", "a" * 65])
def test_password_that_could_break_out_is_refused(bad):
    with pytest.raises(ValueError, match="app password"):
        seed.login(None, bad)  # type: ignore[arg-type]


def test_every_story_rebuilds_its_decision_table():
    for t in TOOLS:
        s = api.get_story(t)
        table = explain.table(s)
        for r in s["replays"][:6]:
            got = policy.replay(
                table, s["cross"], policy.Costs(**r["costs"]), r["look"], r["look"], caution=r["caution"]
            )
            assert [list(v) for v in got.log] == r["log"]


@pytest.mark.container
@pytest.mark.skipif(not URL, reason="SECONDLOOK_TEST_DB is not set")
def test_seeding_twice_adds_nothing():
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", URL or "")
    command.downgrade(cfg, "base")
    first = seed.run(URL or "", "local-test-pass")["rows added"]
    again = seed.run(URL or "", "local-test-pass")["rows added"]
    assert first["cut"] > 400
    assert first["prediction"] > 800
    assert set(again.values()) == {0}
    with create_engine(URL or "").connect() as c:
        crossed = c.execute(text("select count(*) from prediction where photo_cut > cut_number")).scalar()
        assert crossed == 0
        assert json.dumps(first)
