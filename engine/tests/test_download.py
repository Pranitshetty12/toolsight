from __future__ import annotations

import hashlib

import httpx
import pytest

from secondlook.ingest import download as d
from secondlook.paths import SOURCES

BODY = bytes(range(256)) * 400


def remote(body: bytes = BODY, name: str = "x.zip") -> d.RemoteFile:
    md5 = hashlib.md5(body, usedforsecurity=False).hexdigest()
    return d.RemoteFile(name, len(body), "https://example.test/x", "md5", md5)


def client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def serve(request: httpx.Request) -> httpx.Response:
    rng = request.headers.get("range")
    if rng:
        start = int(rng.removeprefix("bytes=").rstrip("-"))
        return httpx.Response(206, content=BODY[start:])
    return httpx.Response(200, content=BODY)


def test_resumes_a_partial_file(tmp_path):
    (tmp_path / "x.zip.part").write_bytes(BODY[:1000])
    asked = []

    def handler(r):
        asked.append(r.headers.get("range"))
        return serve(r)

    out = d.fetch(remote(), tmp_path, client(handler), reserve=0)
    assert asked == ["bytes=1000-"]
    assert out.read_bytes() == BODY


def test_server_that_ignores_range_restarts_cleanly(tmp_path):
    (tmp_path / "x.zip.part").write_bytes(b"old" * 10)
    out = d.fetch(remote(), tmp_path, client(lambda r: httpx.Response(200, content=BODY)), reserve=0)
    assert out.read_bytes() == BODY


def test_wrong_bytes_never_become_a_file(tmp_path):
    bad = client(lambda r: httpx.Response(200, content=b"z" * len(BODY)))
    with pytest.raises(d.ChecksumError):
        d.fetch(remote(), tmp_path, bad, reserve=0, sleep=lambda s: None)
    assert not (tmp_path / "x.zip").exists()


def test_verified_file_is_not_downloaded_again(tmp_path):
    (tmp_path / "x.zip").write_bytes(BODY)

    def never(r):
        raise AssertionError("should not be called")

    d.fetch(remote(), tmp_path, client(never), reserve=0)


def test_stops_before_filling_the_disk(tmp_path):
    with pytest.raises(d.DiskError):
        d.fetch(remote(), tmp_path, client(serve), reserve=1 << 60)


def test_manifest_name_cannot_escape_the_folder(tmp_path):
    out = d.fetch(remote(name="../../x.zip"), tmp_path, client(serve), reserve=0)
    assert out.parent == tmp_path


def test_matwi_manifest_lists_every_published_set():
    names = {f.name for f in d.load_manifest(SOURCES / "matwi.json")}
    assert {f"Set{i}.zip" for i in range(1, 18)} <= names
    assert len(names) == 20
