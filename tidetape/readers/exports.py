"""Cloud export adapters. These consume a user's own files, never a login session."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from html.parser import HTMLParser

from ..model import LABELS, ROLES, Thread, clean, digest, stamp, text, tokens


class Plain(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hide = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hide += 1
        if tag in ("br", "p", "li", "div"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hide = max(0, self.hide - 1)

    def handle_data(self, data):
        if not self.hide:
            self.parts.append(data)


def plain(s):
    p = Plain()
    p.feed(clean(s))
    return "".join(p.parts).strip()


def timestamp(m):
    v = next(
        (
            m[k]
            for k in (
                "timestamp",
                "create_time",
                "created_at",
                "createdAt",
                "created",
                "time",
                "date",
                "ts",
                "sent_at",
                "inserted_at",
            )
            if m.get(k)
        ),
        None,
    )
    if isinstance(v, dict):
        v = v.get("$date")
    if isinstance(v, dict):
        v = v.get("$numberLong")
    return stamp(v)


def key(d):
    for k in (
        "conversation_id",
        "conversationId",
        "uuid",
        "id",
        "sessionId",
        "chatId",
        "chat_id",
        "thread_id",
    ):
        if d.get(k):
            return str(d[k])
    return ""


def path_nodes(mapping, current):
    """Only the displayed path when a current node exists. Tolerate partial trees."""
    if current in mapping:
        chain = []
        seen = set()
        while current in mapping and current not in seen:
            seen.add(current)
            v = mapping[current]
            chain.append(v)
            current = v.get("parent") or v.get("parentId") or v.get("parent_id")
        return reversed(chain)
    return sorted(
        (v for v in mapping.values() if isinstance(v, dict)),
        key=lambda v: timestamp(v.get("message") or v),
    )


def mapped(d):
    mapping = d["mapping"]
    deep = any(
        isinstance(node, dict) and "fragments" in (node.get("message") or node)
        for node in mapping.values()
    )
    t = Thread("deepseek" if deep else "chatgpt", key(d), d.get("title"), date=timestamp(d))
    for node in path_nodes(mapping, d.get("current_node")):
        m = node.get("message") or node
        if not isinstance(m, dict):
            continue
        meta = m.get("metadata") or {}
        at = timestamp(m) or timestamp(node)
        if deep:
            for piece in m.get("fragments") or []:
                role = {"REQUEST": "user", "RESPONSE": "assistant"}.get(piece.get("type"))
                if role:
                    t.add(role, piece.get("content"), at, m.get("model"))
        else:
            role = (m.get("author") or {}).get("role")
            if role not in ("user", "assistant") or meta.get(
                "is_visually_hidden_from_conversation"
            ):
                continue
            if m.get("recipient") not in ("all", None, ""):
                continue
            model = meta.get("model_slug") if role == "assistant" else ""
            t.add(role, m.get("content"), at, model)
            if role == "assistant":
                t.measure(at, tokens(meta.get("usage")))
    return t


def claude_web(d):
    t = Thread("claude", key(d), d.get("name"), date=timestamp(d))
    for m in d.get("chat_messages", []):
        t.add(
            m.get("sender"), text(m.get("content")) or m.get("text"), timestamp(m), m.get("model")
        )
    return t


def takeout(d):
    # One record is an activity, not necessarily a distinct chat.
    title = clean(d.get("title"))
    match = re.match(
        r"^(?:Prompted|Asked|提示了?|提问|询问了?|提示词|已输入提示|プロンプト|Frage gestellt|Question posée)\s*[:：]?\s+(.+)",
        title,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return
    at = timestamp(d)
    t = Thread("gemini", digest(title, str(at)))
    t.add("user", match[1], at)
    parts = d.get("safeHtmlItem") or d.get("safeHtmlItems") or []
    for part in parts if isinstance(parts, list) else [parts]:
        t.add("assistant", plain(part.get("html") if isinstance(part, dict) else part), at)
    return t


def grok(d):
    info = d.get("conversation") or d
    t = Thread("grok", key(info), info.get("title"), date=timestamp(info))
    for item in d.get("responses", []):
        m = item.get("response") or item
        if not isinstance(m, dict):
            continue
        t.add(
            m.get("sender") or m.get("role"),
            m.get("message") or m.get("text"),
            timestamp(m),
            m.get("model") or m.get("model_name"),
        )
    return t


def webui(d):
    chat = d.get("chat") or d
    t = Thread(
        "openwebui", key(d) or key(chat), chat.get("title") or d.get("title"), date=timestamp(d)
    )
    history = chat.get("history") or {}
    msgs = history.get("messages")
    if isinstance(msgs, dict) and msgs:
        seq = path_nodes(msgs, history.get("currentId"))
    else:
        seq = chat.get("messages") or []
    for m in seq:
        t.add(m.get("role"), m.get("content"), timestamp(m), m.get("model"))
        t.measure(timestamp(m), tokens(m.get("usage") or m.get("info")))
    return t


def cherry(d):
    data = d.get("indexedDB") or d
    if isinstance(data, str):
        data = json.loads(data)
    blocks = {m["id"]: m for m in data.get("message_blocks", []) if "id" in m}
    for topic in data.get("topics", []):
        t = Thread(
            "cherry", key(topic), topic.get("name") or topic.get("title"), date=timestamp(topic)
        )
        for m in topic.get("messages", []):
            body = [blocks.get(k, {}) for k in m.get("blocks", [])]
            content = [b.get("content") for b in body if b.get("type") in ("main_text", "text")]
            t.add(m.get("role"), content or m.get("content"), timestamp(m), m.get("model"))
            t.measure(timestamp(m), tokens(m.get("usage")))
        yield t


def generic(d, source="other"):
    """OpenAI-style visible message arrays and the portable Tidetape format."""
    if d.get("tidetape") == 1:
        source = d["source"] if d.get("source") in LABELS else "other"
    t = Thread(
        source, key(d), d.get("title") or d.get("name") or d.get("summary"), date=timestamp(d)
    )
    t.local_id = bool(source == "other" and d.get("tidetape") != 1 and t.native)
    for m in d.get("messages") or []:
        if not isinstance(m, dict):
            continue
        at = timestamp(m)
        role = m.get("role") or m.get("sender") or m.get("author") or m.get("type")
        if "isCreatedByUser" in m:
            role = "user" if m["isCreatedByUser"] else "assistant"
        if isinstance(role, dict):
            role = role.get("role")
        body = m.get("content") or m.get("text") or m.get("parts") or m.get("message")
        if source == "lmstudio" and m.get("versions"):
            versions = m["versions"]
            idx = m.get("currentlySelected", len(versions) - 1)
            v = versions[idx] if isinstance(idx, int) and 0 <= idx < len(versions) else versions[-1]
            if isinstance(v, dict):
                body = (
                    v.get("content")
                    or v.get("text")
                    or [
                        b.get("text") or b.get("content")
                        for b in v.get("steps", [])
                        if b.get("type") in ("contentBlock", "text")
                        and (b.get("style") or {}).get("type") != "thinking"
                    ]
                )
                role = v.get("role") or role
                at = timestamp(v) or at
        t.add(role, body, at, m.get("model") or d.get("model"))
        t.measure(at, tokens(m.get("usage")))
    if d.get("tidetape") == 1:
        t.auxiliary = bool(d.get("auxiliary"))
        for a in d.get("measurements", []):
            t.measure(a.get("at"), a.get("tokens"), a.get("tools"), a.get("agents"))
        t.linked = [
            (s, clean(k)) for s, k in d.get("linked", []) if s in LABELS and isinstance(k, str)
        ]
    return t


def records(rows, hint="other"):
    """Dispatch each conversation independently. A flat array is grouped by explicit IDs."""
    flat = defaultdict(list)
    for d in rows:
        if not isinstance(d, dict):
            continue
        if "chat-next-web-store" in d or (
            isinstance(d.get("sessions"), list)
            and any(
                isinstance(s, dict) and "topic" in s and "lastUpdate" in s for s in d["sessions"]
            )
        ):
            yield from nextchat(d)
        elif (
            isinstance(d.get("data"), dict)
            and isinstance(d["data"].get("messages"), list)
            and (d.get("mode") == "postgres" or "topics" in d["data"])
        ):
            yield from lobe(d["data"])
        elif isinstance(d.get("mapping"), dict):
            yield mapped(d)
        elif isinstance(d.get("chunkedPrompt"), dict):
            t = Thread("aistudio", key(d), d.get("title") or d.get("name"))
            model = (d.get("runSettings") or {}).get("model")
            for m in d["chunkedPrompt"].get("chunks") or []:
                if isinstance(m, dict) and not m.get("isThought") and not m.get("thought"):
                    t.add(m.get("role"), m.get("text"), timestamp(m), m.get("model") or model)
            yield t
        elif "chat_messages" in d:
            yield claude_web(d)
        elif "responses" in d and isinstance(d["responses"], list):
            yield grok(d)
        elif (
            isinstance(d.get("chat"), dict)
            or isinstance(d.get("history"), dict)
            and isinstance(d["history"].get("messages"), dict)
        ):
            yield webui(d)
        elif "indexedDB" in d or "topics" in d and "message_blocks" in d:
            yield from cherry(d)
        elif "time" in d and "title" in d and ("header" in d or "products" in d):
            service = " ".join([clean(d.get("header")), *[clean(v) for v in d.get("products", [])]])
            if re.search(r"gemini|bard", service, re.IGNORECASE):
                t = takeout(d)
                if t:
                    yield t
        elif "conversations" in d and isinstance(d["conversations"], list):
            yield from records(d["conversations"], hint)
        elif isinstance(d.get("sessions"), list):
            yield from records(d["sessions"], "chatbox")
        elif isinstance(d.get("chat-sessions"), list):
            yield from records(d["chat-sessions"], "chatbox")
        elif "requests" in d and isinstance(d["requests"], list):
            from .editors import vscode

            yield vscode([d], "")
        elif isinstance(d.get("messages"), list):
            source = hint
            if source == "other" and any(
                isinstance(m, dict) and "versions" in m and "currentlySelected" in m
                for m in d["messages"]
            ):
                source = "lmstudio"
            if "conversationId" in d and "endpoint" in d:
                source = "librechat"
            if "sessionId" in d and "projectHash" in d:
                from .agents import gemini

                yield gemini([d])
            else:
                yield generic(d, source)
        elif (
            isinstance(d.get("role") or d.get("sender"), str)
            and clean(d.get("role") or d.get("sender")).lower() in ROLES
        ):
            cid = d.get("conversation_id") or d.get("thread_id") or d.get("conversationId") or ""
            flat[str(cid)].append(d)
    for k, v in flat.items():
        yield generic({"id": k, "messages": v, "title": v[0].get("title")}, hint)


def lobe(data):
    """LobeHub table export. Deliberately avoid account, agent and provider settings."""
    topics = {
        str(row["id"]): row
        for row in data.get("topics", [])
        if isinstance(row, dict) and row.get("id")
    }
    groups = defaultdict(list)
    for m in data.get("messages", []):
        if (
            not isinstance(m, dict)
            or m.get("role") not in ("user", "assistant")
            or m.get("isHidden")
            or m.get("is_hidden")
        ):
            continue
        topic = m.get("topicId") or m.get("topic_id")
        parent = m.get("sessionId") or m.get("session_id") or m.get("agentId") or m.get("agent_id")
        # Keep unthreaded messages together only if they have an explicit parent.
        k = str(topic or ("session-" + str(parent) if parent else m.get("id") or ""))
        groups[k].append(m)
    for k, rows in groups.items():
        topic = topics.get(k, {})
        t = Thread("lobechat", k, topic.get("title"), date=timestamp(topic))
        for m in sorted(rows, key=timestamp):
            t.add(m["role"], m.get("content"), timestamp(m), m.get("model"))
        yield t


def nextchat(d):
    store = d.get("chat-next-web-store") or d
    if isinstance(store, str):
        store = json.loads(store)
    store = store.get("state") or store
    for session in store.get("sessions", []):
        if not isinstance(session, dict):
            continue
        t = Thread(
            "nextchat", key(session), session.get("topic"), date=stamp(session.get("lastUpdate"))
        )
        for m in session.get("messages", []):
            if not isinstance(m, dict) or m.get("isError"):
                continue
            at = timestamp(m)
            raw = clean(m.get("date"))
            # NextChat uses toLocaleString. Only use dates with an unambiguous order.
            if not at and (
                match := re.fullmatch(
                    r"(\d{4})/(\d{1,2})/(\d{1,2})[ ,]+(\d{1,2}):(\d\d):(\d\d)", raw
                )
            ):
                y, mo, day, h, mi, s = match.groups()
                at = stamp(f"{y}-{mo.zfill(2)}-{day.zfill(2)}T{h.zfill(2)}:{mi}:{s}")
            t.add(m.get("role"), m.get("content"), at, m.get("model"))
        yield t


def tavern(records):
    t = Thread("sillytavern")
    for row in records:
        if not isinstance(row.get("is_user"), bool) or row.get("is_system"):
            continue
        extra = row.get("extra")
        model = extra.get("model") if isinstance(extra, dict) else ""
        t.add(
            "user" if row["is_user"] else "assistant", row.get("mes"), row.get("send_date"), model
        )
    return t
