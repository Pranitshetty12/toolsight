from __future__ import annotations

import io
import struct
import zipfile
import zlib

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

from secondlook import api, uploads
from tests.test_process import signal_csv


@pytest.fixture
def client():
    return TestClient(api.create_app(limit=uploads.RateLimit(n=1000)))


def png_claiming(w: int, h: int) -> bytes:
    """A tiny file whose header promises a huge picture."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    head = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(b"\0" * 10))
        + chunk(b"IEND", b"")
    )


def jpeg(w: int = 900, h: int = 600) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "gray").save(buf, "JPEG")
    return buf.getvalue()


def test_image_bomb_is_refused_before_decoding():
    with pytest.raises(uploads.UploadError, match=r"too many pixels|could not be read"):
        uploads.photo(png_claiming(60000, 60000))


@pytest.mark.parametrize(
    "raw", [b"", b"MZ\x90", b"GIF89a" + b"0" * 100, b"<svg onload=alert(1)>", b"\xff\xd8\xff" + b"junk" * 50]
)
def test_things_that_are_not_photos_are_refused(raw):
    with pytest.raises(uploads.UploadError):
        uploads.photo(raw)


def test_a_zip_renamed_to_csv_is_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bomb.csv", b"0" * 10_000_000)
    with pytest.raises(uploads.UploadError, match="plain CSV"):
        uploads.recording(buf.getvalue())


def test_oversized_uploads_are_refused(client):
    with pytest.raises(uploads.UploadError, match="larger"):
        uploads.photo(b"\xff\xd8\xff" + b"0" * uploads.MAX_PHOTO)
    r = client.post("/api/recording", files={"file": ("a.csv", b"1," * 12_000_000)})
    assert r.status_code == 413


def test_formula_in_a_recording_is_not_a_number():
    with pytest.raises(uploads.UploadError, match="numbers"):
        uploads.recording(b"=cmd|' /C calc'!A0,1,2,3,4,2023-01-01\n" * 3000)


def test_an_endless_line_is_refused():
    with pytest.raises(uploads.UploadError, match="line is too long"):
        uploads.recording(b"1" * 5000)


def test_a_good_recording_is_described():
    out = uploads.recording(signal_csv())
    assert out["rows"] == 3000
    assert set(out["channels"]) == {"acc", "sound", "fx", "fy", "fz"}


def test_a_photo_without_a_tool_is_not_guessed(client):
    r = client.post("/api/photo", files={"file": ("a.jpg", jpeg())}).json()
    assert r["usable"] is False
    assert r["reason"] == "cutting edge not found"


@pytest.mark.parametrize(
    "path",
    ["/../engine/pyproject.toml", "/..%2f..%2fetc/passwd", "/data/../../README.md", "/%2e%2e/%2e%2e/x"],
)
def test_paths_cannot_leave_the_web_folder(client, path):
    r = client.get(path)
    assert r.status_code in (400, 404, 405) or "<!doctype html" in r.text.lower()
    assert "dependencies" not in r.text


def test_tool_number_cannot_be_a_path(client):
    assert client.get("/api/tools/..%2f..%2fx/explain", params={"cut": 1}).status_code in (404, 422)


def test_rate_limit_holds_and_recovers():
    r = uploads.RateLimit(n=3, seconds=10)
    assert [r.allow("a", t) for t in (0, 1, 2, 3)] == [True, True, True, False]
    assert r.allow("b", 3)
    assert r.allow("a", 11.5)


def test_rate_limit_forgets_old_clients():
    r = uploads.RateLimit(clients=10)
    for i in range(100):
        r.allow(str(i), 0)
    assert len(r.seen) == 10


def test_rate_limit_is_applied_to_uploads():
    c = TestClient(api.create_app(limit=uploads.RateLimit(n=1)))
    assert c.post("/api/photo", files={"file": ("a.jpg", b"x")}).status_code == 422
    assert c.post("/api/photo", files={"file": ("a.jpg", b"x")}).status_code == 429


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=40))
def test_no_cell_can_start_a_formula(value):
    cell = uploads.safe_cell(value)
    assert cell[:1] not in ("=", "+", "-", "@", "\t")
    assert "\n" not in cell


@settings(max_examples=40, deadline=None)
@given(st.binary(max_size=300))
def test_random_bytes_never_crash_the_readers(raw):
    for f in (uploads.photo, uploads.recording):
        with pytest.raises(uploads.UploadError):
            f(raw)
