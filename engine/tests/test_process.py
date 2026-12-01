from __future__ import annotations

import io
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest

from secondlook.ingest import process


def signal_csv(n: int = 3000, frozen: int | None = None, seed: int = 0) -> bytes:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 5)).round(3)
    if frozen is not None:
        x[:, frozen] = 1.0
    t = pd.date_range("2023-01-01", periods=n, freq="611us").strftime("%Y-%m-%d %H:%M:%S.%f")
    return pd.DataFrame(x).assign(t=t).to_csv(index=False, header=False).encode()


def jpg() -> bytes:
    img = np.random.default_rng(0).integers(0, 255, (80, 120, 3), dtype=np.uint8)
    return cv2.imencode(".jpg", img)[1].tobytes()


def archive(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def test_signal_spacing_comes_from_the_file():
    x, dt = process.parse_signal(signal_csv())
    assert x.shape == (3000, 5)
    assert dt == pytest.approx(611)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (signal_csv(50), "too short"),
        (b"a,b,c\n" * 3000, ""),
        (signal_csv().replace(b"2023-01-01 00:00:00.000000", b"2030-01-01 00:00:00.000000", 1), "forward"),
    ],
)
def test_broken_signals_are_refused(raw, message):
    with pytest.raises(Exception, match=message):
        process.parse_signal(raw)


def test_frozen_channel_is_named():
    x, _ = process.parse_signal(signal_csv(frozen=3))
    assert process.channel_health(x.to_numpy())["fy"] == "frozen"


def test_set_is_processed_once_and_bad_files_go_to_quarantine(tmp_path):
    z = archive(
        tmp_path / "Set9.zip",
        {
            "Set9/sensordata/a.csv": signal_csv(seed=1),
            "Set9/sensordata/b.csv": signal_csv(seed=1),
            "Set9/sensordata/short.csv": signal_csv(10),
            "Set9/images/a.jpg": jpg(),
            "Set9/images/fake.jpg": b"MZ not a photo",
            "../evil/images/x.jpg": jpg(),
        },
    )
    first = process.process_set(9, z, tmp_path / "out")
    assert len(first["signals"]) == 1
    assert len(first["photos"]) == 1
    reasons = {q["name"]: q["reason"] for q in first["quarantine"]}
    assert reasons["b.csv"].startswith("same bytes as")
    assert reasons["short.csv"].startswith("too short")
    assert reasons["fake.jpg"] == "not a JPEG"
    assert not (tmp_path / "evil").exists()
    z.unlink()
    assert process.process_set(9, z, tmp_path / "out") == first


def test_stored_photo_has_no_metadata(tmp_path):
    from PIL import Image

    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "secret serial"
    Image.new("RGB", (64, 64), "gray").save(buf, "JPEG", exif=exif)
    z = archive(tmp_path / "Set8.zip", {"Set8/images/a.jpg": buf.getvalue()})
    out = process.process_set(8, z, tmp_path / "out")
    stored = tmp_path / "out" / "set08" / "photos" / out["photos"][0]["path"]
    assert not Image.open(stored).getexif()
    assert b"secret" not in stored.read_bytes()
