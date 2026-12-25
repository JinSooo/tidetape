"""Read native text logs. Keep display turns separate from telemetry and replayed context."""

from __future__ import annotations

import io
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from ..model import Thread, clean, model_name, stamp, text, tokens

try:
    from compression import zstd as codec
except ImportError:
    import zstandard as codec


def open_log(path: Path) -> BinaryIO:
    if path.suffix == ".zst":
        # zstandard.open returns a RawIOBase without line iteration on Python < 3.14.
        return io.BufferedReader(codec.open(path, "rb"))
    return path.open("rb")


def lines(
    file: BinaryIO, skip: tuple[bytes, ...] = (), *, strict=False, omit=None
) -> Iterator[dict]:
    """Read one JSON object at a time. A live log can end mid-record on first discovery."""
    valid = False
    for data in file:
        if not data.strip():
            continue
        if data.endswith((b"}\n", b"}\r\n")) and (
            (skip and data.startswith(skip)) or (omit and omit(data))
        ):
            continue
        try:
            obj = json.loads(data)
        except (ValueError, UnicodeError):
            # In a line-oriented binary stream only the final line can lack
            # a newline. A rescan must never replace a good snapshot with it.
            if strict or not valid or data.endswith(b"\n"):
                raise
            return
        if isinstance(obj, dict):
            valid = True
            yield obj


_CONTEXT = (
    "<instructions>",
    "<INSTRUCTIONS>",
    "<turn_aborted>",
    "<permissions instructions>",
    "<subagent_notification>",
    "<interrupted",
    "<recommended_plugins>",
    "<collaboration_mode>",
    "<local-command-",
    "<task-notification>",
    "<skill>",
    "<user_instructions>",
    "<goal_context>",
    "<codex_internal_context>",
    "<heartbeat>",
    "<external_codex_apps_open_page>",
    "<external_codex_apps_selected_page_part_",
    "Delegated task finished. Read the result with task_status ",
)
_LEADING = re.compile(
    r"^(?:# AGENTS\.md instructions[^\n]*\s*<INSTRUCTIONS>.*?</INSTRUCTIONS>|"
    r"<(environment_context|system-reminder|ide_opened_file|ide_selection|in-app-browser-context)(?:\s[^>]*)?>.*?</\1>)\s*",
    re.DOTALL,
)


def prompt(value):
    body = text(value)
    # An editor context block can be followed by a genuine question in the same turn.
    while match := _LEADING.match(body):
        body = body[match.end() :]
    if body.startswith(_CONTEXT + ("# AGENTS.md instructions", "<environment_context")):
        return ""
    if body.startswith(("<command-name>", "<command-message>")):
        match = re.search(r"<command-args>(.*?)</command-args>", body, re.DOTALL)
        return clean(match[1]) if match else ""
    if body.startswith("<realtime_delegation>"):
        match = re.search(r"<input>(.*?)</input>", body, re.DOTALL)
        return clean(match[1]) if match else ""
    if body.startswith("<send_user_message_question_reply>"):
        return (
            body.removeprefix("<send_user_message_question_reply>")
            .removesuffix("</send_user_message_question_reply>")
            .strip()
        )
    # T3 may append a manifest and local attachment paths to a real question.
    return re.sub(r"\s*<t3_context\b.*", "", body, flags=re.DOTALL).strip()


def _skip_codex(line):
    # Bulk outputs, encrypted reasoning, and compacted snapshots can each be many MB.
    head = line[:200]
    if b'"type":"response_item"' in head[:100] and any(
        s in head
        for s in (
            b'"type":"reasoning"',
            b'"type":"function_call_output"',
            b'"type":"custom_tool_call_output"',
            b'"type":"web_search_call_output"',
        )
    ):
        return True
    if any(s in head[:90] for s in (b'"type":"world_state"', b'"type":"compacted"')):
        return True
    return (
        b'"type":"item_completed"' in head
        and b'"type":"UserMessage"' not in line[:420]
        and b'"type":"AgentMessage"' not in line[:420]
    )


