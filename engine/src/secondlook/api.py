"""The HTTP API and the server for the web app. Decision support only: nothing here reaches a machine."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from secondlook import explain, policy, uploads
from secondlook.monitor import Latency
from secondlook.paths import REPO

DATA = Path(os.environ.get("SECONDLOOK_WEB_DATA", REPO / "web" / "public" / "data"))
DIST = Path(os.environ.get("SECONDLOOK_WEB_DIST", REPO / "web" / "dist"))
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'sha256-{theme}'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def inline_script_hash(dist: Path) -> str:
    """The page has one small inline script (theme before paint); allow exactly that one."""
    import base64
    import hashlib

    page = dist / "index.html"
    if not page.exists():
        return ""
    found = re.search(r"<script>(.*?)</script>", page.read_text(encoding="utf-8"), re.DOTALL)
    return base64.b64encode(hashlib.sha256((found.group(1) if found else "").encode()).digest()).decode()


class Costs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    photo: float = Field(default=1.0, ge=0, le=1000, allow_inf_nan=False)
    worn_cut: float = Field(default=4.0, ge=0, le=1000, allow_inf_nan=False)
    early_cut: float = Field(default=0.5, ge=0, le=1000, allow_inf_nan=False)

    def to(self) -> policy.Costs:
        return policy.Costs(self.photo, self.worn_cut, self.early_cut)


class ReplayIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: int = Field(ge=1, le=999)
    costs: Costs = Field(default_factory=Costs)
    look: str = Field("policy", pattern="^(policy|never|always|every)$")


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")
    tool: int = Field(ge=1, le=999)
    cut: int = Field(ge=0, le=5000)
    verdict: str | None = Field(None, pattern="^(right|wrong)$")
    wear_um: float | None = Field(None, ge=0, lt=5000, allow_inf_nan=False)
    note: str = Field("", max_length=500)


def story_path(tool: int) -> Path:
    return DATA / f"tool_{int(tool):02d}.json"


def get_story(tool: int) -> dict[str, Any]:
    p = story_path(tool)
    if not p.exists():
        raise HTTPException(404, f"there is no tool {tool}")
    return dict(json.loads(p.read_text(encoding="utf-8")))


def create_app(engine: Engine | None = None, limit: uploads.RateLimit | None = None) -> FastAPI:
    app = FastAPI(title="Second Look", docs_url=None, redoc_url=None, openapi_url="/api/openapi.json")
    latency = Latency()
    limiter = limit or uploads.RateLimit()
    if engine is None and os.environ.get("SECONDLOOK_DB"):
        engine = create_engine(os.environ["SECONDLOOK_DB"], pool_pre_ping=True, pool_size=4)
    headers = {k: v.replace("{theme}", inline_script_hash(DIST)) for k, v in HEADERS.items()}

    @app.middleware("http")
    async def watch(request: Request, call: Callable[[Request], Awaitable[Response]]) -> Response:
        t = time.perf_counter()
        size = request.headers.get("content-length", "0")
        if not size.isdigit() or int(size) > uploads.MAX_CSV + 10_000:
            return JSONResponse({"detail": "request is too large"}, 413)
        response = await call(request)
        for k, v in headers.items():
            response.headers[k] = v
        if request.url.path.startswith("/api/"):
            latency.add((time.perf_counter() - t) * 1000)
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        where = [{"field": ".".join(map(str, e["loc"][1:])), "problem": e["msg"]} for e in exc.errors()]
        return JSONResponse({"detail": where}, 422)

    @app.exception_handler(SQLAlchemyError)
    async def database(_: Request, __: SQLAlchemyError) -> JSONResponse:
        return JSONResponse({"detail": "the database did not answer"}, 503)

    def throttle(request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        if not limiter.allow(client):
            raise HTTPException(429, "too many requests, wait a minute")

    def db() -> Engine:
        if engine is None:
            raise HTTPException(503, "no database is configured, reviews cannot be stored")
        return engine

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        ok = None
        if engine is not None:
            with engine.connect() as c:
                ok = c.execute(text("select 1")).scalar() == 1
        return {"ok": True, "database": ok, "tools": len(list(DATA.glob("tool_*.json")))}

    @app.get("/api/tools/{tool}/explain")
    def explain_tool(
        tool: int,
        cut: Annotated[int, Query(ge=0, le=5000)],
        photo_cut: Annotated[int, Query(ge=-1, le=5000)] = -1,
        photo: Annotated[float, Query(ge=0, le=1000)] = 1.0,
        worn_cut: Annotated[float, Query(ge=0, le=1000)] = 4.0,
        early_cut: Annotated[float, Query(ge=0, le=1000)] = 0.5,
    ) -> dict[str, Any]:
        try:
            return explain.explain(get_story(tool), cut, photo_cut, policy.Costs(photo, worn_cut, early_cut))
        except (KeyError, ValueError) as exc:
            raise HTTPException(422, str(exc).strip("'")) from None

    @app.post("/api/replay")
    def replay(body: ReplayIn) -> dict[str, Any]:
        s = get_story(body.tool)
        t = explain.table(s)
        o = policy.replay(t, s["cross"], body.costs.to(), body.look, body.look, caution=s["caution"])
        return {**o.__dict__, "log": [list(v) for v in o.log]}

    @app.post("/api/photo")
    async def photo(request: Request, file: Annotated[UploadFile, File()]) -> dict[str, Any]:
        throttle(request)
        raw = await file.read(uploads.MAX_PHOTO + 1)
        try:
            return uploads.photo(raw)
        except uploads.UploadError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post("/api/recording")
    async def recording(request: Request, file: Annotated[UploadFile, File()]) -> dict[str, Any]:
        throttle(request)
        raw = await file.read(uploads.MAX_CSV + 1)
        try:
            return uploads.recording(raw)
        except uploads.UploadError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post("/api/reviews", status_code=201)
    def review(request: Request, body: ReviewIn) -> dict[str, Any]:
        throttle(request)
        if body.verdict is None and body.wear_um is None:
            raise HTTPException(422, "say whether the alert was right, or give the wear you measured")
        sql = text(
            "insert into review (request_id, tool_id, cut_number, verdict, wear_um, note) "
            "select :request_id, t.id, :cut, :verdict, :wear_um, :note from tool t where t.number = :tool "
            "returning id"
        )
        try:
            with db().begin() as c:
                row = c.execute(sql, body.model_dump()).first()
        except IntegrityError as exc:
            if "request_id" in str(exc.orig):
                raise HTTPException(409, "this review was already recorded") from None
            raise HTTPException(422, f"tool {body.tool} has no cut {body.cut}") from None
        if row is None:
            raise HTTPException(404, f"there is no tool {body.tool}")
        return {"id": row[0]}

    @app.get("/api/reviews.csv")
    def reviews() -> PlainTextResponse:
        sql = (
            "select t.number, r.cut_number, r.verdict, r.wear_um, r.note, r.created_at from review r "
            "join tool t on t.id = r.tool_id order by r.id"
        )
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["tool", "cut", "verdict", "wear_um", "note", "recorded_at"])
        with db().connect() as c:
            for row in c.execute(text(sql)):
                w.writerow([uploads.safe_cell(v) for v in row])
        return PlainTextResponse(out.getvalue(), media_type="text/csv")

    @app.get("/api/monitor")
    def monitor() -> dict[str, Any]:
        p = DATA / "results" / "monitor.json"
        saved = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        return {"latency": latency.summary(), "data": saved}

    if DIST.exists():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
    return app


app = create_app()
