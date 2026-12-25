"""Isolated process fixture. The test runner controls a single temporary archive."""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tidetape import demo, store
from tidetape.server import Archive

with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    for key in (
        "CODEX_HOME",
        "CLAUDE_CONFIG_DIR",
        "COPILOT_HOME",
        "PI_CODING_AGENT_DIR",
        "OPENCLAW_STATE_DIR",
        "APPDATA",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
    ):
        os.environ.pop(key, None)
    os.environ.update(HOME=tmp, USERPROFILE=tmp)
    root = home / "index"
    store.initialize(root)
    sample = sys.argv[1] == "demo"
    if sample:
        db = store.connect(root)
        demo.load(db)
        db.close()
    else:
        import json

        file = home / ".codex/sessions/2026/02/10/example.jsonl"
        file.parent.mkdir(parents=True)
        file.write_text(
            json.dumps(
                {
                    "type": "response_item",
                    "timestamp": "2026-02-10T12:34:00Z",
                    "payload": {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": "Hello from a fixture"}],
                    },
                }
            ),
            encoding="utf8",
        )
    with Archive(root, demo=sample) as server:
        server.key = sys.stdin.readline().strip()
        print(server.origin, flush=True)
        import threading

        loop = threading.Thread(target=server.serve_forever, daemon=True)
        loop.start()
        sys.stdin.read()
        server.shutdown()
        loop.join()
