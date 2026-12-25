"""Editor formats with operation logs, multi-part content or Markdown turns."""

from __future__ import annotations

import re

from ..model import Thread, clean, stamp, text
from .agents import agent
from .exports import generic, timestamp


def replay_vscode(rows):
    state = {}
    for row in rows:
        if "requests" in row:
            state = row
            continue
        kind = row.get("kind")
        if kind == 0:
            state = row.get("v") or {}
            continue
        keys = row.get("k") or []
        if not keys or keys[0] not in ("requests", "customTitle", "sessionId", "creationDate"):
            continue
        obj = state
        try:
            for k in keys[:-1]:
                obj = obj[k]
            k = keys[-1]
            if kind == 1:
                obj[k] = row.get("v")
            if kind == 2:
                if isinstance(obj, dict):
                    obj.setdefault(k, [])
                if isinstance(row.get("i"), int):
                    del obj[k][row["i"] :]
                obj[k].extend(row.get("v") or [])
            if kind == 3:
                del obj[k]
        except (TypeError, KeyError, IndexError, AttributeError):
            continue
    return state


def vscode(rows, native):
    d = replay_vscode(rows)
    t = Thread(
        "vscode",
        d.get("sessionId") or native,
        d.get("customTitle"),
        date=stamp(d.get("creationDate")),
    )
    for req in d.get("requests") or []:
        at = req.get("timestamp") or req.get("createdAt")
        model = req.get("modelId") or req.get("modelName") or req.get("model")
        t.add("user", req.get("message"), at, model)
        reply = []
        for part in req.get("response") or []:
            if isinstance(part, str):
                reply.append(part)
                continue
            if not isinstance(part, dict):
                continue
            if part.get("kind") in (None, "markdownContent", "markdown", "content"):
                reply.append(text(part.get("content") or part.get("value")))
            if part.get("kind") in ("toolInvocation", "toolInvocationSerialized"):
                t.measure(at, tools=1)
        t.add("assistant", "\n".join(reply), at, model)
    return t


def tasks(rows, native, source):
    t = Thread(source, native)
    # ui_messages.json contains the visible submitted task, feedback and answers.
    for m in rows:
        if not isinstance(m, dict):
            continue
        kind = m.get("say") or m.get("ask")
        at = m.get("ts")
        if kind in ("task", "user_feedback", "user_feedback_diff", "user_message"):
            t.add("user", m.get("text"), at)
        if kind in ("text", "completion_result", "followup"):
            t.add("assistant", m.get("text"), at)
        if kind in ("tool", "command", "use_mcp_server"):
            t.measure(at, tools=1)
    return t


def editor_json(data, native, source):
    if source == "vscode":
        return vscode([data], native)
    if source in ("cline", "roo", "kilo"):
        return tasks(data, native, source)
    if source == "continue":
        t = Thread(source, data.get("sessionId") or native, data.get("title"))
        for h in data.get("history") or []:
            m = h.get("message") or {}
            t.add(
                m.get("role"), m.get("content"), timestamp(m) or timestamp(h), h.get("modelTitle")
            )
        return t
    if source == "amp":
        t = agent(data.get("messages") or [], data.get("id") or native, source)
        t.title = data.get("title")
        return t
    t = generic(data, source)
    t.native = t.native or native
    return t


def markdown(s, native="", source="other"):
    t = Thread(source, native)
    if "#### " in s and "# aider chat started at " in s:
        source = t.source = "aider"
    if source == "aider":
        # Log headings are local session start dates. They are not per-message clocks.
        for section in re.split(r"(?m)^# aider chat started at ", s)[1:]:
            dt, _, body = section.partition("\n")
            thread = Thread(source, native + "-" + dt.strip(), date=stamp(dt))
            for m in re.split(r"(?m)^#### ", body)[1:]:
                user, _, reply = m.partition("\n")
                thread.add("user", user)
                thread.add("assistant", re.sub(r"(?m)^> .*$", "", reply))
            yield thread
        return
    current = None
    at = 0
    lines = []
    fence = None
    for line in s.splitlines():
        if line.lstrip().startswith(("\x60\x60\x60", "~~~")):
            char = line.lstrip()[0]
            if not fence:
                fence = char
            elif fence == char:
                fence = None
        m = re.match(
            r"^(?:#{1,5} +)?(?:\*\*)?(user|you|human|assistant|chatgpt|claude|gemini|ai|用户|助手|我|提问|回答|人类|机器人|deepseek|kimi|qwen|千问|通义千问|豆包|腾讯元宝|元宝|文心一言|copilot|perplexity)(?:\*\*)?\s*(?:[:：]\s*(?:\*\*)?(.*)|·\s*(\d{4}-\d\d-\d\dT[\d:.]+Z)|\s*)$",
            line,
            re.IGNORECASE,
        )
        if m and not fence:
            t.add(current, "\n".join(lines), at)
            role = m[1].lower()
            at = stamp(m[3])
            current = {"用户": "user", "助手": "assistant", "我": "user"}.get(role, role)
            lines = [m[2] or ""]
        elif current:
            lines.append(line)
        elif line.startswith("# "):
            t.title = clean(line[2:])
    t.add(current, "\n".join(lines), at)
    yield t
