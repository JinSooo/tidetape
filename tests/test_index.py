import json
from contextlib import closing
from datetime import datetime

import pytest

from tidetape import demo, query, store
from tidetape.echoes import echoes
from tidetape.model import Thread


@pytest.fixture
def db(tmp_path):
    root = tmp_path / "db"
    store.initialize(root)
    with closing(store.connect(root)) as conn:
        yield conn


def when(year=2026, month=2, day=1, hour=13):
    return int(datetime(year, month, day, hour).timestamp() * 1000)


def add(db, threads, fid="local", source="other"):
    with db:
        db.execute("BEGIN")
        store.replace(db, fid, source, "1", threads)
        store.reconcile(db)


def conversation(source="codex", native="a"):
    t = Thread(source, native, "A quiet cove")
    t.add("user", "你好，珊瑚礁的色彩 100%_real", when())
    t.add("assistant", "A tide chart", when(hour=14), "model-a")
    t.measure(when(), 35, 4)
    return t


def test_literal_search_and_time_filter(db):
    t = conversation()
    t.add("user", "下一步的潮汐", when(2025))
    t.add("assistant", "finish", None)
    add(db, [t])
    for q in ("TIDE", "珊瑚礁", "你好", "礁", "%_", "%", "quiet"):
        res = query.search(db, q=q)
        assert len(res["items"]) == 1
    for q in ("100Z", "100%Z", "absent", "'OR 1=1"):
        assert not query.search(db, q=q)["items"]
    assert not query.search(db, q="TIDE", role="user")["items"]
    assert not query.search(db, q="TIDE", source="cursor")["items"]
    assert not query.search(db, q="下一步", year=2026)["items"]
    assert query.search(db, q="下一步", day="2025-02-01")["items"][0]["hit"] == 2
    assert query.search(db, q="TIDE", after="2026-02-01", before="2026-02-01")["items"]
    v = query.summary(db, 2026)
    assert v["prompts"] == v["replies"] == v["active"] == 1
    assert v["models"] == [{"name": "model-a", "n": 1}]
    assert v["years"] == [2026, 2025]
    assert v["hours"][13] == 1
    assert query.summary(db)["replies"] == 2


def test_streak_year_boundary_undated_ties(db):
    t = Thread("chatgpt", "first")
    for d in (when(2025, 12, 31), when(2026, 1, 1), when(2026, 1, 2), when(2026, 1, 2), 0):
        t.add("user", "day", d)
    add(db, [t])
    s = query.summary(db)
    assert s["streak"] == s["active"] == 3
    assert s["peak"] == "2026-01-02" and s["peakN"] == 2
    assert s["undated"] == 1 and s["prompts"] == 5 and s["longest"]["days"] == 3
    assert query.summary(db, 2026)["streak"] == 2
    assert query.summary(db, 2026)["undatedTotal"] == 1
    assert query.summary(db, 2026)["undated"] == 0
    assert query.summary(db, 2024)["prompts"] == 0


def test_identity_links_preserve_usage_and_all_records(db):
    native = conversation()
    parent = conversation("t3", "b")
    parent.usage = []
    parent.linked = [("codex", "a")]
    child = conversation("codex", "c")
    child.auxiliary = True
    add(db, [parent, native, child])
    add(db, [native], "backup")
    summary = query.summary(db)
    assert (summary["threads"], summary["tokens"], summary["prompts"]) == (1, 35, 1)
    assert summary["sources"] == [{"name": "t3", "n": 1}]
    assert summary["excluded"] == {"linked": 1, "copies": 1, "auxiliary": 1}
    assert query.summary(db, source="t3")["tools"] == 4
    assert query.summary(db, source="codex")["tokens"] == 0
    normal = query.search(db)
    assert len(normal["items"]) == 1
    assert len(query.search(db, extra=True)["items"]) == 4
    assert len(query.thread(db, normal["items"][0]["id"])["links"]) == 1
    store.remove(db, "other", False)
    assert query.summary(db)["threads"] == 0 and not query.search(db, q="tide")["items"]


def test_replacement_transaction_and_index_integrity(db):
    add(db, [conversation()], source="t3")
    c = conversation()
    c.messages[1].body = "A lighthouse"
    add(db, [c], source="t3")
    add(db, [c], source="t3")
    assert not query.search(db, "tide")["items"]
    assert len(query.search(db, "lighthouse")["items"]) == 1
    with pytest.raises(ValueError):
        add(db, [conversation(), conversation("nonsense")], source="t3")
    assert len(query.search(db, "lighthouse")["items"]) == 1
    if store.has_search(db):
        db.execute("INSERT INTO search(search,rank) VALUES('integrity-check',1)")


def test_incremental_selective_scan_and_remove(db, tmp_path):
    p = tmp_path / ".codex/sessions/2026/01/test.jsonl"
    p.parent.mkdir(parents=True)
    p.write_text(
        json.dumps({"type": "event_msg", "payload": {"type": "user_message", "message": "abc"}})
    )
    assert store.scan(db, ["cursor"], home=tmp_path, env={})["updated"] == 0
    assert store.scan(db, home=tmp_path, env={})["updated"] == 1
    assert store.scan(db, home=tmp_path, env={})["updated"] == 0
    assert query.search(db, q="abc")["items"]
    saved = p.read_bytes()
    store.remove(db, "codex", False)
    assert not query.search(db, q="abc")["items"]
    assert p.read_bytes() == saved


