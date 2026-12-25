"""Finite allowlist of conversation stores. Never walk an entire home directory."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .model import clean, digest
from .readers import agents, databases, editors

LOCAL_SOURCES = (
    "codex",
    "claude-code",
    "gemini-cli",
    "qwen",
    "t3",
    "cursor",
    "opencode",
    "copilot",
    "zed",
    "goose",
    "pi",
    "openclaw",
    "droid",
    "kimi",
    "continue",
    "amp",
    "lmstudio",
    "antigravity",
    "vscode",
    "cline",
    "roo",
    "kilo",
)


@dataclass(frozen=True)
class Input:
    source: str
    path: Path
    kind: str

    @property
    def identity(self):
        return digest(self.source, str(self.path))

    def version(self, desktop=None):
        files = [self.path]
        if self.kind == "db":
            files.append(Path(str(self.path) + "-wal"))
        info = []
        for f in files:
            try:
                st = f.stat()
            except FileNotFoundError:
                if f == self.path:
                    raise
                continue
            info.append(f"{st.st_size}/{st.st_mtime_ns}")
        if self.source == "claude-code":
            info.append((desktop or {}).get(self.path.stem, "-"))
        return digest("3", *info)

    def read(self, desktop=None, *, strict=False):
        p = self.path
        native = p.name.split(".json")[0]
        if self.source in ("copilot", "kimi", "cline", "roo", "kilo"):
            native = p.parent.name
        if self.kind == "db":
            yield from databases.read(p, self.source)
        elif self.kind == "log":
            with agents.open_log(p) as f:
                yield agents.from_log(f, self.source, native, desktop, strict=strict)
        elif self.kind == "vscode-log":
            with p.open("rb") as f:
                yield editors.vscode(agents.lines(f, strict=strict), native)
        elif self.kind == "json":
            with p.open("rb") as f:
                d = json.load(f)
            if self.source == "gemini-cli":
                yield agents.gemini([d], native)
            else:
                yield editors.editor_json(d, native, self.source)


def app_root(home: Path, env: dict):
    if sys.platform == "darwin":
        return home / "Library/Application Support"
    if sys.platform == "win32":
        return Path(env.get("APPDATA", home / "AppData/Roaming"))
    return Path(env.get("XDG_CONFIG_HOME", home / ".config"))


def discover(home: Path | None = None, env=None) -> Iterator[Input]:
    home = home or Path.home()
    env = os.environ if env is None else env
    app = app_root(home, env)
    share = Path(env.get("XDG_DATA_HOME", home / ".local/share"))
    claude = Path(env.get("CLAUDE_CONFIG_DIR", home / ".claude"))
    codex = Path(env.get("CODEX_HOME", home / ".codex"))

    # Only known filenames or designated per-product conversation directories.
    def files(s, base, pattern, kind="log"):
        for f in base.glob(pattern):
            if not f.is_symlink() and f.is_file():
                yield Input(s, f, kind)

    for folder in ["sessions", "archived_sessions"]:
        for pattern in ["**/*.jsonl", "**/*.jsonl.zst"]:
            yield from files("codex", codex / folder, pattern)
    for pattern in ["*/*.jsonl", "*/*/subagents/*.jsonl"]:
        yield from files("claude-code", claude / "projects", pattern)
    for source, base, pattern, kind in [
        ("gemini-cli", home / ".gemini/tmp", "*/chats/session-*.json", "json"),
        ("gemini-cli", home / ".gemini/tmp", "*/chats/session-*.jsonl", "log"),
        ("qwen", home / ".qwen/projects", "*/chats/*.jsonl", "log"),
        ("qwen", home / ".qwen/projects", "*/chats/archive/*.jsonl", "log"),
        ("t3", home / ".t3/userdata", "state*.sqlite", "db"),
        ("cursor", home / ".cursor/projects", "*/agent-transcripts/**/*.jsonl", "log"),
        ("cursor", app / "Cursor/User", "globalStorage/state.vscdb", "db"),
        ("opencode", share / "opencode", "opencode.db", "db"),
        (
            "copilot",
            Path(env.get("COPILOT_HOME", home / ".copilot")),
            "session-state/*/events.jsonl",
            "log",
        ),
        ("zed", app / "Zed", "threads/threads.db", "db"),
        ("zed", share / "zed", "threads/threads.db", "db"),
        ("goose", share / "goose", "sessions/sessions.db", "db"),
        ("goose", app / "Block/goose/data", "sessions/sessions.db", "db"),
        (
            "pi",
            Path(env.get("PI_CODING_AGENT_DIR", home / ".pi/agent")),
            "sessions/**/*.jsonl",
            "log",
        ),
        (
            "openclaw",
            Path(env.get("OPENCLAW_STATE_DIR", home / ".openclaw")),
            "agents/*/sessions/*.jsonl",
            "log",
        ),
        ("droid", home / ".factory/sessions", "**/*.jsonl", "log"),
        ("kimi", home / ".kimi/sessions", "*/*/context.jsonl", "log"),
        ("continue", home / ".continue/sessions", "*.json", "json"),
        ("amp", share / "amp/threads", "*.json", "json"),
        ("lmstudio", home / ".lmstudio/conversations", "**/*.json", "json"),
        ("antigravity", home / ".gemini", "antigravity*/conversation_summaries.db", "db"),
    ]:
        for item in files(source, base, pattern, kind):
            if item.source == "continue" and item.path.name == "sessions.json":
                continue
            yield item
    for name in ["Code", "Code - Insiders", "VSCodium", "Cursor", "Windsurf"]:
        root = app / name / "User"
        for ext, kind in [("jsonl", "vscode-log"), ("json", "json")]:
            for folder in (
                "workspaceStorage/*/chatSessions",
                "globalStorage/emptyWindowChatSessions",
            ):
                yield from files("vscode", root, f"{folder}/*.{ext}", kind)
        for source, ext in [
            ("cline", "saoudrizwan.claude-dev"),
            ("roo", "rooveterinaryinc.roo-cline"),
            ("kilo", "kilocode.kilo-code"),
        ]:
            yield from files(
                source, root / "globalStorage", ext + "/tasks/*/ui_messages.json", "json"
            )


def desktop_sessions(home: Path | None = None, env=None):
    root = app_root(home or Path.home(), os.environ if env is None else env)
    result = {}
    for folder in ("Claude", "Claude-3p"):
        for file in (root / folder / "claude-code-sessions").glob("*/*/*.json"):
            if file.is_symlink():
                continue
            try:
                with file.open("rb") as f:
                    m = json.load(f)
                if isinstance(m, dict) and m.get("cliSessionId"):
                    result[m["cliSessionId"]] = clean(m.get("title"))
            except (ValueError, OSError):
                continue
    return result
