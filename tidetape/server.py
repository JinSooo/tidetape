"""Loopback-only UI. The launch capability travels in a URL fragment, never an HTTP log."""

from __future__ import annotations

import hmac
import json
import secrets
import shutil
import sqlite3
import tempfile
import threading
import zipfile
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import demo as sample
from . import query, store
from .echoes import echoes
from .imports import MAX_UPLOAD

PUBLIC = Path(__file__).parent / "public"


class Archive(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, root, port=0, *, demo=False):
        self.root = root
        self.demo = demo
        self.key = secrets.token_urlsafe(32)
        self.jobs = threading.Lock()
        self._sample_lock = threading.Lock()
        self._sample_dir = None
        self.state = {"busy": False}
        self.revision = 0
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host

    @property
    def launch_url(self):
        return self.origin + "/#" + self.key

    def sample_root(self):
        with self._sample_lock:
            if not self._sample_dir:
                self._sample_dir = tempfile.TemporaryDirectory()
                root = Path(self._sample_dir.name)
                store.initialize(root)
                with closing(store.connect(root)) as db:
                    sample.load(db)
            return Path(self._sample_dir.name)

    def server_close(self):
        super().server_close()
        if self._sample_dir:
            self._sample_dir.cleanup()

    def start_scan(self, chosen):
        if not self.jobs.acquire(blocking=False):
            return False
        self.state = {"busy": True, "done": 0, "total": 0}

        def progress(info):
            self.state = {"busy": True, **info}

        def worker():
            try:
                with closing(store.connect(self.root)) as db:
                    res = store.scan(db, chosen, progress)
                self.state = {"busy": False, **res}
            except (OSError, sqlite3.Error, ValueError, TypeError, RuntimeError):
                self.state = {"busy": False, "error": "scan"}
            finally:
                self.revision += 1
                self.jobs.release()

        threading.Thread(target=worker, name="index", daemon=True).start()
        return True


class Handler(BaseHTTPRequestHandler):
    server: Archive

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(90)

    def send(self, body, status=200, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        self.respond(status, mime, len(body))
        try:
            self.wfile.write(body)
        except (ConnectionResetError, BrokenPipeError):
            pass

    def respond(self, status, mime, size):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(size))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'",
        )
        self.end_headers()

    def transfer(self, db):
        # Prepare a consistent snapshot, in an owner-only temporary file. An
        # interrupted transfer is detectable by its exact Content-Length.
        db.execute("BEGIN")
        with tempfile.TemporaryFile(dir=self.server.root) as f:
            for line in store.portable(db):
                f.write(line.encode("utf-8"))
                if f.tell() > MAX_UPLOAD:
                    return self.send({"error": "large_export"}, 413)
            length = f.tell()
            if not length:
                return self.send({"error": "empty"}, 422)
            f.seek(0)
            db.rollback()
            self.respond(200, "application/x-ndjson", length)
            try:
                shutil.copyfileobj(f, self.wfile, length=1024 * 1024)
            except OSError:
                self.close_connection = True

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send({}, 403)
        path = urlsplit(self.path).path
        if path == "/":
            path = "/index.html"
        f = (PUBLIC / unquote(path).lstrip("/")).resolve()
        if not f.is_relative_to(PUBLIC.resolve()) or not f.is_file():
            return self.send({}, 404)
        mime = {
            ".js": "text/javascript",
            ".css": "text/css",
            ".woff2": "font/woff2",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
            ".html": "text/html; charset=utf-8",
        }.get(f.suffix)
        if mime is None:
            return self.send({}, 404)
        self.send(f.read_bytes(), mime=mime)

    def do_POST(self):
        s = self.server
        if (
            self.headers.get("Host") != s.host
            or self.headers.get("Origin", s.origin) != s.origin
            or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
            or not hmac.compare_digest(self.headers.get("X-Tidetape", "").encode(), s.key.encode())
        ):
            return self.send({"error": "locked"}, 403)
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            upload = self.path == "/api/import"
            if (
                length < 0
                or length > (MAX_UPLOAD if upload else 16384)
                or self.headers.get("Transfer-Encoding")
            ):
                return self.send({"error": "size"}, 413)
            data = {} if upload else json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(data, dict):
                raise TypeError
            preview = self.headers.get("X-Sample") == "1" and not s.demo
            root = s.sample_root() if preview else s.root
            with closing(store.connect(root)) as db:
                if self.path in (
                    "/api/summary",
                    "/api/thread",
                    "/api/search",
                    "/api/echoes",
                    "/api/facets",
                ):
                    db.execute("BEGIN")
                return self.endpoint(db, data, length, preview)
        except store.EmptyImport:
            self.send({"error": "empty"}, 422)
        except (
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            AttributeError,
            OverflowError,
            RecursionError,
            zipfile.BadZipFile,
            NotImplementedError,
        ):
            self.send({"error": "format"}, 400)
        except (OSError, sqlite3.Error, RuntimeError):
            self.send({"error": "storage"}, 500)

    def endpoint(self, db, d, size, preview):
        s = self.server
        path = self.path
        if path == "/api/status":
            return self.send(
                {"demo": s.demo or preview, "preview": preview, "revision": s.revision, **s.state}
            )
        if path == "/api/summary":
            return self.send(query.summary(db, d.get("year"), d.get("source", "")))
        if path == "/api/facets":
            return self.send(query.facets(db))
        if path == "/api/echoes":
            return self.send(echoes(db, d.get("year"), d.get("source", "")))
        if path == "/api/search":
            return self.send(query.search(db, **d))
        if path == "/api/thread":
            return self.send(query.thread(db, **d))
        if path == "/api/sources":
            if s.demo or preview:
                return self.send({"local": [], "imports": [], "labels": store.LABELS})
            return self.send(store.sources(db))
        if s.demo or preview:
            return self.send({"error": "demo"}, 403)
        if path == "/api/scan":
            chosen = d.get("sources")
            if (
                not isinstance(chosen, list)
                or not chosen
                or any(src not in store.LABELS for src in chosen)
            ):
                raise ValueError
            if not s.start_scan(set(chosen)):
                return self.send({"error": "busy"}, 409)
            return self.send({"started": True}, 202)
        if path not in ("/api/import", "/api/remove", "/api/portable"):
            return self.send({}, 404)
        if not s.jobs.acquire(blocking=False):
            return self.send({"error": "busy"}, 409)
        try:
            if path == "/api/portable":
                if d.get("includeFullText") is not True:
                    return self.send({"error": "confirm"}, 400)
                return self.transfer(db)
            if path == "/api/import":
                filename = Path(unquote(self.headers.get("X-Filename", ""))).name
                source = self.headers.get("X-Format", "other")
                with tempfile.TemporaryDirectory(dir=s.root) as temp:
                    dst = Path(temp) / "upload"
                    with dst.open("xb") as f:
                        while size:
                            chunk = self.rfile.read(min(size, 1024 * 1024))
                            if not chunk:
                                raise ValueError
                            size -= len(chunk)
                            f.write(chunk)
                    n = store.ingest(db, dst, filename, source)
                result = {"imported": n}
            else:
                store.remove(db, d["key"], d.get("manual") is True)
                result = {"removed": True}
            s.revision += 1
            self.send(result)
        finally:
            s.jobs.release()