def _visible_turns(records):
    """Collapse parallel representations, never separate turns or same-stream repeats."""
    visible = []
    seen = set()
    last_turn = None
    has_events = any(m.role == "user" and stream != "raw" for _, stream, m in records)
    for turn, stream, m in records:
        # Newer clients append raw context records with no visible user event.
        if (
            has_events
            and stream == "raw"
            and m.role == "user"
            and (
                m.body.startswith(("<codex_", "<image>", "<external_"))
                or re.fullmatch(r"<([a-z][\w-]*[_-][\w-]+)\b[^>]*>.*</\1>", m.body, re.DOTALL)
            )
        ):
            continue
        if last_turn == turn and visible[-1].role == m.role:
            prev = visible[-1]
            same = m.body == prev.body
            # Content blocks may omit an IDE preamble or a streamed suffix.
            if not same and ("raw" in seen or stream == "raw"):
                short, long = sorted((m.body, prev.body), key=len)
                same = (len(short) >= 40 or long.startswith(("#", "<"))) and short in long
                if len(short) >= 10 and abs(prev.at - m.at) <= 1000:
                    same |= long.startswith(short) or long.endswith(short)
            if stream not in seen and same and abs(prev.at - m.at) <= 10000:
                if (m.role == "user" and stream != "raw") or (
                    m.role == "assistant" and len(m.body) > len(prev.body)
                ):
                    visible[-1] = m
                seen.add(stream)
                continue
        last_turn = turn
        seen = {stream}
        visible.append(m)
    return visible


def codex(file: BinaryIO, native="", *, strict=False) -> Thread:
    t = Thread("codex", native)
    model = ""
    high = 0
    details = []
    snapshots = []
    active = True
    started = False
    turn = 0
    records = []

    def capture(stream, role, body, at):
        count = len(t.messages)
        t.add(role, body, at, model)
        if len(t.messages) > count:
            records.append((turn, stream, t.messages[-1]))

    for a in lines(file, omit=_skip_codex, strict=strict):
        at = a.get("timestamp")
        k = a.get("type")
        p = a.get("payload")
        if not isinstance(p, dict):
            continue
        tag = p.get("type")
        if k == "session_meta" and not started:
            started = True
            t.native = p.get("id") or p.get("session_id") or native
            t.date = stamp(p.get("timestamp") or at)
            source = p.get("source")
            t.auxiliary = bool(
                (isinstance(source, dict) and ("subagent" in source or "sub_agent" in source))
                or source == "subagent"
            )
            # A fork sometimes contains a copy of earlier records.
            active = not p.get("forked_from_id")
        elif k == "turn_context":
            model = model_name(p.get("model")) or model
        elif k == "token_usage_record":
            own = p.get("thread_id")
            if own and t.native and own != t.native:
                continue
            details.append((at, tokens(p.get("usage"))))
        elif k == "event_msg":
            if tag == "task_started":
                turn += 1
                if not active and (not t.date or stamp(at) >= t.date):
                    active = True
            elif tag == "token_count":
                curr = tokens((p.get("info") or {}).get("total_token_usage"))
                if curr > high and active:
                    snapshots.append((at, curr - high))
                high = max(high, curr)
            elif tag == "item_completed" and active:
                item = p.get("item") or {}
                typ = item.get("type")
                if typ == "UserMessage":
                    capture("complete", "user", prompt(item.get("content")), at)
                if typ == "AgentMessage":
                    capture("complete", "assistant", item.get("content"), at)
            elif tag == "user_message" and active:
                capture("event", "user", prompt(p.get("message")), at)
            elif tag == "agent_message" and active:
                capture("event", "assistant", p.get("message"), at)
        elif k == "response_item" and active:
            if tag == "message":
                role = p.get("role")
                if role == "user":
                    capture("raw", role, prompt(p.get("content")), at)
                if role == "assistant":
                    capture("raw", role, p.get("content"), at)
            if tag in (
                "function_call",
                "custom_tool_call",
                "web_search_call",
                "image_generation_call",
                "local_shell_call",
            ):
                t.measure(at, tools=1, agents=int(p.get("name") == "spawn_agent"))
    t.messages = _visible_turns(records)
    for at, n in details if any(n for _, n in details) else snapshots:
        t.measure(at, n)
    return t


def claude(file: BinaryIO, native="", desktop: dict | None = None, *, strict=False) -> Thread:
    t = Thread("claude-code", native)
    seen = set()
    usage = {}
    for a in lines(
        file,
        (b'{"type":"api-request', b'{"type":"queue-operation', b'{"type":"file-history-snapshot'),
        strict=strict,
    ):
        k = a.get("type")
        if k == "custom-title":
            t.title = a.get("customTitle", "")
        if k not in ("assistant", "user") or a.get("isMeta") or a.get("isCompactSummary"):
            continue
        if a.get("uuid"):
            if a["uuid"] in seen:
                continue
            seen.add(a["uuid"])
        if a.get("isSidechain") or a.get("agentId"):
            t.auxiliary = True
        if a.get("sessionId") and not t.auxiliary:
            t.native = a["sessionId"]
        m = a.get("message") or {}
        if not isinstance(m, dict):
            continue
        at = a.get("timestamp")
        body = m.get("content")
        if k == "user":
            t.add(k, prompt(body), at)
        else:
            t.add(k, body, at, m.get("model"))
            # Streaming API blocks can repeat or refine a single usage record.
            req = m.get("id") or a.get("requestId") or a.get("uuid") or len(usage)
            if m.get("usage"):
                usage[req] = (at, tokens(m["usage"]))
            if isinstance(body, list):
                calls = [
                    i
                    for i in body
                    if isinstance(i, dict) and i.get("type") in ("tool_use", "server_tool_use")
                ]
                t.measure(
                    at,
                    tools=len(calls),
                    agents=sum(i.get("name") in ("Agent", "Task") for i in calls),
                )
    for at, n in usage.values():
        t.measure(at, n)
    if desktop and t.native in desktop and not t.auxiliary:
        t.title = desktop[t.native] or t.title
        t.source = "claude-desktop"
    return t


