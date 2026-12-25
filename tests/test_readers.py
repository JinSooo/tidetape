import io
import json
import zipfile

import pytest

from tidetape import discovery, imports
from tidetape.model import stamp
from tidetape.readers import agents, editors, exports

AT = "2026-04-12T22:33:30+08:00"
MS = 1776004410000
ASK = "What did the tide leave?"
ANSWER = "Kelp and a shell."
HIDDEN = "internal-only marker"


def stream(items):
    return io.BytesIO(b"".join(json.dumps(m, ensure_ascii=False).encode() + b"\n" for m in items))


def texts(t):
    return [m.body for m in t.messages]


def pair(t):
    assert texts(t) == [ASK, ANSWER]
    assert [m.role for m in t.messages] == ["user", "assistant"]
    assert HIDDEN not in str(t)


def test_timestamp_units_and_unknown():
    assert stamp(AT) == stamp("2026-04-12T14:33:30Z") == MS
    for v in [MS / 1000, MS, str(MS), MS * 1000, MS * 1000000]:
        assert stamp(v) == MS
    for v in [0, None, "not a date", True, float("inf")]:
        assert stamp(v) == 0


def test_codex_no_replayed_prompt_or_cumulative_overcount():
    def event(k, **p):
        return {"type": k, "timestamp": AT, "payload": p}

    rows = [
        event("session_meta", id="t", source={"subagent": {}}),
        event("turn_context", model="gpt-test"),
        event(
            "response_item", type="message", role="user", content="<environment_context>" + HIDDEN
        ),
        event("response_item", type="message", role="user", content=ASK),
        event("event_msg", type="user_message", message=ASK),
        event(
            "event_msg",
            type="item_completed",
            item={"type": "UserMessage", "content": [{"type": "text", "text": ASK}]},
        ),
        event("response_item", type="reasoning", text=HIDDEN),
        event("response_item", type="function_call", name="spawn_agent", arguments=HIDDEN),
        event(
            "response_item",
            type="message",
            role="assistant",
            content=[{"type": "output_text", "text": ANSWER}],
        ),
        event("event_msg", type="agent_message", message=ANSWER),
        *[
            event("event_msg", type="token_count", info={"total_token_usage": {"total_tokens": n}})
            for n in (50, 50, 90)
        ],
    ]
    t = agents.codex(stream(rows))
    pair(t)
    assert (t.native, t.messages[0].model, t.auxiliary) == ("t", "gpt-test", True)
    assert sum(u.tokens for u in t.usage) == 90
    assert sum(u.tools for u in t.usage) == sum(u.agents for u in t.usage) == 1
    rows.append(event("token_usage_record", thread_id="t", usage={"total_tokens": 83}))
    assert sum(u.tokens for u in agents.codex(stream(rows)).usage) == 83


def test_compressed_rollouts_and_partial_tail(tmp_path):
    body = (
        stream(
            [
                {"type": "session_meta", "payload": {"id": "d"}},
                {
                    "type": "event_msg",
                    "timestamp": AT,
                    "payload": {"type": "user_message", "message": ASK},
                },
            ]
        ).read()
        + b'{"type":'
    )
    try:
        from compression import zstd

        data = zstd.compress(body)
    except ImportError:
        import zstandard

        data = zstandard.ZstdCompressor().compress(body)
    for folder in ("archived_sessions", "sessions/2026/04/12"):
        file = tmp_path / ".codex" / folder / "rollout-d.jsonl.zst"
        file.parent.mkdir(parents=True)
        file.write_bytes(data)
    items = list(discovery.discover(tmp_path, {}))
    assert len(items) == 2
    for it in items:
        assert texts(next(it.read())) == [ASK]


def test_claude_code_dedup_and_desktop_join():
    base = {"timestamp": AT, "sessionId": "a"}
    rows = [
        {**base, "type": "user", "message": {"content": ASK}},
        {
            **base,
            "type": "user",
            "message": {"content": [{"type": "tool_result", "content": HIDDEN}]},
        },
        {
            **base,
            "type": "assistant",
            "message": {
                "id": "r",
                "content": [{"type": "tool_use", "name": "Task", "input": HIDDEN}],
                "usage": {"input_tokens": 95},
            },
        },
        {
            **base,
            "type": "assistant",
            "uuid": "v",
            "message": {
                "model": "opus",
                "id": "r",
                "content": [{"type": "thinking", "text": HIDDEN}, {"type": "text", "text": ANSWER}],
                "usage": {"input_tokens": 100, "output_tokens": 12, "cache_read_input_tokens": 15},
            },
        },
        {**base, "type": "user", "message": {"content": HIDDEN}, "isMeta": True},
    ]
    t = agents.claude(stream([*rows, rows[3]]), desktop={"a": "Notebook"}).normalize()
    pair(t)
    assert t.source == "claude-desktop" and t.title == "Notebook" and t.messages[0].model == "opus"
    assert sum(v.tokens for v in t.usage) == 127
    assert sum(v.agents for v in t.usage) == 1


