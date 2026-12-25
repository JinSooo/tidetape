"""Private SQLite index. Sources are immutable inputs and stay outside this directory."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from . import discovery, imports
from .model import LABELS, Thread, digest
from .readers.agents import codec

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(
 fid TEXT PRIMARY KEY, source TEXT NOT NULL, manual INTEGER NOT NULL,
 version TEXT NOT NULL, scanned INTEGER NOT NULL, name TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS threads(
 tid TEXT PRIMARY KEY, fid TEXT NOT NULL REFERENCES files ON DELETE CASCADE,
 source TEXT NOT NULL, native TEXT NOT NULL, title TEXT NOT NULL,
 auxiliary INTEGER NOT NULL, date INTEGER NOT NULL, first INTEGER NOT NULL, last INTEGER NOT NULL,
 prompts INTEGER NOT NULL, replies INTEGER NOT NULL,
 owner TEXT NOT NULL, relation TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS by_file ON threads(fid);
CREATE INDEX IF NOT EXISTS recent ON threads(last DESC);
CREATE INDEX IF NOT EXISTS by_owner ON threads(owner);
CREATE TABLE IF NOT EXISTS messages(
 mid INTEGER PRIMARY KEY, tid TEXT NOT NULL REFERENCES threads ON DELETE CASCADE,
 seq INTEGER NOT NULL, role TEXT NOT NULL, body TEXT NOT NULL, at INTEGER NOT NULL,
 model TEXT NOT NULL, UNIQUE(tid,seq)
);
CREATE INDEX IF NOT EXISTS by_time ON messages(at);
CREATE TABLE IF NOT EXISTS usage(
 tid TEXT NOT NULL REFERENCES threads ON DELETE CASCADE,
 at INTEGER NOT NULL, tokens INTEGER NOT NULL, tools INTEGER NOT NULL, agents INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS by_thread ON usage(tid);
CREATE TABLE IF NOT EXISTS fingerprints(
 tid TEXT PRIMARY KEY REFERENCES threads ON DELETE CASCADE, checksum TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS links(
 tid TEXT NOT NULL REFERENCES threads ON DELETE CASCADE,
 source TEXT NOT NULL, native TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS by_parent ON links(tid);
"""
SEARCH = """
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(
 body,content='messages',content_rowid='mid',tokenize='trigram',detail='none'
);
DROP TRIGGER IF EXISTS searchable;
CREATE TRIGGER IF NOT EXISTS unsearchable AFTER DELETE ON messages BEGIN
 INSERT INTO search(search,rowid,body) VALUES('delete',old.mid,old.body);
END;
"""


class EmptyImport(ValueError):
    pass


