from __future__ import annotations

import json

import pytest

from secondlook import api, cli

TOOL = min(int(p.stem.split("_")[1]) for p in api.DATA.glob("tool_*.json"))


def out(capsys):
    return json.loads(capsys.readouterr().out)


def test_explain_prints_json(capsys):
    assert cli.main(["explain", str(TOOL), "10"]) == 0
    assert out(capsys)["action"] in ("KEEP CUTTING", "TAKE A PHOTO", "CHANGE TOOL", "CAN'T TELL")


def test_replay_prints_json(capsys):
    assert cli.main(["replay", str(TOOL), "--look", "never"]) == 0
    assert out(capsys)["photos"] == 0


@pytest.mark.parametrize(
    "argv",
    [
        ["explain", "998", "1"],
        ["explain", str(TOOL), "99999"],
        ["replay", str(TOOL), "--photo-cost", "-4"],
        ["nonsense"],
        ["replay", str(TOOL), "--look", "peek"],
        [],
    ],
)
def test_bad_input_exits_2(argv, capsys):
    assert cli.main(argv) == 2
    assert "Traceback" not in capsys.readouterr().err


def test_rollback_without_history_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "MODELS", tmp_path)
    assert cli.main(["rollback"]) == 2
    assert "no earlier version" in capsys.readouterr().err


def test_predict_without_a_model_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "MODELS", tmp_path)
    assert cli.main(["predict", str(TOOL), "1"]) == 2
    assert "no live model" in capsys.readouterr().err


def test_rollback_is_one_command(tmp_path, monkeypatch, capsys, tools_df):
    from secondlook import registry
    from secondlook.models import Lab

    fast, tools = {"n_estimators": 5, "n_jobs": 2}, frozenset({1, 2, 3, 4})
    shas = [registry.save(Lab(tools_df, seed=s, sensor_params=fast), tools, tmp_path) for s in (0, 1)]
    for sha in shas:
        registry.promote(sha, tmp_path, dict.fromkeys(registry.CHECKS, True))
    monkeypatch.setattr(cli, "MODELS", tmp_path)
    assert cli.main(["rollback"]) == 0
    assert out(capsys)["live"] == shas[0]