@pytest.mark.parametrize("mode", ["single", "stream"])
def test_gemini(mode):
    meta = {"sessionId": "abc", "startTime": AT, "projectHash": "p"}
    items = [
        {"id": "1", "type": "user", "content": [{"text": ASK}]},
        {
            "id": "2",
            "type": "gemini",
            "content": ANSWER,
            "model": "pro",
            "tokens": {"total": 77},
            "thoughts": [HIDDEN],
        },
    ]
    if mode == "single":
        t = next(exports.records([{**meta, "messages": items}]))
    else:
        t = agents.gemini([meta, *items, items[-1], {"$set": {"summary": "S"}}])
    pair(t)
    assert sum(v.tokens for v in t.usage) == 77


@pytest.mark.parametrize("source", ["pi", "openclaw", "droid", "cursor", "qwen", "kimi", "amp"])
def test_role_messages(source):
    parts = [{"type": "thinking", "text": HIDDEN}, {"type": "text", "text": ANSWER}]
    rows = [
        {"role": "user", "content": ASK},
        {"role": "assistant", "content": parts, "timestamp": MS, "usage": {"totalTokens": 52}},
    ]
    if source in ("pi", "openclaw", "droid"):
        rows = [{"type": "message", "message": m} for m in rows]
    if source == "cursor":
        rows = [{"role": m["role"], "message": {"content": m["content"]}} for m in rows]
    if source == "amp":
        t = editors.editor_json({"id": "1", "messages": rows}, "", source)
    else:
        t = agents.from_log(stream(rows), source, "chat")
    pair(t)


def test_copilot():
    t = agents.copilot(
        [
            {"type": "session.start", "data": {"sessionId": "demo"}},
            {"type": "user.message", "data": {"content": ASK}},
            {"type": "tool.execution_start", "data": {"arguments": HIDDEN}},
            {"type": "assistant.message", "data": {"content": ANSWER}},
            {"type": "assistant.usage", "data": {"inputTokens": 90, "outputTokens": 8}},
        ]
    )
    pair(t)
    assert t.native == "demo" and sum(u.tokens for u in t.usage) == 98


def test_vscode_operations():
    t = editors.vscode(
        [
            {"kind": 0, "v": {"requests": []}},
            {
                "kind": 2,
                "k": ["requests"],
                "v": [{"message": {"text": ASK}, "response": [{"value": HIDDEN}], "timestamp": MS}],
            },
            {
                "kind": 2,
                "k": ["requests", 0, "response"],
                "i": 0,
                "v": [{"value": ANSWER}, {"kind": "toolInvocation", "text": HIDDEN}],
            },
            {"kind": 1, "k": ["customTitle"], "v": "Harbor"},
            {"kind": 3, "k": ["requests", 0, "unknown"]},
        ],
        "VS",
    )
    pair(t)
    assert t.title == "Harbor"
    assert t.messages[0].at == MS


@pytest.mark.parametrize("source", ["cline", "roo", "kilo"])
def test_editor_tasks(source):
    pair(
        editors.editor_json(
            [
                {"say": "task", "text": ASK},
                {"say": "tool", "text": HIDDEN},
                {"say": "text", "text": ANSWER},
            ],
            "id",
            source,
        )
    )


def test_continue():
    pair(
        editors.editor_json(
            {
                "history": [
                    {"message": {"role": "user", "content": ASK}},
                    {"message": {"role": "assistant", "content": ANSWER}},
                ]
            },
            "c",
            "continue",
        )
    )


