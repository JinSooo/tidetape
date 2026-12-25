import json
import threading
from http.client import HTTPConnection

import pytest

from tidetape import store
from tidetape.server import Archive


@pytest.fixture
def server(tmp_path):
    store.initialize(tmp_path)
    with Archive(tmp_path) as app:
        worker = threading.Thread(target=app.serve_forever, daemon=True)
        worker.start()
        try:
            yield app
        finally:
            app.shutdown()
            worker.join()


def request(app, path, body=b"{}", extra=None, method="POST"):
    conn = HTTPConnection("127.0.0.1", app.server_port, timeout=4)
    headers = {"X-Tidetape": app.key, "Origin": app.origin, **(extra or {})}
    conn.request(method, path, body, headers)
    r = conn.getresponse()
    value = r.read()
    conn.close()
    return r.status, value, r.headers


def test_requires_local_authorized_request(server):
    assert server.server_address[0] == "127.0.0.1"
    for bad in (
        {"Origin": "https://example.invalid"},
        {"Host": "example.invalid"},
        {"X-Tidetape": ""},
        {"Sec-Fetch-Site": "cross-site"},
    ):
        assert request(server, "/api/summary", extra=bad)[0] == 403
    code, body, headers = request(server, "/", method="GET")
    assert code == 200 and server.key.encode() not in body
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert request(server, "/api/summary", method="GET")[0] == 404
    assert request(server, "/../store.py", method="GET")[0] == 404
    assert request(server, "/api/summary", extra={"Content-Length": "1000000"})[0] == 413


def test_private_file_import_never_served_as_asset(server):
    name = "private.json"
    content = b'[{"role":"user","content":"PRIVATE_TEXT"}]'
    headers = {"X-Filename": name}
    assert request(server, "/api/import", content, headers)[0] == 200
    assert request(server, "/" + name, method="GET")[0] == 404
    assert not list(server.root.glob("*/upload"))
    data = json.loads(request(server, "/api/summary")[1])
    assert data["prompts"] == 1
    assert "PRIVATE_TEXT" not in str(data)
    assert request(server, "/api/import", b"[]", headers)[0] == 422
    assert request(server, "/api/import", b"not json", headers)[0] == 400
    assert request(server, "/api/import", b"bad zip", {"X-Filename": "archive.zip"})[0] == 400


def test_demo_isolation(server):
    private = b'[{"role":"user","content":"privateunique"}]'
    assert request(server, "/api/import", private, {"X-Filename": "a.json"})[0] == 200
    demo = {"X-Sample": "1"}
    assert request(server, "/api/remove", extra=demo)[0] == 403
    assert request(server, "/api/scan", extra=demo)[0] == 403
    assert json.loads(request(server, "/api/sources", extra=demo)[1])["imports"] == []
    assert (
        json.loads(request(server, "/api/search", b'{"q":"privateunique"}', demo)[1])["items"] == []
    )
    assert json.loads(request(server, "/api/summary")[1])["prompts"] == 1
    assert json.loads(request(server, "/api/summary", extra=demo)[1])["prompts"] > 1000


def test_transfer_requires_explicit_full_text_request_and_is_isolated(server):
    status, _, _ = request(
        server,
        "/api/import",
        b'[{"role":"user","content":"ONLY_IN_ARCHIVE"}]',
        {"X-Filename": "test.json"},
    )
    assert status == 200
    assert request(server, "/api/portable")[0] == 400
    body = b'{"includeFullText":true}'
    assert request(server, "/api/portable", body, {"X-Tidetape": ""})[0] == 403
    assert request(server, "/api/portable", body, {"X-Sample": "1"})[0] == 403
    status, out, headers = request(server, "/api/portable", body)
    assert status == 200
    assert headers["Content-Type"] == "application/x-ndjson"
    assert int(headers["Content-Length"]) == len(out)
    assert headers["Cache-Control"] == "no-store"
    assert json.loads(out)["messages"][0]["text"] == "ONLY_IN_ARCHIVE"
    assert server.jobs.acquire(timeout=3)
    server.jobs.release()
    # The request's connection can still hold SQLite's own WAL and SHM files.
    assert {p.name for p in server.root.iterdir()} <= {
        "archive.sqlite3",
        "archive.sqlite3-wal",
        "archive.sqlite3-shm",
    }
    assert request(server, "/api/import", out, {"X-Filename": "other-machine.jsonl"})[0] == 200
    assert json.loads(request(server, "/api/summary")[1])["threads"] == 1
