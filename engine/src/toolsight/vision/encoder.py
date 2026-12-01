"""A small frozen image encoder. It is never trained here, so it cannot learn a tool.

Weights come from torchvision's own ImageNet release, are checked by SHA-256 and converted once to
safetensors. At run time only the safetensors file is read: no pickle is ever loaded from a path a
user can write to.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np
import torch
from safetensors.torch import load_file, save_file
from torchvision.models import resnet18

WEIGHTS_URL = "https://download.pytorch.org/models/resnet18-f37072fd.pth"
WEIGHTS_SHA256_PREFIX = "f37072fd"  # torchvision publishes the digest prefix in the file name
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
SIZE = (448, 320)  # width, height fed to the network


def prepare_weights(folder: Path) -> Path:
    """Download once, verify, convert to safetensors."""
    out = folder / "resnet18.safetensors"
    if out.exists():
        return out
    folder.mkdir(parents=True, exist_ok=True)
    import io

    import httpx

    raw = httpx.get(WEIGHTS_URL, follow_redirects=True, timeout=300).raise_for_status().content
    if not hashlib.sha256(raw).hexdigest().startswith(WEIGHTS_SHA256_PREFIX):
        raise ValueError("encoder weights do not match their published digest")
    state = torch.load(io.BytesIO(raw), weights_only=True, map_location="cpu")
    save_file({k: v.contiguous() for k, v in state.items()}, str(out))
    return out


class Encoder:
    """Pooled features of the last two stages, over three vertical thirds of the edge crop.

    The thirds keep where along the edge something happened, without a set-specific crop.
    """

    dim = (256 + 512) * 3

    def __init__(self, weights: Path) -> None:
        self.net = resnet18()
        self.net.load_state_dict(load_file(str(weights)))
        self.net.eval().requires_grad_(False)

    @staticmethod
    def tensor(crop_bgr: np.ndarray) -> torch.Tensor:
        rgb = cv2.cvtColor(cv2.resize(crop_bgr, SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        x = (rgb.astype(np.float32) / 255 - MEAN) / STD
        return torch.from_numpy(x.transpose(2, 0, 1))

    @torch.inference_mode()
    def stages(self, batch: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        n = self.net
        x = n.maxpool(n.relu(n.bn1(n.conv1(batch))))
        c3 = n.layer3(n.layer2(n.layer1(x)))
        return c3, n.layer4(c3)

    def encode(self, crops: list[np.ndarray], batch: int = 16) -> np.ndarray:
        rows = []
        for i in range(0, len(crops), batch):
            c3, c4 = self.stages(torch.stack([self.tensor(c) for c in crops[i : i + batch]]))
            parts = []
            for c in (c3, c4):
                w = c.shape[-1] // 3
                parts += [c[..., j * w : (j + 1) * w].mean(dim=(2, 3)) for j in range(3)]
            rows.append(torch.cat(parts, dim=1).numpy())
        return np.concatenate(rows) if rows else np.zeros((0, self.dim), np.float32)
