import json
import sqlite3

from tidetape.readers.databases import read

AT = "2026-01-01T12:00:00Z"


def row(source, db_path):
    before = db_path.read_bytes()
    ts = list(read(db_path, source))
    assert db_path.read_bytes() == before
    assert len(ts) == 1
    t = ts[0]
    assert [m.body for m in t.messages] == ["tide", "moon"]
    return t


def seed(path, sql):
    db = sqlite3.connect(path)
    db.executescript(sql)
    db.commit()
    db.close()


def test_t3_native_links(tmp_path):
    db = tmp_path / "statev2.sqlite"
    seed(
        db,
        """
    CREATE TABLE orchestration_v2_projection_threads(thread_id,title,created_at,payload_json,deleted_at);
    INSERT INTO orchestration_v2_projection_threads VALUES('1','Trip',0,'{}',NULL),('2','Gone',0,'{}','now');
    CREATE TABLE orchestration_v2_projection_messages(thread_id,role,created_at,run_id,payload_json);
    INSERT INTO orchestration_v2_projection_messages VALUES('1','user',1,'3','{"text":"tide"}'),('1','assistant',2,'3','{"text":"moon"}'),('2','user',3,'3','{"text":"hidden"}');
    CREATE TABLE orchestration_v2_projection_provider_threads(thread_id,payload_json);
    INSERT INTO orchestration_v2_projection_provider_threads VALUES('1','{"nativeThreadRef":{"nativeId":"native","driver":"claudeAgent"}}');
    CREATE TABLE orchestration_v2_projection_runs(run_id,payload_json);
    INSERT INTO orchestration_v2_projection_runs VALUES('3','{"modelSelection":{"model":"sonnet"}}');
    """,
    )
    t = row("t3", db)
    assert t.linked == [("claude-code", "native")]
    assert t.messages[0].model == "sonnet"
    seed(db, "DELETE FROM orchestration_v2_projection_messages")
    assert not any(t.messages for t in read(db, "t3"))


def test_t3_v1(tmp_path):
    db = tmp_path / "state.sqlite"
    seed(
        db,
        """
    CREATE TABLE projection_threads(thread_id,title,created_at,deleted_at);
    INSERT INTO projection_threads VALUES('old','Trip',0,NULL);
    CREATE TABLE projection_thread_messages(thread_id,role,created_at,text);
    INSERT INTO projection_thread_messages VALUES('old','user',1,'tide'),('old','assistant',2,'moon');
    """,
    )
    row("t3", db)


def test_cursor(tmp_path):
    db = tmp_path / "state.vscdb"
    seed(
        db,
        """
    CREATE TABLE cursorDiskKV(key,value);
    INSERT INTO cursorDiskKV VALUES
    ('unrelated','ignore'),
    ('composerData:c','{"name":"Trip","fullConversationHeadersOnly":[{"bubbleId":"a"},{"bubbleId":"b"}]}'),
    ('bubbleId:c:b','{"text":"moon","type":2,"tokenCount":{"inputTokens":80,"outputTokens":15}}'),
    ('bubbleId:c:a','{"text":"tide","type":1}');
    """,
    )
    t = row("cursor", db)
    assert t.usage[0].tokens == 95


def test_opencode(tmp_path):
    db = tmp_path / "opencode.db"
    seed(
        db,
        """
    CREATE TABLE session(id,title,time_created,parent_id);
    INSERT INTO session VALUES('s','Test',0,NULL);
    CREATE TABLE message(id,session_id,time_created,data);
    INSERT INTO message VALUES('a','s',1,'{"role":"user"}'),('b','s',2,'{"role":"assistant","tokens":{"input":8,"output":2}}');
    CREATE TABLE part(id,session_id,message_id,time_created,data);
    INSERT INTO part VALUES('p','s','a',1,'{"text":"tide","type":"text"}'),('q','s','b',2,'{"type":"reasoning","text":"ignore"}'),
    ('r','s','b',3,'{"text":"moon","type":"text"}'),('t','s','b',4,'{"type":"tool"}');
    """,
    )
    t = row("opencode", db)
    assert t.usage[0].tokens == 10 and t.usage[0].tools == 1


def test_goose(tmp_path):
    db = tmp_path / "sessions.db"
    seed(
        db,
        """
    CREATE TABLE sessions(id,name,created_at);
    INSERT INTO sessions VALUES('s','Sample',0);
    CREATE TABLE messages(id,session_id,role,content_json,created_timestamp,user_visible);
    INSERT INTO messages VALUES('1','s','user','[{"type":"text","text":"tide"}]',1,1),
    ('2','s','assistant','[{"type":"text","text":"moon"}]',2,1),
    ('3','s','assistant','[{"type":"text","text":"hidden"}]',3,0);
    """,
    )
    row("goose", db)


def test_zed(tmp_path):
    path = tmp_path / "threads.db"
    seed(path, "CREATE TABLE threads(id,summary,updated_at,data_type,data BLOB);")
    db = sqlite3.connect(path)
    raw = json.dumps(
        {
            "messages": [
                {"User": {"content": [{"Text": "tide"}]}},
                {"Agent": {"content": [{"Thinking": "hidden"}, {"Text": "moon"}]}},
            ]
        }
    ).encode()
    try:
        from compression import zstd

        payload = zstd.compress(raw)
    except ImportError:
        import zstandard

        payload = zstandard.ZstdCompressor().compress(raw)
    db.execute("insert into threads values(?,?,?,?,?)", ("1", "Trip", AT, "zstd", payload))
    db.commit()
    db.close()
    row("zed", path)


def test_antigravity_text_index(tmp_path):
    path = tmp_path / "conversation_summaries.db"
    seed(
        path,
        """
    CREATE TABLE conversation_summaries(conversation_id,title,last_modified_time,parent_conversation_id);
    INSERT INTO conversation_summaries VALUES('s','A',0,NULL);
    CREATE TABLE conversations_fts(conversation_id,user_body,agent_body,user_step_byte_offsets,agent_step_byte_offsets,chunk_index);
    INSERT INTO conversations_fts VALUES('s','tide','moon','[[0,0]]','[[1,0]]',0);
    """,
    )
    t = row("antigravity", path)
    assert t.messages[0].at == 0
