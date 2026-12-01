from __future__ import annotations

import json

import numpy as np
import pytest

from secondlook import report
from secondlook.cli import clean
from secondlook.paths import REPO

FILES = sorted((REPO / "results").glob("*.json")) + sorted((REPO / "web" / "public" / "data").rglob("*.json"))


def refuse(token: str):
    raise AssertionError(f"{token} is not JSON")


@pytest.mark.parametrize("path", FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_result_file_is_strict_json(path):
    json.loads(path.read_text(encoding="utf-8"), parse_constant=refuse)


def test_missing_numbers_become_null():
    out = clean({"a": float("nan"), "b": [np.float64("inf"), np.int64(3)], 5: (1.5,)})
    assert out == {"a": None, "b": [None, 3], "5": [1.5]}


def test_the_results_page_is_up_to_date():
    written = (REPO / "docs" / "RESULTS.md").read_text(encoding="utf-8")
    assert written == report.build()


def test_exported_results_match_the_results():
    for f in (REPO / "results").glob("*.json"):
        copy = REPO / "web" / "public" / "data" / "results" / f.name
        assert copy.read_text(encoding="utf-8") == f.read_text(encoding="utf-8"), f.name


def test_the_final_tools_were_opened_after_the_split_was_frozen():
    final = report.get("final")
    dev = report.get("development")
    assert final
    assert dev
    assert final["split"] == dev["split"] == final["frozen"]["split"]
    assert not set(final["tools"]) & set(dev["tools"])
