"""Log result files to a local MLflow store, so runs can be compared. Nothing leaves this computer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from secondlook.paths import REPO


def flat(prefix: str, obj: Any, out: dict[str, float]) -> dict[str, float]:
    """Numbers only, with MLflow-safe names."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            flat(f"{prefix}/{k}" if prefix else str(k), v, out)
    elif isinstance(obj, bool | int | float) and obj == obj:
        safe = "".join(c if c.isalnum() or c in "_-./ " else "_" for c in prefix)
        out[safe[:240]] = float(obj)
    return out


def log(names: list[str], store: Path = REPO / "mlruns") -> dict[str, int]:
    import os

    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
    import mlflow

    mlflow.set_tracking_uri(store.resolve().as_uri())
    mlflow.set_experiment("second-look")
    done = {}
    for n in names:
        res = json.loads((REPO / "results" / f"{n}.json").read_text(encoding="utf-8"))
        with mlflow.start_run(run_name=n):
            mlflow.set_tags({"features": str(res.get("features", "")), "split": str(res.get("split", ""))})
            part = res.get("wear", {}).get("mae", {}) or res.get("mae", {})
            metrics = flat("mae", part, {}) | flat("policy", res.get("policy", {}).get("policies", {}), {})
            mlflow.log_metrics(metrics)
            done[n] = len(metrics)
    return done
