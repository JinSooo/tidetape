"""Command line interface. No account or outbound network calls are required."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
import webbrowser
import zipfile
from contextlib import ExitStack, closing
from pathlib import Path

from . import __version__, demo, discovery, query, store
from .server import PUBLIC, Archive


def default_root():
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Tidetape"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Tidetape"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "tidetape"


def parser():
    p = argparse.ArgumentParser(
        description="Read and rediscover your AI conversations on this computer."
    )
    p.add_argument("--version", action="version", version="Tidetape " + __version__)
    p.add_argument(
        "--data-dir", type=Path, default=default_root(), help="Private local index directory"
    )
    p.add_argument("--demo", action="store_true", help="Use only temporary, fictional data")
    p.add_argument("--port", type=int, default=0, help="Loopback port (default: random)")
    commands = p.add_subparsers(dest="command")
    scan = commands.add_parser("scan", help="Read recognized local session stores")
    scan.add_argument(
        "--only",
        choices=discovery.LOCAL_SOURCES,
        nargs="+",
        help="Limit discovery to selected sources",
    )
    scan.add_argument("--force", action="store_true", help="Re-read unchanged inputs")
    imp = commands.add_parser("import", help="Import JSON, JSONL, ZIP, CSV or Markdown exports")
    imp.add_argument("files", nargs="+", type=Path)
    imp.add_argument(
        "--format", choices=list(store.LABELS), default="other", help="Optional source hint"
    )
    stats = commands.add_parser("stats", help="Show aggregate counts")
    stats.add_argument("--year", type=int, default=0)
    export = commands.add_parser(
        "export", help="Create a PRIVATE full-text JSONL file for transfer to another computer"
    )
    export.add_argument("file", type=Path)
    return p


def serve(root, port, demo_mode):
    if not (PUBLIC / "bundle/app.js").is_file():
        raise SystemExit("UI missing. In a source checkout run npm ci and npm run build.")
    with Archive(root, port, demo=demo_mode) as server:
        print("Tidetape is running on this computer. Press Ctrl+C to stop.", flush=True)
        if not webbrowser.open(server.launch_url):
            raise SystemExit("Unable to open a browser. Start Tidetape in a desktop session.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main(argv=None):
    args = parser().parse_args(argv)
    with ExitStack() as stack:
        if args.demo and args.command not in (None, "stats"):
            raise SystemExit("Demo mode is read-only")
        root = (
            Path(stack.enter_context(tempfile.TemporaryDirectory()))
            if args.demo
            else args.data_dir.expanduser()
        )
        store.initialize(root)
        db = stack.enter_context(closing(store.connect(root)))
        if args.demo:
            demo.load(db)
        if args.command == "scan":

            def progress(info):
                if info["done"] % 100 == 0:
                    print(
                        f"\rIndexing {info['done']}/{info['total']}  ",
                        file=sys.stderr,
                        end="",
                        flush=True,
                    )

            r = store.scan(db, args.only, progress, force=args.force)
            print(file=sys.stderr)
            print(json.dumps(r))
            if r["errors"]:
                raise SystemExit(1)
        elif args.command == "import":
            for path in args.files:
                try:
                    n = store.ingest(db, path.expanduser(), source=args.format)
                except (
                    OSError,
                    ValueError,
                    TypeError,
                    AttributeError,
                    KeyError,
                    IndexError,
                    RuntimeError,
                    zipfile.BadZipFile,
                    sqlite3.Error,
                    OverflowError,
                ):
                    raise SystemExit(
                        "Import failed. Check the file and format. Previous imports were preserved."
                    ) from None
                print(f"Read {n} conversations.")
        elif args.command == "stats":
            res = query.summary(db, args.year)
            keys = [
                "threads",
                "prompts",
                "replies",
                "undated",
                "active",
                "streak",
                "tokens",
                "tools",
                "agents",
                "measured",
                "sources",
                "excluded",
            ]
            print(json.dumps({k: res[k] for k in keys}, indent=2))
        elif args.command == "export":
            # Exclusive create, owner-only permissions and no overwriting existing backups.
            try:
                with open(
                    args.file.expanduser(),
                    "x",
                    encoding="utf8",
                    opener=lambda path, flags: os.open(path, flags, 0o600),
                ) as f:
                    db.execute("BEGIN")
                    f.writelines(store.portable(db))
            except FileExistsError:
                raise SystemExit("Choose a new file. This file already exists.") from None
            print(
                "Private export created. It contains conversation text. Keep it out of public repositories."
            )
        else:
            db.close()
            serve(root, args.port, args.demo)


if __name__ == "__main__":
    main()
