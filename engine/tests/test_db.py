from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from secondlook.db import load
from secondlook.db.models import Base

URL = os.environ.get("SECONDLOOK_TEST_DB")
pytestmark = [pytest.mark.container, pytest.mark.skipif(not URL, reason="SECONDLOOK_TEST_DB is not set")]
NOW = datetime(2023, 1, 1, 8)
SHA = "a" * 64
TOOL = {"id": 1, "machine_id": 1, "number": 1, "material": "CK45", "teeth": 1}


def bundle() -> dict:
    return {
        "machine": [{"id": 1, "name": "m", "source_doi": "d", "license": "l"}],
        "tool": [TOOL | {"role": "development", "role_reason": "test"}],
        "sensor_file": [{"sha256": SHA, "name": "s", "path": "s", "rows": 10, "dt_us": 611.0, "health": {}}],
        "cut": [{"tool_id": 1, "number": 0, "started_at": NOW, "sensor_sha256": SHA}],
        "image": [
            {"sha256": SHA, "tool_id": 1, "name": "i", "path": "i", "taken_at": NOW, "width": 2, "height": 2}
        ],
        "pair": [{"image_sha256": SHA, "tool_id": 1, "cut_number": 0, "gap_s": 5.0, "reason": "r"}],
        "wear_label": [{"image_sha256": SHA, "wear_um": 30.0, "source": "expert"}],
        "quarantine": [{"source": "x", "name": "y", "reason": "z"}],
    }


@pytest.fixture(scope="module")
def cfg():
    c = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    c.set_main_option("sqlalchemy.url", URL or "")
    return c


@pytest.fixture
def conn(cfg):
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(URL or "")
    with engine.connect() as c:
        yield c
        c.rollback()
    engine.dispose()


def add_model(conn):
    conn.execute(
        text("insert into model_version (sha256, status, checks) values (:s, 'live', '{}')"), {"s": SHA}
    )


def test_migrations_match_the_models(conn):
    diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    # The migration-only indexes are the one allowed difference.
    assert {d[0] for d in diff} <= {"remove_index"}


def test_loading_twice_changes_nothing(conn):
    assert set(load.load(conn, bundle()).values()) == {1}
    assert set(load.load(conn, bundle()).values()) == {0}


@pytest.mark.parametrize(
    "sql",
    [
        "insert into wear_label (image_sha256, wear_um, source) values (:s, -1, 'person')",
        "insert into pair (image_sha256, tool_id, cut_number, gap_s, reason) values ('b', 1, 99, 1, 'x')",
        "insert into review (request_id, tool_id, cut_number, note) values ('r', 1, 0, 'says nothing')",
        "insert into decision (request_id, tool_id, cut_number, action, sentence, costs) "
        "values ('r', 1, 0, 'SAFE', 's', '{}')",
        "insert into tool (id, machine_id, number, material, teeth, role, role_reason) "
        "values (2, 1, 1, 'x', 1, 'final', 'duplicate number')",
    ],
)
def test_constraints_refuse_impossible_rows(conn, sql):
    load.load(conn, bundle())
    with pytest.raises(IntegrityError):
        conn.execute(text(sql), {"s": SHA} if ":s" in sql else {})


def test_a_prediction_cannot_use_a_future_photo(conn):
    load.load(conn, bundle())
    add_model(conn)
    sql = (
        "insert into prediction (model_sha256, tool_id, cut_number, photo_cut, wear, low, high, p_worn) "
        "values (:s, 1, 0, 1, 10, 5, 20, 0.1)"
    )
    with pytest.raises(IntegrityError, match="no_future_photo"):
        conn.execute(text(sql), {"s": SHA})


def test_app_role_can_add_reviews_but_not_change_or_delete(conn):
    load.load(conn, bundle())
    conn.execute(text("set local role secondlook_app"))
    conn.execute(
        text(
            "insert into review (request_id, tool_id, cut_number, verdict, note) "
            "values ('r', 1, 0, 'right', '')"
        )
    )
    for sql in ("delete from review", "update wear_label set wear_um = 0", "drop table tool"):
        nested = conn.begin_nested()
        with pytest.raises(ProgrammingError):
            conn.execute(text(sql))
        nested.rollback()


def test_unknown_table_is_refused(conn):
    with pytest.raises(ValueError, match="unknown tables"):
        load.load(conn, {"review; drop table tool": [{}]})


def test_story_index_is_used(conn):
    load.load(conn, bundle())
    add_model(conn)
    conn.execute(
        text("insert into cut (tool_id, number, started_at) select 1, g, now() from generate_series(1,200) g")
    )
    conn.execute(
        text(
            "insert into prediction (model_sha256, tool_id, cut_number, photo_cut, wear, low, high, p_worn) "
            "select :s, 1, c, p, 10, 5, 20, 0.1 from generate_series(0,200) c, generate_series(0,c) p"
        ),
        {"s": SHA},
    )
    conn.execute(text("analyze prediction"))
    q = "select * from prediction where tool_id = 1 and cut_number = 150 and photo_cut = 140"
    plan = "\n".join(r[0] for r in conn.execute(text("explain " + q)))
    assert "ix_prediction_story" in plan