def connect(root: Path):
    db = sqlite3.connect(root / "archive.sqlite3", timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA cache_size=-32768")
    return db


def initialize(root: Path):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(connect(root)) as db:
        if os.name != "nt":
            (root / "archive.sqlite3").chmod(0o600)
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        try:
            existing = has_search(db)
            db.executescript(SEARCH)
            if not existing:
                db.execute("INSERT INTO search(search) VALUES('rebuild')")
        except sqlite3.OperationalError as e:
            if "no such" not in str(e):
                raise
        db.commit()


def has_search(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='search'").fetchone())


def canonical(source, native):
    return ("claude-code" if source == "claude-desktop" else source, native)


def reconcile(db):
    """Link copies by durable IDs. Never merge on the text of a short or common question."""
    chosen = {}
    changes = {}
    for (
        tid,
        src,
        native,
    ) in db.execute("""SELECT tid,t.source,native FROM threads t JOIN files f USING(fid)
          ORDER BY prompts+replies DESC, last DESC, f.manual, tid"""):
        key = canonical(src, native)
        winner = chosen.setdefault(key, tid)
        if winner != tid:
            changes[tid] = (winner, "copy")
    # Keep the direct winner on a copy, even if that winner is itself linked.
    # This lets every device contribute provider links and missing counters.
    for parent, src, native in db.execute("""SELECT t.native,l.source,l.native
           FROM links l JOIN threads t USING(tid)
           WHERE t.source='t3' AND (t.prompts>0 OR t.auxiliary)
           ORDER BY t.auxiliary,t.prompts DESC,t.tid"""):
        child = chosen.get(canonical(src, native))
        if child and src in ("codex", "claude-code", "antigravity"):
            changes.setdefault(child, (chosen["t3", parent], "linked"))
    db.execute("UPDATE threads SET owner=tid, relation='' WHERE owner!=tid")
    db.executemany(
        "UPDATE threads SET owner=?,relation=? WHERE tid=?",
        ((owner, why, k) for k, (owner, why) in changes.items()),
    )


def counter_sources(db):
    """Choose one timeline per metric across copies, independent of the text winner.

    Picking the largest whole counter avoids summing overlapping snapshots. Retain
    the original records so removing a source also removes its contributions.
    """
    groups = {}
    for winner, copy in db.execute("SELECT owner,tid FROM threads WHERE relation='copy'"):
        groups.setdefault(winner, [winner]).append(copy)
    selected = {}
    for winner, ids in groups.items():
        scores = {}
        for tid in ids:
            scores[tid] = db.execute(
                """SELECT coalesce(sum(tokens),0),coalesce(sum(tools),0),
                coalesce(sum(agents),0),max(at) FROM usage WHERE tid=?""",
                (tid,),
            ).fetchone()
        selected[winner] = tuple(
            max(ids, key=lambda s: (scores[s][i], scores[s][3] or 0, s)) for i in range(3)
        )
    return selected


def export_usage(db, choices):
    for origin in sorted(set(choices)):
        for row in db.execute(
            "SELECT at,tokens,tools,agents FROM usage WHERE tid=? ORDER BY at,rowid", (origin,)
        ):
            values = {
                key: row[key] if origin == src else 0
                for key, src in zip(("tokens", "tools", "agents"), choices, strict=True)
            }
            if any(values.values()):
                yield {"at": row["at"], **values}


def save(db, fid, t: Thread, previous=None):
    if not t.messages:
        return False
    t.normalize()
    if t.local_id:
        t.native = digest("local", fid, t.native)
        t.local_id = False
    tid = digest(fid, t.source, t.native)
    dates = [m.at for m in t.messages if m.at]
    last = max(dates, default=t.date)
    if previous is not None:
        previous.discard(tid)
        checksum = hashlib.sha256(repr(t).encode()).hexdigest()
        if db.execute(
            "SELECT 1 FROM fingerprints WHERE tid=? AND checksum=?", (tid, checksum)
        ).fetchone():
            return True
        db.execute("DELETE FROM threads WHERE tid=?", (tid,))
    else:
        # A multi-part export can repeat one conversation ID across shards.
        # Delete explicitly so FTS delete triggers fire on every SQLite build.
        existing = db.execute(
            "SELECT prompts+replies,last FROM threads WHERE tid=?", (tid,)
        ).fetchone()
        if existing and tuple(existing) > (len(t.messages), last):
            return False
        if existing:
            db.execute("DELETE FROM threads WHERE tid=?", (tid,))
    prompts = sum(m.role == "user" for m in t.messages)
    db.execute(
        """INSERT INTO threads
       (tid,fid,source,native,title,auxiliary,date,first,last,prompts,replies,owner)
       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            tid,
            fid,
            t.source,
            t.native,
            t.title,
            t.auxiliary,
            t.date,
            min(dates, default=t.date),
            last,
            prompts,
            len(t.messages) - prompts,
            tid,
        ),
    )
    db.executemany(
        "INSERT INTO messages(tid,seq,role,body,at,model) VALUES(?,?,?,?,?,?)",
        ((tid, i, m.role, m.body, m.at, m.model) for i, m in enumerate(t.messages)),
    )
    if has_search(db):
        db.execute(
            "INSERT INTO search(rowid,body) SELECT mid,body FROM messages WHERE tid=?", (tid,)
        )
    if previous is not None:
        db.execute("INSERT INTO fingerprints VALUES(?,?)", (tid, checksum))
    db.executemany(
        "INSERT INTO usage VALUES(?,?,?,?,?)",
        ((tid, u.at, u.tokens, u.tools, u.agents) for u in t.usage),
    )
    db.executemany(
        "INSERT INTO links VALUES(?,?,?)", ((tid, *canonical(s, n)) for s, n in set(t.linked))
    )
    return True


def replace(db, fid, source, version, threads, manual=False, name=""):
    # The caller supplies an outer transaction. One broken file cannot erase its old copy.
    db.execute("SAVEPOINT one_input")
    try:
        previous = None
        if not manual and source in ("t3", "cursor", "antigravity", "opencode", "goose", "zed"):
            previous = {r[0] for r in db.execute("SELECT tid FROM threads WHERE fid=?", (fid,))}
        else:
            db.execute("DELETE FROM files WHERE fid=?", (fid,))
        db.execute(
            """INSERT INTO files VALUES(?,?,?,?,?,?) ON CONFLICT(fid)
        DO UPDATE SET version=excluded.version,scanned=excluded.scanned,source=excluded.source,name=excluded.name""",
            (fid, source, manual, version, int(time.time() * 1000), name),
        )
        for t in threads:
            save(db, fid, t, previous)
        if previous:
            db.executemany("DELETE FROM threads WHERE tid=?", [(k,) for k in previous])
        count = db.execute("SELECT count(*) FROM threads WHERE fid=?", (fid,)).fetchone()[0]
        if manual and not count:
            raise EmptyImport("No recognized messages")
        db.execute("RELEASE one_input")
        return count
    except BaseException:
        db.execute("ROLLBACK TO one_input")
        db.execute("RELEASE one_input")
        raise


def ingest(db, path: Path, name="", source="other"):
    checksum = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1024 * 1024):
            checksum.update(block)
    fid = digest("import", checksum.hexdigest())
    filename = name or path.name
    with db:
        db.execute("BEGIN IMMEDIATE")
        total = replace(
            db, fid, source, "1", imports.read(path, filename, source), True, filename[:160]
        )
        reconcile(db)
    return total


def scan(db, selected=None, progress=None, home=None, env=None, force=False):
    """Commit batches so a restart can reuse completed work. Only reconcile successful scans."""
    sources = list(discovery.discover(home, env))
    if selected is not None:
        sources = [item for item in sources if item.source in selected]
    desktop = (
        discovery.desktop_sessions(home, env)
        if any(s.source == "claude-code" for s in sources)
        else {}
    )
    prior = {r[0]: r[1] for r in db.execute("SELECT fid,version FROM files WHERE manual=0")}
    jobs = []
    failures = Counter()
    seen = set()
    for item in sources:
        seen.add(item.identity)
        try:
            version = item.version(desktop)
            if force or version != prior.get(item.identity):
                jobs.append((item, version))
        except OSError:
            failures[item.source] += 1
    changed = 0
    total = len(jobs)

    def report(i, source=""):
        if progress:
            progress(
                {
                    "done": i,
                    "total": total,
                    "source": source,
                    "updated": changed,
                    "errors": dict(failures),
                }
            )

    report(0)
    with db:
        db.execute("BEGIN IMMEDIATE")
        for i, (item, version) in enumerate(jobs):
            report(i, item.source)
            try:
                replace(
                    db,
                    item.identity,
                    item.source,
                    version,
                    item.read(desktop, strict=item.identity in prior),
                )
                changed += 1
            except (
                OSError,
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                AttributeError,
                RecursionError,
                EOFError,
                codec.ZstdError,
                sqlite3.DatabaseError,
            ) as e:
                if isinstance(e, sqlite3.Error) and any(
                    s in str(e).lower()
                    for s in ("disk is full", "disk i/o", "malformed database schema")
                ):
                    raise
                failures[item.source] += 1
            if (i + 1) % 75 == 0:
                reconcile(db)
                db.commit()
                db.execute("BEGIN IMMEDIATE")
        # If a store was moved or is unmounted, keep its last snapshot until explicitly removed.
        current = {s.source for s in sources}
        for fid, src in db.execute("SELECT fid,source FROM files WHERE manual=0").fetchall():
            if src in current and src not in failures and fid not in seen:
                db.execute("DELETE FROM files WHERE fid=?", (fid,))
        reconcile(db)
    report(total)
    return {"files": len(sources), "updated": changed, "errors": dict(failures)}


def sources(db, home=None, env=None):
    found = Counter(item.source for item in discovery.discover(home, env))
    indexed = {
        r[0]: dict(r)
        for r in db.execute("""SELECT f.source,max(f.scanned) AS scanned,count(distinct f.fid) AS files,
                count(t.tid) AS threads FROM files f LEFT JOIN threads t USING(fid) WHERE NOT manual GROUP BY f.source""")
    }
    imported = [
        dict(r)
        for r in db.execute("""SELECT f.fid,f.name,f.scanned,count(t.tid) AS threads
            FROM files f LEFT JOIN threads t USING(fid) WHERE manual GROUP BY f.fid ORDER BY scanned DESC""")
    ]
    local = [
        {"source": s, "found": found[s], **indexed.get(s, {})}
        for s in sorted(set(found) | set(indexed))
    ]
    return {"local": local, "imports": imported, "labels": LABELS}


def remove(db, key, manual):
    # No path operations. Delete only the chosen subset of the secondary index.
    with db:
        if manual:
            db.execute("DELETE FROM files WHERE manual=1 AND fid=?", (key,))
        else:
            db.execute("DELETE FROM files WHERE manual=0 AND source=?", (key,))
        reconcile(db)


def portable(db):
    """One normalized conversation per line. This is private, full-text data."""
    selected = counter_sources(db)
    for r in db.execute("SELECT * FROM threads WHERE relation!='copy' ORDER BY tid"):
        tid = r["tid"]
        obj = {
            "tidetape": 1,
            "source": r["source"],
            "id": r["native"],
            "title": r["title"],
            "timestamp": r["date"],
            "auxiliary": bool(r["auxiliary"]),
            "messages": [
                dict(x)
                for x in db.execute(
                    "SELECT role,body AS text,at AS timestamp,model FROM messages WHERE tid=? ORDER BY seq",
                    (tid,),
                )
            ],
            "measurements": list(export_usage(db, selected.get(tid, (tid,) * 3))),
            "linked": [
                list(x)
                for x in db.execute(
                    """SELECT DISTINCT l.source,l.native FROM links l
                    JOIN threads t USING(tid) WHERE t.tid=? OR (t.owner=? AND t.relation='copy')
                    ORDER BY l.source,l.native""",
                    (tid, tid),
                )
            ],
        }
        yield json.dumps(obj, ensure_ascii=False) + "\n"
