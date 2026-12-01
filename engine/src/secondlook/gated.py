"""A small gated network: it may only blend the sources, so its weights say who moved the answer.

estimate = sum of gate_k * source_k + a small correction, where the sources are the sensor estimate,
the photo estimate and the photo moved on by the sensors. A missing source gets a gate of zero.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import torch
from torch import nn

from secondlook.models import FUSE_COLS, Lab, State, Tools, tool_weights

SOURCES = ["sensor", "photo", "anchored"]
EPOCHS = 250


class Gated(nn.Module):
    def __init__(self, n: int) -> None:
        super().__init__()
        self.body = nn.Sequential(nn.Linear(n, 16), nn.Tanh())
        self.gate = nn.Linear(16, len(SOURCES))
        self.fix = nn.Linear(16, 1)

    def forward(
        self, x: torch.Tensor, src: torch.Tensor, there: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor]:
        h = self.body(x)
        logits = self.gate(h).masked_fill(there < 0.5, -1e9)
        g = torch.softmax(logits, dim=1)
        return (g * src).sum(dim=1) + 25.0 * torch.tanh(self.fix(h)).squeeze(1), g


def _inputs(x: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    raw = x[FUSE_COLS].to_numpy(float).copy()
    raw[:, FUSE_COLS.index("age")] = np.minimum(raw[:, FUSE_COLS.index("age")], 40)
    src = x[SOURCES].to_numpy(float)
    there = np.isfinite(src).astype(float)
    none = there.sum(axis=1) == 0
    there[none, 0] = 1.0  # nothing known: fall back to a constant through the correction
    return raw, np.nan_to_num(src, nan=100.0), there


class GatedFusion:
    def __init__(self, lab: Lab, tools: Tools) -> None:
        x, y, g = lab.stacked(tools)
        raw, src, there = _inputs(x)
        self.mean, self.std = np.nanmean(raw, axis=0), np.nanstd(raw, axis=0) + 1e-6
        torch.manual_seed(lab.seed)
        self.net = Gated(raw.shape[1])
        opt = torch.optim.AdamW(self.net.parameters(), lr=0.01, weight_decay=0.01)
        t = [torch.tensor(v, dtype=torch.float32) for v in (self._z(raw), src, there, y, tool_weights(g))]
        for _ in range(EPOCHS):
            opt.zero_grad()
            p, _ = self.net(t[0], t[1], t[2])
            loss = (nn.functional.huber_loss(p, t[3], delta=40.0, reduction="none") * t[4]).mean()
            loss.backward()
            opt.step()
        self.net.eval()

    def _z(self, raw: np.ndarray) -> np.ndarray:
        return np.clip(np.nan_to_num((raw - self.mean) / self.std), -4, 4)

    @torch.inference_mode()
    def predict(self, st: State) -> tuple[np.ndarray, np.ndarray]:
        """(estimate, share of each source)."""
        raw, src, there = _inputs(st.x)
        p, g = self.net(*[torch.tensor(v, dtype=torch.float32) for v in (self._z(raw), src, there)])
        return np.clip(p.numpy(), 0, None), g.numpy()


def gated(lab: Lab, tools: Tools) -> GatedFusion:
    model: GatedFusion = lab._memoized("gated", tools, lambda: GatedFusion(lab, tools))
    return model