def test_chatgpt_branch_and_zip_shards(tmp_path):
    def node(role, content, parent=None):
        return {
            "parent": parent,
            "message": {
                "author": {"role": role},
                "content": {"content_type": "text", "parts": [content]},
                "create_time": MS / 1000,
            },
        }

    tree = {
        "a": node("user", ASK),
        "b": node("assistant", HIDDEN, "a"),
        "c": node("assistant", ANSWER, "a"),
    }
    file = tmp_path / "export.zip"
    with zipfile.ZipFile(file, "w") as f:
        for n in range(2):
            f.writestr(
                f"data/conversations-{n:03d}.json",
                json.dumps([{"id": str(n), "mapping": tree, "current_node": "c"}]),
            )
        f.writestr("../ignored.json", HIDDEN)
    ts = list(imports.read(file))
    assert len(ts) == 2
    for t in ts:
        pair(t)
        assert t.source == "chatgpt" and t.messages[0].at == MS
    assert not (tmp_path.parent / "ignored.json").exists()


def test_conversation_exports():
    chat = [{"role": "user", "content": ASK}, {"role": "assistant", "content": ANSWER}]
    cases = [
        (
            "claude",
            {
                "chat_messages": [
                    {"sender": "human", "text": ASK},
                    {
                        "sender": "assistant",
                        "content": [
                            {"type": "text", "text": ANSWER},
                            {"type": "tool_use", "text": HIDDEN},
                        ],
                    },
                ]
            },
        ),
        (
            "deepseek",
            {
                "mapping": {
                    "r": {
                        "message": {
                            "fragments": [
                                {"type": "REQUEST", "content": ASK},
                                {"type": "THINK", "content": HIDDEN},
                                {"type": "RESPONSE", "content": ANSWER},
                            ]
                        }
                    }
                }
            },
        ),
        (
            "gemini",
            {
                "header": "Gemini Apps",
                "time": AT,
                "title": "Prompted " + ASK,
                "safeHtmlItem": [{"html": "<p>" + ANSWER + "</p>"}],
            },
        ),
        (
            "grok",
            {
                "conversations": [
                    {
                        "conversation": {"id": "demo"},
                        "responses": [
                            {
                                "sender": "human",
                                "message": ASK,
                                "create_time": {"$date": {"$numberLong": str(MS)}},
                            },
                            {"sender": "ASSISTANT", "message": ANSWER},
                        ],
                    }
                ]
            },
        ),
        ("openwebui", {"chat": {"messages": chat}}),
        (
            "openwebui",
            {
                "chat": {
                    "history": {
                        "currentId": "2",
                        "messages": {"1": chat[0], "2": {**chat[1], "parentId": "1"}},
                    }
                }
            },
        ),
        (
            "librechat",
            {
                "conversationId": "1",
                "endpoint": "test",
                "messages": [
                    {"isCreatedByUser": True, "text": ASK},
                    {"isCreatedByUser": False, "text": ANSWER},
                ],
            },
        ),
        (
            "cherry",
            {
                "indexedDB": {
                    "topics": [{"messages": [chat[0], {"role": "assistant", "blocks": ["m"]}]}],
                    "message_blocks": [{"id": "m", "type": "main_text", "content": ANSWER}],
                }
            },
        ),
        ("chatbox", {"chat-sessions": [{"messages": chat}]}),
        ("other", {"messages": chat}),
    ]
    for name, data in cases:
        t = next(exports.records([data]))
        assert t.source == name
        pair(t)
    pair(
        editors.editor_json(
            {
                "messages": [
                    {"role": m["role"], "versions": [{"content": m["content"]}]} for m in chat
                ]
            },
            "id",
            "lmstudio",
        )
    )


def test_markdown_csv_and_aider(tmp_path):
    file = tmp_path / "test.csv"
    file.write_text("role,content\nuser," + ASK + "\nassistant," + ANSWER, encoding="utf8")
    pair(next(imports.read(file)))
    pair(next(editors.markdown(f"## You\n{ASK}\n## Assistant\n{ANSWER}")))
    t = next(editors.markdown(f"# aider chat started at 2026-04-12 08:00:00\n#### {ASK}\n{ANSWER}"))
    pair(t)
    assert t.source == "aider"


def test_streaming_chunks_and_invalid_input():
    records = [{"title": "海" * 150000, "messages": []}, {"title": "b"}]
    assert (
        list(imports.json_values(io.BytesIO(json.dumps(records, ensure_ascii=False).encode())))
        == records
    )
    with pytest.raises(ValueError):
        list(imports.json_values(io.BytesIO(b'[{"title":"x"}, bad]')))


