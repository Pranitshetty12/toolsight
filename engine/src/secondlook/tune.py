"""Would tuning help? Optuna inside the training tools only, at most twelve trials a fold."""

from __future__ import annotations

from typing import Any

import numpy as np
import optuna
import pandas as pd
import xgboost as xgb

from secondlook.gate import mae
from secondlook.models import XGB_SENSOR, Lab, tool_weights
from secondlook.stats import tool_interval

TRIALS = 12


def space(trial: optuna.Trial) -> dict[str, Any]:
    return {
        "n_estimators": trial.suggest_int("n_estimators", 100, 400, step=50),
        "max_depth": trial.suggest_int("max_depth", 2, 5),
        "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.12, log=True),
        "colsample_bytree": trial.suggest_float("colsample_bytree", 0.1, 0.6),
        "min_child_weight": trial.suggest_int("min_child_weight", 2, 24),
    }


def error(lab: Lab, train: list[int], test: int, params: dict[str, Any]) -> float:
    d = lab.labelled(frozenset(train))
    w = tool_weights(d["tool"].to_numpy())
    m = xgb.XGBRegressor(**(XGB_SENSOR | params), random_state=0)
    m.fit(d[lab.s_cols], d["wear"], sample_weight=w)
    f = lab.by[test]
    f = f[f["wear"].notna()]
    return mae(f["wear"].to_numpy(float), m.predict(f[lab.s_cols]))


def run(df: pd.DataFrame, tools: tuple[int, ...]) -> dict[str, Any]:
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    lab = Lab(df)
    rows: list[dict[str, Any]] = []
    for t in tools:
        rest = [x for x in tools if x != t]

        def objective(trial: optuna.Trial, rest: list[int] = rest) -> float:
            p = space(trial)
            return float(np.mean([error(lab, [x for x in rest if x != b], b, p) for b in rest]))

        study = optuna.create_study(sampler=optuna.samplers.TPESampler(seed=0))
        study.optimize(objective, n_trials=TRIALS)
        tuned, plain = error(lab, rest, t, study.best_params), error(lab, rest, t, {})
        rows.append(
            {"tool": t, "default": round(plain, 1), "tuned": round(tuned, 1), "best": study.best_params}
        )
        print(rows[-1], flush=True)
    diff = [round(v, 1) for v in tool_interval(np.array([r["tuned"] - r["default"] for r in rows]))]
    return {"trials per fold": TRIALS, "tuned minus default, µm": diff, "per_tool": rows}
