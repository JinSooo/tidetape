"""Stream common chat exports, including sharded ZIPs. No archive entry is extracted."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path

from .model import LABELS
from .readers import agents, editors, exports, takeout

MiB = 1024 * 1024
MAX_UPLOAD = 2048 * MiB
MAX_INFLATED = 3072 * MiB
MAX_OBJECT = 192 * MiB


def json_values(file):
    """Stream a top-level array so a large ChatGPT export needn't fit in memory."""
    stream = io.TextIOWrapper(file, encoding="utf-8-sig")
    decoder = json.JSONDecoder()
    data = stream.read(64 * 1024).lstrip()
    if not data.startswith("["):
        raw = data + stream.read(MAX_OBJECT + 1)
        if len(raw) > MAX_OBJECT:
            raise ValueError("Object exceeds import limit")
        yield json.loads(raw)
        return
    data = data[1:].lstrip()
    first = True
    while True:
        while not data:
            piece = stream.read(128 * 1024)
            if not piece:
                raise ValueError("Unexpected end of JSON")
            data = piece.lstrip()
        if data.startswith("]"):
            if data[1:].strip() or any(
                piece.strip() for piece in iter(lambda: stream.read(65536), "")
            ):
                raise ValueError("Trailing data")
            return
        if not first:
            if not data.startswith(","):
                raise ValueError("Expected a comma")
            data = data[1:].lstrip()
        first = False
        while True:
            try:
                val, n = decoder.raw_decode(data)
                break
            except json.JSONDecodeError:
                if len(data) > MAX_OBJECT:
                    raise ValueError("Conversation exceeds import limit") from None
                more = stream.read(min(MAX_OBJECT + 1 - len(data), max(len(data), 128 * 1024)))
                if not more:
                    raise
                data = (data + more).lstrip()
        if n > MAX_OBJECT:
            raise ValueError("Conversation exceeds import limit")
        yield val
        data = data[n:].lstrip()


def read_one(file, name, source):
    lower = name.lower()
    if lower.endswith((".html", ".htm")):
        yield from takeout.read(io.TextIOWrapper(file, encoding="utf-8-sig"))
        return
    if lower.endswith((".md", ".txt", ".csv")):
        r = io.TextIOWrapper(file, encoding="utf-8-sig")
        if lower.endswith(".csv"):
            try:
                yield from exports.records(csv.DictReader(r), source)
            except csv.Error as e:
                raise ValueError("Invalid CSV") from e
        else:
            content = r.read(MAX_OBJECT + 1)
            if len(content) > MAX_OBJECT:
                raise ValueError("Text exceeds limit")
            yield from editors.markdown(content, source=source)
        return
    if lower.endswith((".jsonl", ".ndjson")):
        header = file.readline(4 * MiB)
        file.seek(0)
        try:
            first = json.loads(header)
        except (ValueError, UnicodeError):
            first = {}
        if not isinstance(first, dict):
            first = {}
        k = first.get("type")
        if first.get("tidetape") == 1:
            yield from exports.records(agents.lines(file, strict=True))
        elif (
            source == "sillytavern"
            or "chat_metadata" in first
            or ("is_user" in first and "mes" in first)
        ):
            yield exports.tavern(agents.lines(file, strict=True))
        elif source == "vscode" or first.get("kind") == 0:
            yield editors.vscode(agents.lines(file, strict=True), "")
        elif source in {
            "codex",
            "claude-code",
            "gemini-cli",
            "copilot",
            "pi",
            "openclaw",
            "cursor",
            "droid",
            "qwen",
            "kimi",
            "amp",
        }:
            yield agents.from_log(file, source, "", strict=True)
        elif k == "session_meta" and "payload" in first:
            yield agents.codex(file, strict=True)
        elif k == "session.start":
            yield agents.copilot(agents.lines(file, strict=True))
        elif "projectHash" in first:
            yield agents.gemini(agents.lines(file, strict=True))
        elif k in ("session", "session_start"):
            yield agents.agent(
                agents.lines(file, strict=True), "", "pi" if k == "session" else "droid"
            )
        elif ("message" in first and ("sessionId" in first or k in ("user", "assistant"))) or k in (
            "custom-title",
            "file-history-snapshot",
            "queue-operation",
        ):
            yield agents.claude(file, strict=True)
        else:
            yield from exports.records(agents.lines(file, strict=True), source)
        return
    if source in {"cline", "kilo", "roo"}:
        yield editors.tasks(json_values(file), "", source)
        return
    if source in {"continue", "amp", "lmstudio"}:
        for d in json_values(file):
            yield editors.editor_json(d, "", source)
        return
    yield from exports.records(json_values(file), source)


_EXPORT = re.compile(
    r"^(?:(?:my\s*activity|我的活动|我的活動)\.html?|(?:conversations?(?:[-_]\d+)?|prod-grok-backend|myactivity|chats?|chat[-_]?sessions?|messages|history|tidetape|data|backup|export|shared_conversations)\.(?:json|jsonl|ndjson|csv))$",
    re.IGNORECASE,
)


def read(path: Path, name="", source="other"):
    if source not in LABELS:
        raise ValueError("Unknown format")
    name = name or path.name
    if name.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 100000:
                raise ValueError("Too many files")
            selected = [
                e
                for e in entries
                if _EXPORT.fullmatch(e.filename.split("/")[-1])
                and not e.filename.startswith("__MACOSX/")
            ]
            if sum(e.file_size for e in selected) > MAX_INFLATED:
                raise ValueError("Archive exceeds import limit")
            for entry in selected:
                with archive.open(entry) as f:
                    yield from read_one(f, entry.filename, source)
        return
    if not name.lower().endswith(
        (".json", ".jsonl", ".ndjson", ".md", ".csv", ".txt", ".html", ".htm")
    ):
        raise ValueError("Unknown file type")
    with path.open("rb") as f:
        yield from read_one(f, name, source)
