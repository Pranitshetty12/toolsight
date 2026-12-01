"""Idempotent loads: running one twice changes nothing."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import Connection, Table
from sqlalchemy.dialects.postgresql import insert

from secondlook.db.models import Base

BATCH = 500
ORDER = ["machine", "tool", "sensor_file", "cut", "image", "pair", "wear_label", "quarantine"]


def table(name: str) -> Table:
    return Base.metadata.tables[name]


def put(conn: Connection, name: str, rows: Sequence[dict[str, Any]]) -> int:
    """Insert rows that are not there yet. Returns how many were new."""
    new = 0
    for i in range(0, len(rows), BATCH):
        stmt = insert(table(name)).values(list(rows[i : i + BATCH])).on_conflict_do_nothing()
        new += len(conn.execute(stmt.returning(*table(name).primary_key.columns)).fetchall())
    return new


def load(conn: Connection, bundle: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Load a bundle of rows in foreign-key order. Unknown table names are an error."""
    unknown = set(bundle) - set(ORDER)
    if unknown:
        raise ValueError(f"unknown tables {sorted(unknown)}")
    return {name: put(conn, name, bundle[name]) for name in ORDER if bundle.get(name)}


def quarantine(conn: Connection, source: str, items: Iterable[tuple[str, str]]) -> int:
    rows = [{"source": source, "name": n[:160], "reason": r[:240]} for n, r in items]
    return put(conn, "quarantine", rows) if rows else 0
