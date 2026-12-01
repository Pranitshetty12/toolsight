from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from secondlook import api, uploads

URL = os.environ.get("SECONDLOOK_TEST_DB")
TOOLS = sorted(int(p.stem.split("_")[1]) for p in api.DATA.glob("tool_*.json"))


@pytest.fixture
def client():
    return TestClient(api.create_app(limit=uploads.RateLimit(n=1000)))


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["tools"] == len(TOOLS)


def test_every_answer_has_security_headers(client):
    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in h["content-security-policy"]


def test_explain_answers_the_five_questions(client):
    tool = TOOLS[0]
    r = client.get(f"/api/tools/{tool}/explain", params={"cut": 10}).json()
    assert {"now", "next", "look", "why", "action", "prices"} <= set(r)
    assert r["action"] in ("KEEP CUTTING", "TAKE A PHOTO", "CHANGE TOOL", "CAN'T TELL")


def test_explain_refuses_a_photo_from_the_future(client):
    s = api.get_story(TOOLS[0])
    p = s["states"]["photos"][5]
    r = client.get(f"/api/tools/{TOOLS[0]}/explain", params={"cut": p - 1, "photo_cut": p})
    assert r.status_code == 422


def test_replay_matches_the_recorded_run(client):
    for tool in TOOLS[:2]:
        s = api.get_story(tool)
        want = next(
            r for r in s["replays"]
            if r["look"] == "policy" and r["caution"] == s["caution"] and r["costs"]["photo"] == 1.0
            and r["costs"]["worn_cut"] == 4.0 and r["costs"]["early_cut"] == 0.5
        )  # fmt: skip
        got = client.post("/api/replay", json={"tool": tool}).json()
        assert got["log"] == want["log"]
        assert got["cost"] == pytest.approx(want["cost"], abs=1e-3)


@pytest.mark.parametrize(
    "body",
    [
        {"tool": 0},
        {"tool": 2, "look": "peek"},
        {"tool": 2, "costs": {"photo": -1}},
        {"tool": 2, "costs": {"photo": 1e9}},
        {"tool": 2, "surprise": 1},
    ],
)
def test_bad_fields_are_refused(client, body):
    assert client.post("/api/replay", json=body).status_code == 422


def test_unknown_tool_is_404(client):
    assert client.get("/api/tools/998/explain", params={"cut": 1}).status_code == 404


def test_reviews_without_a_database_say_so(client):
    r = client.post("/api/reviews", json={"request_id": "abcdefgh", "tool": 2, "cut": 3, "verdict": "right"})
    assert r.status_code == 503


def test_review_must_say_something(client):
    r = client.post("/api/reviews", json={"request_id": "abcdefgh", "tool": 2, "cut": 3})
    assert r.status_code == 422


@pytest.mark.container
@pytest.mark.skipif(not URL, reason="SECONDLOOK_TEST_DB is not set")
class TestWithDatabase:
    @pytest.fixture
    def client(self):
        from alembic import command
        from alembic.config import Config

        from secondlook.db import load
        from tests.test_db import bundle

        cfg = Config("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", URL or "")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        owner = create_engine(URL or "")
        with owner.begin() as c:
            load.load(c, bundle())
            c.execute(text("drop role if exists sl_test_login"))
            c.execute(text("create role sl_test_login login password 'x' in role secondlook_app"))
        app_url = owner.url.set(username="sl_test_login", password="x")
        app_engine = create_engine(app_url)
        yield TestClient(api.create_app(app_engine, uploads.RateLimit(n=1000)))
        app_engine.dispose()
        owner.dispose()

    def body(self, **kw):
        return {"request_id": "abcdefgh-1", "tool": 1, "cut": 0, "verdict": "wrong"} | kw

    def test_a_review_is_stored_once(self, client):
        assert client.post("/api/reviews", json=self.body()).status_code == 201
        assert client.post("/api/reviews", json=self.body()).status_code == 409
        assert client.post("/api/reviews", json=self.body(request_id="abcdefgh-2")).status_code == 201

    def test_review_of_a_cut_that_does_not_exist(self, client):
        assert client.post("/api/reviews", json=self.body(cut=77)).status_code == 422
        assert client.post("/api/reviews", json=self.body(tool=9)).status_code == 404

    def test_injection_is_stored_as_text(self, client):
        evil = "x'); drop table review; --"
        assert client.post("/api/reviews", json=self.body(note=evil)).status_code == 201
        assert evil in client.get("/api/reviews.csv").text

    def test_csv_cannot_run_a_formula(self, client):
        client.post("/api/reviews", json=self.body(note='=HYPERLINK("http://evil")'))
        line = client.get("/api/reviews.csv").text.splitlines()[1]
        assert "'=HYPERLINK" in line