def test_cross_device_roundtrip(db, tmp_path):
    t = conversation()
    t.linked = [("antigravity", "test")]
    add(db, [t])
    path = tmp_path / "backup.jsonl"
    path.write_text("".join(store.portable(db)), encoding="utf8")
    assert store.ingest(db, path) == 1
    assert store.ingest(db, path) == 1
    assert query.summary(db)["tokens"] == 35
    assert len(store.sources(db, tmp_path, {})["imports"]) == 1
    store.remove(db, "other", False)
    assert query.summary(db)["tokens"] == 35
    assert query.summary(db)["threads"] == 1
    assert query.search(db, q="珊瑚礁")["items"]
    source = store.sources(db, tmp_path, {})["imports"][0]
    store.remove(db, source["fid"], True)
    assert path.exists() and not query.search(db, q="珊瑚礁")["items"]


def test_invalid_export_has_no_partial_records(db, tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('[{"messages":[{"role":"user","content":"Never committed"}]},oops]')
    with pytest.raises(ValueError):
        store.ingest(db, path)
    assert query.summary(db)["threads"] == 0
    path.write_text('{"arbitrary":"no conversation"}')
    with pytest.raises(store.EmptyImport):
        store.ingest(db, path)
    assert db.execute("select count(*) from files").fetchone()[0] == 0


def test_recurrence_uses_only_user_messages(db):
    threads = []
    for i in range(3):
        t = Thread("codex" if i else "claude", "x" + str(i))
        t.add("user", "Lighthouse 灯塔 https://test.invalid", when(day=i + 1))
        t.add("assistant", "Umbrella", when(day=i + 1))
        threads.append(t)
    add(db, threads)
    data = echoes(db)
    assert {item["word"] for item in data} == {"Lighthouse", "灯塔"}
    assert data[0]["days"] == 3 and data[0]["sources"] == ["claude", "codex"]
    assert data[0]["start"]["day"] == "2026-02-01"
    assert data[0]["end"]["day"] == "2026-02-03"


def test_pagination_and_demo_determinism(db):
    demo.load(db)
    s = query.summary(db, 2026)
    assert len(s["sources"]) == 7
    assert s["active"] == len(s["dates"])
    assert s["prompts"] == sum(s["hours"]) == sum(s["weekdays"])
    assert s["prompts"] == sum(row["n"] for row in s["sources"])
    pages = [query.search(db, offset=start, limit=5)["items"] for start in (0, 5)]
    assert len({r["id"] for page in pages for r in page}) == 10
    f = pages[0][0]
    assert query.thread(db, f["id"], offset=1, limit=1)["messages"][0]["seq"] == 1


def test_duplicate_ids_within_an_import_keep_more_complete_copy(db, tmp_path):
    p = tmp_path / "export.json"

    def chat(*texts):
        return {"id": "same", "messages": [{"role": "user", "content": x} for x in texts]}

    p.write_text(
        json.dumps(
            [
                chat("obsoletevalue"),
                chat("blue", "green"),
                chat("latest", "changed"),
                chat("partial"),
            ]
        )
    )
    assert store.ingest(db, p) == 1
    assert query.summary(db)["prompts"] == 2
    assert query.search(db, "latest")["items"]
    for w in ("obsoletevalue", "blue", "green", "partial"):
        assert not query.search(db, w)["items"]
    if store.has_search(db):
        db.execute("INSERT INTO search(search,rank) VALUES('integrity-check',1)")


def test_long_thread_year_jump_and_all_conversation_matches(db):
    t = Thread("other", "long")
    for i in range(43):
        t.add("user", "follow the lantern", when(2025 if i < 40 else 2026), "my-custom-model")
    t.add("assistant", "lantern response", when(2026))
    t.add("user", "undated lantern", None)
    add(db, [t])
    s = query.summary(db, 2026)
    assert s["firstSeq"] == s["longest"]["seq"] == 40
    assert query.facets(db) == {
        "models": ["my-custom-model"],
        "sources": ["other"],
        "years": [2026, 2025],
    }
    tid = s["firstId"]
    turn = query.thread(db, tid, offset=40, limit=2, q="LANtern", year=2026, role="user")
    assert turn["matches"] == [40, 41, 42] and len(turn["messages"]) == 2
    assert query.thread(db, tid, q="lantern")["matches"] == list(range(45))
    with pytest.raises(ValueError):
        query.bounds(after="2026-12-04", before="2026-12-03")


def test_damaged_log_retains_previous_copy_and_other_sources_continue(db, tmp_path):
    folder = tmp_path / ".codex/sessions"
    folder.mkdir(parents=True)
    file = folder / "first.jsonl"
    file.write_text(
        json.dumps({"type": "event_msg", "payload": {"type": "user_message", "message": "kept"}})
    )
    store.scan(db, home=tmp_path, env={})
    file.write_bytes(b'{"partly-written":')
    (folder / "broken.jsonl.zst").write_bytes(b"broken-frame")
    (folder / "second.jsonl").write_text(
        json.dumps({"type": "event_msg", "payload": {"type": "user_message", "message": "added"}})
    )
    report = store.scan(db, home=tmp_path, env={})
    assert report["errors"] == {"codex": 2}
    assert query.search(db, "kept")["items"] and query.search(db, "added")["items"]


def test_invalid_portable_file_is_atomic(db, tmp_path):
    f = tmp_path / "backup.jsonl"
    f.write_text(
        json.dumps(
            {"tidetape": 1, "id": "a", "messages": [{"role": "user", "content": "partial backup"}]}
        )
        + "\ninvalid"
    )
    with pytest.raises(ValueError):
        store.ingest(db, f)
    assert not query.search(db, "partial")["items"]


@pytest.mark.parametrize("tail", [b'{"type":\n{"type":"turn_context","payload":{}}\n', b'{"type":'])
def test_partial_corruption_never_replaces_an_earlier_snapshot(db, tmp_path, tail):
    file = tmp_path / ".codex/sessions/log.jsonl"
    file.parent.mkdir(parents=True)
    meta = b'{"type":"session_meta","payload":{"id":"s"}}\n'
    file.write_bytes(
        meta + b'{"type":"event_msg","payload":{"type":"user_message","message":"harbor"}}\n'
    )
    store.scan(db, home=tmp_path, env={})
    file.write_bytes(meta + tail)
    report = store.scan(db, home=tmp_path, env={})
    assert report["errors"] == {"codex": 1}
    assert query.search(db, "harbor")["items"]
    assert file.read_bytes() == meta + tail


def test_one_export_prefers_newer_of_equal_size(db, tmp_path):
    f = tmp_path / "shard.json"
    f.write_text(
        json.dumps(
            [
                {
                    "id": "same",
                    "messages": [{"role": "user", "content": label, "timestamp": when(y)}],
                }
                for label, y in (("new", 2026), ("old", 2025))
            ]
        )
    )
    assert store.ingest(db, f) == 1
    assert query.search(db, "new")["items"]
    assert not query.search(db, "old")["items"]


def test_generic_ids_scoped_to_input_survive_portable_roundtrip(db, tmp_path):
    for text in ("east", "west"):
        f = tmp_path / (text + ".json")
        f.write_text(json.dumps({"id": "1", "messages": [{"role": "user", "content": text}]}))
        store.ingest(db, f)
        store.ingest(db, f)
    assert query.summary(db)["threads"] == 2
    p = tmp_path / "move.jsonl"
    p.write_text("".join(store.portable(db)), encoding="utf8")
    assert store.ingest(db, p) == 2
    assert query.summary(db)["threads"] == 2
    for item in store.sources(db, tmp_path, {})["imports"]:
        if item["name"] != "move.jsonl":
            store.remove(db, item["fid"], True)
    assert query.search(db, "east")["items"] and query.search(db, "west")["items"]


def test_cross_device_measurements_links_and_auxiliary_ownership(db, tmp_path):
    parent = conversation("t3", "main")
    parent.usage = []
    parent.linked = [("codex", "a")]
    provider = conversation()
    provider.usage = []
    provider.measure(when(), 95)
    child = conversation("t3", "child")
    child.auxiliary = True
    child.linked = [("codex", "c")]
    extra = conversation("codex", "c")
    add(db, [parent, provider, child, extra], "device-a")
    parent.linked = []
    parent.add("user", "second", when(day=2))
    provider.usage = []
    provider.measure(when(), tools=2)
    provider.add("assistant", "extra", when(day=2))
    add(db, [parent, provider], "device-b")

    def check():
        s = query.summary(db)
        assert (s["threads"], s["prompts"], s["tokens"], s["tools"]) == (1, 2, 95, 2)
        assert s["excluded"]["linked"] == 2

    check()
    p = tmp_path / "merged.jsonl"
    p.write_text("".join(store.portable(db)), encoding="utf8")
    store.remove(db, "other", False)
    assert store.ingest(db, p) == 4
    check()
    assert store.ingest(db, p) == 4
    check()


def test_usage_coverage_counts_only_active_threads_in_the_year(db):
    a = Thread("other", "a")
    a.add("user", "last year", when(2025))
    a.measure(when(), 50)
    add(db, [a, conversation()])
    s = query.summary(db, 2026)
    assert (s["threads"], s["measured"], s["tokens"]) == (1, 1, 85)


@pytest.mark.parametrize("suffix", ["json", "zip"])
def test_invalid_cli_import_has_a_safe_error(tmp_path, suffix, monkeypatch):
    from tidetape.__main__ import main

    f = tmp_path / ("bad." + suffix)
    f.write_bytes(b'{"messages":')
    monkeypatch.setattr(
        "sys.argv", ["tidetape", "--data-dir", str(tmp_path / "db"), "import", str(f)]
    )
    with pytest.raises(SystemExit, match="Import failed"):
        main()