def test_wrapped_user_messages_and_generated_events():
    for value in (
        "<ide_opened_file>metadata</ide_opened_file>\n" + ASK,
        "<in-app-browser-context>metadata</in-app-browser-context>" + ASK,
        ASK + "\n<t3_context>metadata</t3_context>",
        "<send_user_message_question_reply>" + ASK + "</send_user_message_question_reply>",
        "# AGENTS.md instructions\n<INSTRUCTIONS>metadata</INSTRUCTIONS><environment_context>metadata</environment_context>"
        + ASK,
        "<command-name>test</command-name><command-args>" + ASK + "</command-args>",
        "<realtime_delegation><input>"
        + ASK
        + "</input><transcript_delta>metadata</transcript_delta></realtime_delegation>",
    ):
        assert agents.prompt(value) == ASK
    for k in (
        "heartbeat",
        "external_codex_apps_open_page",
        "task-notification",
        "subagent_notification",
        "codex_internal_context",
    ):
        assert not agents.prompt(f"<{k}>{HIDDEN}</{k}>")


def test_mixed_event_streams_keep_real_repeated_questions():
    rows = [
        {"type": "event_msg", "payload": {"type": "user_message", "message": ASK}},
        {"type": "event_msg", "payload": {"type": "user_message", "message": ASK}},
        {
            "type": "event_msg",
            "payload": {"type": "item_completed", "item": {"type": "UserMessage", "content": ASK}},
        },
    ]
    assert texts(agents.codex(stream(rows))) == [ASK, ASK]


def test_tidetape_private_markdown_keeps_times():
    t = next(
        editors.markdown(
            f"# Cove\n\nCodex\n\n## User · 2026-04-12T14:33:30.000Z\n\n{ASK}\n\n## Assistant\n\n{ANSWER}"
        )
    )
    pair(t)
    assert t.messages[0].at == MS and not t.messages[1].at


def test_source_hint_jsonl_is_a_label_for_generic_web_exports(tmp_path):
    p = tmp_path / "history.jsonl"
    p.write_bytes(
        stream([{"role": "user", "content": ASK}, {"role": "assistant", "content": ANSWER}]).read()
    )
    t = next(imports.read(p, source="doubao"))
    assert t.source == "doubao"
    pair(t)


def test_gemini_takeout_html_layouts_and_zip(tmp_path):
    def cell(header, content):
        return f'<div class="outer-cell mdl-cell"><div class="mdl-grid"><div class="header-cell">{header}</div><div class="content-cell">{content}</div><div class="metadata">{HIDDEN}</div></div></div>'

    modern = cell(
        "<p>Gemini Apps<br></p>",
        f"Prompted&nbsp;{ASK}<br>Apr 12, 2026, 10:33:30 PM GMT+08:00<br><p>{ANSWER}</p><script>{HIDDEN}</script>",
    )
    old = cell(
        "<h3>Gemini Apps</h3><p>Prompted</p>Apr 12, 2026, 2:33:30 PM UTC",
        f"<p>{ASK}</p><p>{ANSWER}</p>",
    )
    extra = cell("Search", "Prompted " + HIDDEN) + cell("Gemini Apps", "Visited " + HIDDEN)
    for content in (modern, old):
        p = tmp_path / "takeout.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr(
                "Takeout/My Activity/Gemini Apps/MyActivity.html",
                "<html>" + extra + " " * 65500 + content + "</html>",
            )
        records = list(imports.read(p))
        assert len(records) == 1 and records[0].source == "gemini"
        pair(records[0])
        assert records[0].messages[0].at == MS
    page = tmp_path / "MyActivity.html"
    page.write_text(modern.replace("GMT+08:00", "CST"), encoding="utf-8")
    t = next(imports.read(page))
    pair(t)
    assert t.messages[0].at == 0


