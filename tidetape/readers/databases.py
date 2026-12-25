"""Explicit read-only queries for known, local application databases."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from ..model import Thread, clean, stamp, tokens
from .agents import codec, prompt


def obj(raw):
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {}
    except (TypeError, ValueError, UnicodeError):
        return {}


def tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def t3(db):
    prefix = "orchestration_v2_projection_"
    schema = tables(db)
    v2 = {prefix + "messages", prefix + "threads"} <= schema
    threads = {}
    if v2:
        for r in db.execute(
            "SELECT thread_id,title,created_at,payload_json FROM orchestration_v2_projection_threads WHERE deleted_at IS NULL"
        ):
            meta = obj(r["payload_json"])
            sub = (meta.get("lineage") or {}).get("relationshipToParent") == "subagent"
            threads[r[0]] = Thread("t3", r[0], r[1], auxiliary=sub, date=stamp(r[2]))
        if prefix + "provider_threads" in schema:
            drivers = {
                "codex": "codex",
                "claudeAgent": "claude-code",
                "claude": "claude-code",
                "antigravity": "antigravity",
            }
            for tid, raw in db.execute(
                "SELECT thread_id,payload_json FROM orchestration_v2_projection_provider_threads"
            ):
                p = obj(raw)
                native = p.get("nativeThreadRef") or {}
                if not isinstance(native, dict):
                    continue
                driver = drivers.get(native.get("driver") or p.get("driver"))
                key = clean(native.get("nativeId"))
                if tid in threads and driver and key:
                    threads[tid].linked.append((driver, key))
        models = {}
        if prefix + "runs" in schema:
            models = {
                r[0]: obj(r[1]).get("modelSelection")
                for r in db.execute(
                    "SELECT run_id,payload_json FROM orchestration_v2_projection_runs"
                )
            }
        for (
            tid,
            role,
            at,
            run,
            raw,
        ) in db.execute("""SELECT thread_id,role,created_at,run_id,payload_json
                FROM orchestration_v2_projection_messages WHERE role IN ('user','assistant')
                ORDER BY created_at,rowid"""):
            if tid in threads:
                body = obj(raw).get("text")
                threads[tid].add(
                    role, prompt(body) if role == "user" else body, at, models.get(run)
                )
    elif "projection_thread_messages" in schema:
        for tid, title, at in db.execute(
            "SELECT thread_id,title,created_at FROM projection_threads WHERE deleted_at IS NULL"
        ):
            threads[tid] = Thread("t3", tid, title, date=stamp(at))
        if "projection_thread_sessions" in schema:
            for tid, driver, session in db.execute(
                "SELECT thread_id,provider_name,provider_thread_id FROM projection_thread_sessions"
            ):
                if tid in threads and session:
                    threads[tid].linked.append(
                        ("claude-code" if driver == "claudeAgent" else driver, session)
                    )
        for tid, role, at, body in db.execute(
            "SELECT thread_id,role,created_at,text FROM projection_thread_messages ORDER BY created_at,rowid"
        ):
            if tid in threads:
                threads[tid].add(role, prompt(body) if role == "user" else body, at)
    else:
        raise ValueError("Unsupported T3 schema")
    yield from threads.values()


def cursor(db):
    # Query only chat records. The same store can also contain unrelated settings.
    data = {}
    for key, value in db.execute(
        "SELECT key,value FROM cursorDiskKV WHERE key GLOB 'composerData:*'"
    ):
        d = obj(value)
        data[key.split(":", 1)[1]] = d
    bubbles = {}
    for key, value in db.execute("SELECT key,value FROM cursorDiskKV WHERE key GLOB 'bubbleId:*'"):
        pieces = key.split(":", 2)
        if len(pieces) != 3:
            continue
        _, cid, bid = pieces
        bubbles.setdefault(cid, {})[bid] = obj(value)
    for cid in bubbles.keys() | data.keys():
        meta = data.get(cid, {})
        t = Thread("cursor", cid, meta.get("name", ""), date=stamp(meta.get("createdAt")))
        refs = meta.get("fullConversationHeadersOnly") or []
        items = bubbles.get(cid, {})
        order = [item.get("bubbleId") for item in refs if isinstance(item, dict)]
        seq = [items[x] for x in order if x in items]
        if not seq:
            seq = sorted(items.values(), key=lambda a: stamp(a.get("createdAt")))
        if not seq:
            seq = meta.get("conversation") or []
        for m in seq:
            kind = m.get("type")
            at = m.get("createdAt")
            role = {1: "user", 2: "assistant"}.get(kind)
            if not role:
                continue
            t.add(
                role,
                m.get("text"),
                at,
                (m.get("modelInfo") or meta.get("modelConfig") or {}).get("modelName"),
            )
            if kind == 2:
                t.measure(at, tokens(m.get("tokenCount")))
        if t.messages:
            yield t


def opencode(db):
    # Parts, rather than the message metadata, contain the visible text.
    for s in db.execute("SELECT * FROM session"):
        s = dict(s)
        t = Thread(
            "opencode",
            s["id"],
            s.get("title"),
            date=stamp(s.get("time_created")),
            auxiliary=bool(s.get("parent_id")),
        )
        parts = {}
        for mid, raw in db.execute(
            "SELECT message_id,data FROM part WHERE session_id=? ORDER BY time_created,id",
            (t.native,),
        ):
            parts.setdefault(mid, []).append(obj(raw))
        for mid, at, raw in db.execute(
            "SELECT id,time_created,data FROM message WHERE session_id=? ORDER BY time_created,id",
            (t.native,),
        ):
            m = obj(raw)
            rows = parts.get(mid, [])
            body = [
                p
                for p in rows
                if p.get("type") == "text" and not p.get("synthetic") and not p.get("ignored")
            ]
            t.add(m.get("role"), body, at, m.get("modelID") or m.get("model"))
            t.measure(at, tokens(m.get("tokens")), sum(p.get("type") == "tool" for p in rows))
        yield t


def goose(db):
    for s in db.execute("SELECT * FROM sessions"):
        s = dict(s)
        t = Thread(
            "goose", s["id"], s.get("name") or s.get("description"), date=stamp(s.get("created_at"))
        )
        for row in db.execute(
            "SELECT * FROM messages WHERE session_id=? ORDER BY created_timestamp,id", (t.native,)
        ):
            m = dict(row)
            if m.get("user_visible") is not None and not m["user_visible"]:
                continue
            try:
                body = json.loads(m["content_json"])
            except ValueError:
                continue
            t.add(m["role"], body, m.get("created_timestamp"), s.get("model"))
        yield t


def antigravity(db):
    # The searchable index is sometimes partial. Don't read private binary stores.
    if "conversations_fts" not in tables(db):
        return

    def split(raw, offsets, role):
        data = raw if isinstance(raw, bytes) else (raw or "").encode()
        if not data:
            return
        try:
            steps = json.loads(offsets or "[]")
        except (ValueError, TypeError):
            steps = []
        if not steps:
            steps = [[0 if role == "user" else 1, 0]]
        for i, (step, offset) in enumerate(steps):
            end = steps[i + 1][1] if i + 1 < len(steps) else len(data)
            yield step, role, data[offset:end].decode("utf8", "replace")

    for cid, title, at, parent in db.execute(
        "SELECT conversation_id,title,last_modified_time,parent_conversation_id FROM conversation_summaries"
    ):
        t = Thread("antigravity", cid, title, auxiliary=bool(parent), date=stamp(at))
        for a, b, ua, ub in db.execute(
            """SELECT user_body,agent_body,user_step_byte_offsets,agent_step_byte_offsets
           FROM conversations_fts WHERE conversation_id=? AND chunk_index>=0 ORDER BY chunk_index""",
            (cid,),
        ):
            for _, role, body in sorted(
                [*split(a, ua, "user"), *split(b, ub, "assistant")], key=lambda x: x[0]
            ):
                t.add(role, body)
        if t.messages:
            yield t


def zed(db):
    for row in db.execute("SELECT * FROM threads"):
        r = dict(row)
        raw = r["data"]
        if r["data_type"] == "zstd":
            import io

            with codec.open(io.BytesIO(raw), "rb") as f:
                raw = f.read(192 * 1024**2 + 1)
                if len(raw) > 192 * 1024**2:
                    raise ValueError("Conversation exceeds limit")
        d = json.loads(raw)
        t = Thread(
            "zed",
            r["id"],
            d.get("title") or r.get("summary"),
            date=stamp(r.get("updated_at")),
            auxiliary=bool(r.get("parent_id") or d.get("subagent_context")),
        )
        for one in d.get("messages", []):
            for k, role in (("User", "user"), ("Agent", "assistant")):
                if not isinstance(one.get(k), dict):
                    continue
                m = one[k]
                parts = m.get("content") or []
                body = [part.get("Text") for part in parts if isinstance(part, dict)]
                t.add(role, body, m.get("timestamp"), d.get("model"))
                if role == "assistant":
                    t.measure(
                        m.get("timestamp"),
                        tools=sum(isinstance(p, dict) and "ToolUse" in p for p in parts),
                    )
        # A thread-level total has no reliable per-turn timestamps.
        t.measure(None, tokens(d.get("cumulative_token_usage")))
        yield t


READERS = {
    "zed": zed,
    "t3": t3,
    "cursor": cursor,
    "opencode": opencode,
    "goose": goose,
    "antigravity": antigravity,
}


def read(path: Path, source: str):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        yield from READERS[source](db)