def gemini(records, native="", source="gemini-cli"):
    t = Thread(source, native)
    messages = {}
    for row in records:
        if not isinstance(row, dict):
            continue
        if row.get("sessionId"):
            t.native = row["sessionId"]
        if "startTime" in row:
            t.date = stamp(row["startTime"])
        if "summary" in row:
            t.title = clean(row["summary"])
        if "$set" in row:
            change = row["$set"]
            if isinstance(change, dict) and "summary" in change:
                t.title = change["summary"]
        for m in row.get("messages") or [row]:
            if isinstance(m, dict) and m.get("type") in ("user", "gemini", "assistant", "model"):
                messages[m.get("id") or len(messages)] = m
    for m in messages.values():
        r = m["type"]
        at = m.get("timestamp")
        t.add(r, prompt(m.get("content")) if r == "user" else m.get("content"), at, m.get("model"))
        t.measure(
            at, tokens(m.get("tokens") or m.get("usageMetadata")), len(m.get("toolCalls") or [])
        )
    return t


def copilot(records, native=""):
    t = Thread("copilot", native)
    model = ""
    for row in records:
        k = row.get("type")
        d = row.get("data") or {}
        at = row.get("timestamp")
        if k == "session.start":
            t.native = d.get("sessionId", native)
            t.date = stamp(d.get("startTime") or at)
            model = model_name(d.get("selectedModel"))
        if k == "session.model_change":
            model = model_name(d.get("newModel") or d.get("model"))
        if k in ("user.message", "assistant.message"):
            t.add(k.split(".")[0], d.get("content"), at, d.get("model") or model)
        if k == "assistant.usage":
            t.measure(at, tokens(d))
        if k == "tool.execution_start":
            t.measure(at, tools=1)
    return t


def agent(records, native, source):
    """Pi, OpenClaw, Cursor transcripts, Amp, Qwen, Droid and Kimi message envelopes."""
    t = Thread(source, native)
    model = ""
    for a in records:
        if not isinstance(a, dict):
            continue
        k = a.get("type")
        if k in ("session", "session_start", "session_meta", "thread", "session_start_event"):
            t.native = a.get("sessionId") or a.get("id") or t.native
            t.title = clean(a.get("title"))
        if k in ("model_change", "modelChange"):
            model = model_name(a.get("modelId"))
        if k in ("turn_start", "TurnBegin") and isinstance(a.get("payload"), dict):
            t.add("user", a["payload"].get("user_input"), a.get("timestamp"))
        if k == "StatusUpdate" and isinstance(a.get("payload"), dict):
            t.measure(a.get("timestamp"), tokens(a["payload"].get("token_usage")))
        m = a.get("message") if isinstance(a.get("message"), dict) else a
        if k == "message" and isinstance(a.get("data"), dict):
            m = a["data"]
        role = m.get("role") or a.get("role") or k
        body = m.get("content") or m.get("text") or m.get("parts")
        at = a.get("timestamp") or m.get("timestamp") or a.get("createdAt") or a.get("created")
        if role == "user":
            body = prompt(body)
            if source == "cursor":
                body = re.sub(r"</?user_query>", "", body)
        t.add(role, body, at, m.get("model") or m.get("modelId") or model)
        if role == "assistant":
            n = (
                sum(isinstance(x, dict) and x.get("type") in ("toolCall", "tool_use") for x in body)
                if isinstance(body, list)
                else 0
            )
            t.measure(at, tokens(m.get("usage")), n)
    return t


def from_log(
    file: BinaryIO, source: str, native: str, desktop: dict | None = None, *, strict=False
) -> Thread:
    if source == "codex":
        return codex(file, native, strict=strict)
    if source == "claude-code":
        return claude(file, native, desktop, strict=strict)
    if source == "gemini-cli":
        return gemini(lines(file, strict=strict), native)
    if source == "copilot":
        return copilot(lines(file, strict=strict), native)
    return agent(lines(file, strict=strict), native, source)