def test_web_clients_respect_boundaries_and_hidden_fields(tmp_path):
    data = {
        "topics": [{"id": "sea", "title": "Origin"}],
        "messages": [
            {"topicId": "sea", "role": "assistant", "content": ANSWER, "createdAt": MS + 10},
            {"topicId": "sea", "role": "user", "content": ASK, "createdAt": AT},
            {"topicId": "sea", "role": "assistant", "content": HIDDEN, "isHidden": True},
            {"topic_id": "other", "role": "user", "content": "different thread"},
        ],
        "agents": [{"systemRole": HIDDEN}],
    }
    lobe = list(exports.records([{"mode": "postgres", "data": data}]))
    assert len(lobe) == 2 and lobe[0].title == "Origin" and lobe[0].source == "lobechat"
    pair(lobe[0])
    msgs = [
        {"role": "user", "content": ASK, "date": "2026/4/12 9:12:00"},
        {"role": "assistant", "content": ANSWER, "date": "1/2/2026"},
    ]
    n = next(
        exports.records(
            [
                {
                    "chat-next-web-store": {
                        "sessions": [{"id": "x", "topic": "Tides", "messages": msgs}]
                    }
                }
            ]
        )
    )
    assert (
        n.title == "Tides" and n.source == "nextchat" and n.messages[0].at and not n.messages[1].at
    )
    pair(n)
    file = tmp_path / "chat.jsonl"
    file.write_bytes(
        stream(
            [
                {"chat_metadata": {}},
                {"is_user": True, "mes": ASK, "send_date": AT},
                {"is_user": False, "mes": ANSWER, "extra": {"model": "test"}},
                {"is_user": False, "is_system": True, "mes": HIDDEN},
            ]
        ).read()
    )
    t = next(imports.read(file))
    pair(t)
    assert t.source == "sillytavern" and t.messages[0].at == MS and t.messages[1].model == "test"


def test_studio_chunks_filter_thoughts_and_system_instructions():
    data = {
        "systemInstruction": {"text": HIDDEN},
        "runSettings": {"model": "gemini-sample"},
        "chunkedPrompt": {
            "chunks": [
                {"role": "user", "text": ASK},
                {"role": "model", "text": HIDDEN, "isThought": True},
                {"role": "model", "text": ANSWER},
            ]
        },
    }
    t = next(exports.records([data]))
    pair(t)
    assert t.source == "aistudio" and t.messages[0].model == "gemini-sample"


def test_fractional_dates_match_across_python_versions():
    for part, ms in (("7", 700), ("12", 120), ("123456789", 123)):
        assert stamp(f"2026-04-12T14:33:30.{part}Z") == MS + ms
        assert stamp(f"2026-04-12T22:33:30.{part}+08:00") == MS + ms


def test_codex_mixed_releases_keep_all_turns_and_merge_replays():
    def event(k, at, **payload):
        return {"type": k, "timestamp": at, "payload": payload}

    rows = [
        event("response_item", "2025-01-01", type="message", role="user", content="old"),
        event("response_item", "2025-01-01", type="message", role="assistant", content="reply"),
        event("event_msg", MS, type="user_message", message="new"),
        event("event_msg", MS, type="agent_message", message="answer"),
        event("event_msg", MS + 1000, type="task_started"),
        event(
            "event_msg",
            MS + 1000,
            type="item_completed",
            item={"type": "UserMessage", "content": "new"},
        ),
        event("response_item", MS + 1001, type="message", role="user", content="new"),
        event(
            "event_msg",
            MS + 2000,
            type="item_completed",
            item={"type": "UserMessage", "content": "next"},
        ),
    ]
    assert texts(agents.codex(stream(rows))) == ["old", "reply", "new", "answer", "new", "next"]


def test_jsonl_only_tolerates_a_partial_tail_during_first_scan():
    assert list(agents.lines(io.BytesIO(b'{"a":1}\n{"b":'))) == [{"a": 1}]
    with pytest.raises(ValueError):
        list(agents.lines(io.BytesIO(b'{"a":1}\n{"b":\n{"c":1}\n')))
    with pytest.raises(ValueError):
        list(agents.lines(io.BytesIO(b'{"a":1}\n{"b":\n')))


def test_adjacent_legacy_turns_keep_identical_text_but_exclude_internal_records():
    rows = [
        {"type": "response_item", "payload": {"type": "message", "role": "user", "content": ASK}},
        {
            "type": "response_item",
            "payload": {"type": "message", "role": "assistant", "content": ANSWER},
        },
        {
            "type": "response_item",
            "payload": {
                "type": "message",
                "role": "user",
                "content": "<tool_context>helper</tool_context>",
            },
        },
        {"type": "event_msg", "payload": {"type": "user_message", "message": ASK}},
        {
            "type": "event_msg",
            "payload": {"type": "user_message", "message": "<xml_tag>real prompt</xml_tag>"},
        },
    ]
    assert texts(agents.codex(stream(rows))) == [ASK, ANSWER, ASK, "<xml_tag>real prompt</xml_tag>"]
