"""HTTP API (server.py): the full detect -> preview -> mesh3d -> generate ->
download flow, plus the error paths and the upload size limits.
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette import formparsers

from colorplate.web import server, service

# Written out rather than imported from the server, so a changed limit shows up.
MAX_FILE = 20_971_520            # 20 MiB
MAX_BODY = 21_037_056            # the largest file plus 64 KiB of form overhead
TOO_LARGE = {"detail": "Choose a file of 20 MB or less and try again."}
CHUNK = 65_536
BOUNDARY = b"colorplate-test-boundary"
FORM = "multipart/form-data; boundary=" + BOUNDARY.decode()


@pytest.fixture()
def api():
    # context-manager form runs startup (analytics.init)
    with TestClient(server.app) as client:
        yield client


def _detect(api, svg_bytes, max_colors=4):
    return api.post(
        "/api/detect",
        files={"file": ("logo.svg", svg_bytes, "image/svg+xml")},
        data={"maxColors": str(max_colors)},
    )


def test_full_flow(api, sample_svg_bytes):
    r = _detect(api, sample_svg_bytes)
    assert r.status_code == 200
    j = r.json()
    uid = j["uploadId"]
    assert j["filename"] == "logo.svg"
    assert len(j["regions"]) >= 3
    assert j["preview"].startswith("data:image/png;base64,")

    hexes = [reg["filament"]["hex"] for reg in j["regions"]]

    rp = api.post("/api/preview", json={"uploadId": uid, "assignments": hexes})
    assert rp.status_code == 200
    assert rp.json()["preview"].startswith("data:image/png;base64,")

    rm = api.post("/api/mesh3d", json={"uploadId": uid, "size": 150, "front": 1.0, "back": 2.0})
    assert rm.status_code == 200
    assert len(rm.json()["regions"]) == len(j["regions"])

    asg = [{"name": reg["filament"]["name"], "hex": reg["filament"]["hex"]} for reg in j["regions"]]
    rg = api.post("/api/generate", json={
        "uploadId": uid, "assignments": asg,
        "size": 150, "front": 1.0, "back": 2.0, "backing": hexes[0],
    })
    assert rg.status_code == 200
    gen = rg.json()
    assert gen["zip"].endswith(".zip") and gen["files"]

    # the assembled, pre-colored 3MF bundle is offered first
    assert gen["model3mf"] and gen["files"][0]["name"].endswith(".3mf")

    # download an STL and the zip
    fname = next(f["name"] for f in gen["files"] if f["name"].endswith(".stl"))
    rf = api.get(f"/api/file/{uid}/{fname}")
    assert rf.status_code == 200 and rf.content
    # the 3MF is downloadable too
    r3 = api.get(f"/api/file/{uid}/{gen['model3mf']}")
    assert r3.status_code == 200 and r3.content
    rz = api.get(f"/api/zip/{uid}/{gen['zip']}")
    assert rz.status_code == 200 and rz.content


def test_redetect_changes_region_count(api, sample_svg_bytes):
    uid = _detect(api, sample_svg_bytes, max_colors=4).json()["uploadId"]
    r = api.post("/api/redetect", json={"uploadId": uid, "maxColors": 2})
    assert r.status_code == 200
    assert len(r.json()["regions"]) <= 2


def test_detect_rejects_unknown_extension(api):
    r = api.post("/api/detect", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 415


def test_detect_rejects_empty_file(api):
    r = api.post("/api/detect", files={"file": ("empty.svg", b"", "image/svg+xml")})
    assert r.status_code == 400


def test_unknown_session_is_404(api):
    r = api.post("/api/preview", json={"uploadId": "does-not-exist", "assignments": []})
    assert r.status_code == 404


def test_file_path_traversal_blocked(api, sample_svg_bytes):
    uid = _detect(api, sample_svg_bytes).json()["uploadId"]
    r = api.get(f"/api/file/{uid}/..%2f..%2fetc%2fpasswd")
    assert r.status_code == 404


# ---- upload size limits ----------------------------------------------------
@pytest.fixture()
def uploads(monkeypatch):
    """Holds every spooled upload file and source directory the app creates, so a
    test can see what was left open or written. Removes the sessions afterwards."""
    seen = SimpleNamespace(spools=[], dirs=[])
    spool_cls = formparsers.SpooledTemporaryFile
    mkdtemp = server.tempfile.mkdtemp

    def spool(*args, **kwargs):
        seen.spools.append(spool_cls(*args, **kwargs))
        return seen.spools[-1]

    def source_dir(*args, **kwargs):
        path = mkdtemp(*args, **kwargs)
        if kwargs.get("prefix") == "colorplate_":
            seen.dirs.append(path)
        return path

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", spool)
    monkeypatch.setattr(server.tempfile, "mkdtemp", source_dir)
    yield seen
    for sid, session in list(server.store._items.items()):
        if session.out_dir in seen.dirs:
            del server.store._items[sid]
    for path in seen.dirs:
        service._cleanup_dir(path)


def _padded(data: bytes, size: int) -> bytes:
    """``data`` followed by whitespace, which SVG and JSON both ignore."""
    return data + b" " * (size - len(data))


def _form(*files, max_colors: str = "4") -> bytes:
    """A multipart body: maxColors, then each (filename, data) as ``file``."""
    head = b"--" + BOUNDARY + b"\r\nContent-Disposition: form-data; name="
    body = head + b'"maxColors"\r\n\r\n' + max_colors.encode() + b"\r\n"
    for name, data in files:
        body += head + b'"file"; filename="' + name.encode() + b'"\r\n\r\n' + data + b"\r\n"
    return body + b"--" + BOUNDARY + b"--\r\n"


def _chunk_count(body: bytes) -> int:
    return -(-len(body) // CHUNK)


async def _post(path, body, content_type, length=None, on_read=None):
    """POST ``body`` to the app over raw ASGI in 64 KiB chunks. ``length`` is the
    Content-Length header, true or not; None sends no such header."""
    headers = [(b"host", b"testserver"), (b"content-type", content_type.encode())]
    if length is not None:
        headers.append((b"content-length", str(length).encode()))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": "POST", "scheme": "http", "path": path, "raw_path": path.encode(),
        "root_path": "", "query_string": b"", "headers": headers,
        "client": ("127.0.0.1", 50000), "server": ("testserver", 80),
    }
    total = _chunk_count(body)
    reads = 0
    sent = []

    async def receive():
        nonlocal reads
        if reads == total:
            return {"type": "http.disconnect"}
        if on_read:
            await on_read()
        start = reads * CHUNK
        reads += 1
        return {"type": "http.request", "body": body[start:start + CHUNK],
                "more_body": reads < total}

    async def send(message):
        sent.append(message)

    await server.app(scope, receive, send)
    return SimpleNamespace(
        status=sent[0]["status"], reads=reads,
        json=json.loads(b"".join(m.get("body", b"") for m in sent[1:])),
    )


@pytest.mark.parametrize("size", [20_971_519, 20_971_520])
def test_detect_accepts_a_file_up_to_the_limit(api, uploads, sample_svg_bytes, size):
    r = api.post(
        "/api/detect",
        files={"file": ("logo.svg", _padded(sample_svg_bytes, size), "image/svg+xml")},
        data={"maxColors": "2", "fillHoles": "true"},
    )
    assert r.status_code == 200
    j = r.json()
    assert len(j["regions"]) <= 2
    assert j["fillHoles"] is True
    with open(server.store.get(j["uploadId"]).src_path, "rb") as fh:
        assert len(fh.read()) == size


@pytest.mark.parametrize("length", ["true", None, 10], ids=["true", "none", "small"])
def test_detect_rejects_a_file_one_byte_over_the_limit(uploads, sample_svg_bytes, length):
    body = _form(("logo.svg", _padded(sample_svg_bytes, MAX_FILE + 1)))
    assert len(body) <= MAX_BODY              # only the file itself is too large
    r = asyncio.run(_post("/api/detect", body, FORM,
                          len(body) if length == "true" else length))
    assert (r.status, r.json) == (413, TOO_LARGE)
    assert uploads.dirs == []
    assert [f.closed for f in uploads.spools] == [True]


def test_detect_uses_the_last_of_two_files(uploads, sample_svg_bytes):
    body = _form(("big.svg", b"x" * (MAX_FILE + 1)), ("small.svg", sample_svg_bytes))
    assert len(body) <= MAX_BODY
    r = asyncio.run(_post("/api/detect", body, FORM))
    assert r.status == 200
    assert r.json["filename"] == "small.svg"
    assert len(r.json["regions"]) >= 3
    assert len(uploads.dirs) == 1
    with open(server.store.get(r.json["uploadId"]).src_path, "rb") as fh:
        assert fh.read() == sample_svg_bytes
    assert [f.closed for f in uploads.spools] == [True, True]


@pytest.mark.parametrize("length", [None, "true", 10], ids=["none", "true", "small"])
def test_oversized_upload_is_cut_off_at_the_crossing_chunk(uploads, sample_svg_bytes, length):
    body = _form(("logo.svg", _padded(sample_svg_bytes, 60_000_000)))
    r = asyncio.run(_post("/api/detect", body, FORM,
                          len(body) if length == "true" else length))
    assert (r.status, r.json) == (413, TOO_LARGE)
    assert r.reads == 322                     # the first chunk past MAX_BODY
    assert r.reads < _chunk_count(body)
    assert uploads.dirs == []
    # the file had reached disk by then, and is closed rather than left behind
    assert [(f._rolled, f.closed) for f in uploads.spools] == [(True, True)]


def test_body_limit_counts_the_whole_multipart_body(uploads, sample_svg_bytes):
    last = ("logo.svg", _padded(sample_svg_bytes, 1_048_576))
    first = MAX_BODY - len(_form(("first.svg", b""), last))

    def send(first_size):
        assert first_size <= MAX_FILE         # each file alone is within the limit
        body = _form(("first.svg", b"x" * first_size), last)
        return len(body), asyncio.run(_post("/api/detect", body, FORM))

    size, r = send(first)
    assert size == MAX_BODY
    assert r.status == 200
    size, r = send(first + 1)
    assert size == MAX_BODY + 1
    assert (r.status, r.json) == (413, TOO_LARGE)
    assert len(uploads.dirs) == 1
    assert [f.closed for f in uploads.spools] == [True] * 4


def test_overstated_content_length_is_ignored(uploads, sample_svg_bytes):
    body = _form(("logo.svg", sample_svg_bytes))
    r = asyncio.run(_post("/api/detect", body, FORM, 60_000_000))
    assert r.status == 200


@pytest.mark.parametrize("request_args, status", [
    ({"files": {"file": ("empty.svg", b"")}}, 400),
    ({"files": {"file": ("notes.txt", b"hello")}}, 415),
    ({"content": b"x", "headers": {"content-type": "multipart/form-data"}}, 400),
    ({"data": {"maxColors": "2"}}, 422),
    ({"files": {"file": ("logo.svg", b"<svg/>")}, "data": {"maxColors": "x"}}, 422),
    ({"files": {"file": ("bad.svg", b"not an svg")}}, 422),
], ids=["empty", "unsupported", "no-boundary", "no-file", "bad-integer", "unreadable"])
def test_detect_keeps_its_other_errors(api, request_args, status):
    assert api.post("/api/detect", **request_args).status_code == status


@pytest.mark.parametrize("name, max_colors, status", [
    ("logo.svg", "x", 422),
    ("notes.txt", "4", 415),
], ids=["bad-integer", "unsupported"])
def test_other_errors_come_before_the_file_size(uploads, name, max_colors, status):
    body = _form((name, b"x" * (MAX_FILE + 1)), max_colors=max_colors)
    assert asyncio.run(_post("/api/detect", body, FORM)).status == status


def test_oversized_json_body_is_cut_off_at_the_crossing_chunk():
    body = b'{"uploadId":"' + b"x" * 30_000_000 + b'","assignments":[]}'
    r = asyncio.run(_post("/api/preview", body, "application/json"))
    assert (r.status, r.json) == (413, TOO_LARGE)
    assert r.reads == 322
    assert r.reads < _chunk_count(body)


def test_body_limit_is_counted_per_request():
    body = _padded(b'{"uploadId":"nope","assignments":[]}', 12_000_000)
    order = []

    def reader(tag):
        async def on_read():
            order.append(tag)
            await asyncio.sleep(0)            # let the other request read a chunk
        return on_read

    async def both():
        return await asyncio.gather(*(
            _post("/api/preview", body, "application/json", on_read=reader(tag))
            for tag in "ab"))

    assert [r.status for r in asyncio.run(both())] == [404, 404]
    # the two bodies really were read in turns, not one after the other
    assert sum(x != y for x, y in zip(order, order[1:])) > 100
