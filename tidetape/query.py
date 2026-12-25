"""Archive queries. Calendar boundaries follow the machine's local time, including DST."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from .store import counter_sources, has_search


def bounds(year=0, day="", before="", after=""):
    if day:
        start = date.fromisoformat(day)
        end = start + timedelta(days=1)
    elif before or after:
        start = date.fromisoformat(after or "2000-01-01")
        end = date.fromisoformat(before or "2099-12-31") + timedelta(days=1)
    elif year:
        year = int(year)
        if year < 2000 or year > 2099:
            raise ValueError("Year out of range")
        start = date(year, 1, 1)
        end = date(year + 1, 1, 1)
    else:
        return 0, 10**14
    if start >= end or start.year < 2000 or end.year > 2100:
        raise ValueError("Invalid range")
    return tuple(
        int(datetime.combine(d, datetime.min.time()).timestamp() * 1000) for d in (start, end)
    )


def ranked(counter, limit=None):
    return [{"name": name, "n": n} for name, n in counter.most_common(limit)]


def summary(db, year=0, source=""):
    start, end = bounds(year)
    src_clause = " AND t.source=?" if source else ""
    args = (source,) if source else ()
    main = "t.relation='' AND t.auxiliary=0" + src_clause
    counts = Counter()
    days = Counter()
    by_source = Counter()
    models = Counter()
    thread_prompts = Counter()
    thread_days = defaultdict(set)
    unique = set()
    years = set()
    hours = [0] * 24
    weekdays = [0] * 7
    first = last = None
    first_id = ""
    first_seq = 0
    thread_starts = {}
    # Both the story and chart are built from prompt times, never file mtimes.
    for m in db.execute(
        f"""SELECT m.tid,t.source,m.at,m.role,m.model,m.seq FROM threads t
             JOIN messages m ON t.tid=m.tid WHERE {main} ORDER BY m.at,m.mid""",
        args,
    ):
        tid, src, at, role, model, seq = m
        dt = datetime.fromtimestamp(at / 1000) if at else None
        if dt:
            years.add(dt.year)
        if not dt and role == "user":
            counts["undatedTotal"] += 1
        if not (start <= at < end):
            continue
        unique.add(tid)
        if role == "assistant":
            counts["replies"] += 1
            continue
        counts["prompts"] += 1
        by_source[src] += 1
        if model:
            models[model] += 1
        thread_prompts[tid] += 1
        thread_starts.setdefault(tid, seq)
        if not dt:
            counts["undated"] += 1
            continue
        day = dt.date()
        if not first:
            first = day
            first_id = tid
            first_seq = seq
        last = day
        days[day] += 1
        hours[dt.hour] += 1
        weekdays[day.weekday()] += 1
        thread_days[tid].add(day)
    # Usage timestamps can fall in the next year. Keep those counters, but
    # measure coverage only among conversations with messages in this period.
    use = [0, 0, 0]
    measured = set()
    selected = counter_sources(db)
    for tid, primary_id, origin, *values in db.execute(
        f"""SELECT t.tid,c.tid,src.tid,sum(u.tokens),sum(u.tools),sum(u.agents)
        FROM threads t JOIN threads c ON c.owner=t.tid
        JOIN threads src ON src.tid=c.tid OR (src.owner=c.tid AND src.relation='copy')
        JOIN usage u ON u.tid=src.tid
        WHERE {main} AND c.relation!='copy' AND c.auxiliary=0 AND u.at>=? AND u.at<?
        GROUP BY t.tid,c.tid,src.tid""",
        (*args, start, end),
    ):
        choices = selected.get(primary_id)
        for i, value in enumerate(values):
            if choices and choices[i] != origin:
                continue
            use[i] += value
            if i == 0 and value and tid in unique:
                measured.add(tid)
    run = best = 0
    best_end = prev = None
    for day in days:
        run = run + 1 if prev and day - prev == timedelta(days=1) else 1
        if run > best:
            best = run
            best_end = day
        prev = day
    peak = days.most_common(1)
    most = thread_prompts.most_common(1)
    longest = None
    if most:
        tid, n = most[0]
        longest = {"id": tid, "seq": thread_starts[tid], "n": n, "days": len(thread_days[tid])}
    # The inventory is global, so filters can always be reset without a rescan.
    inventory = [
        dict(row)
        for row in db.execute("""SELECT source,count(*) AS n,max(last) AS latest,sum(prompts) AS prompts
        FROM threads WHERE relation='' AND auxiliary=0 GROUP BY source ORDER BY prompts DESC""")
    ]
    excluded = dict(
        db.execute("""SELECT sum(relation='linked') AS linked,sum(relation='copy') AS copies,
               sum(auxiliary=1 AND relation='') AS auxiliary FROM threads""").fetchone()
    )
    return {
        "years": sorted(years, reverse=True),
        "inventory": inventory,
        "excluded": {k: v or 0 for k, v in excluded.items()},
        "year": int(year or 0),
        "threads": len(unique),
        "prompts": counts["prompts"],
        "replies": counts["replies"],
        "undated": counts["undated"],
        "undatedTotal": counts["undatedTotal"],
        "active": len(days),
        "streak": best,
        "streakEnd": str(best_end or ""),
        "peak": str(peak[0][0]) if peak else "",
        "peakN": peak[0][1] if peak else 0,
        "first": str(first or ""),
        "firstId": first_id,
        "firstSeq": first_seq,
        "last": str(last or ""),
        "dates": {d.isoformat(): n for d, n in days.items()},
        "hours": hours,
        "weekdays": weekdays,
        "longest": longest,
        "sources": ranked(by_source),
        "models": ranked(models, 100),
        "modelCount": len(models),
        "modeled": sum(models.values()),
        "tokens": use[0] or 0,
        "tools": use[1] or 0,
        "agents": use[2] or 0,
        "measured": len(measured),
    }


def escape_like(q):
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def search(
    db,
    q="",
    source="",
    year=0,
    day="",
    after="",
    before="",
    role="",
    model="",
    offset=0,
    extra=False,
    limit=40,
):
    q = q.strip()[:240]
    size = min(100, max(1, int(limit)))
    start, end = bounds(year, day, before, after)
    params = {
        "start": start,
        "end": end,
        "q": escape_like(q),
        "source": source,
        "role": role,
        "model": model,
        "limit": size + 1,
        "offset": max(0, int(offset)),
    }
    thread = [] if extra else ["t.relation=''", "t.auxiliary=0"]
    if source:
        thread.append("t.source=:source")
    cond = []
    if role:
        cond.append("m.role=:role")
    if model:
        cond.append("m.model=:model")
    if start:
        cond += ["m.at>=:start", "m.at<:end"]
    if q:
        # Trigram LIKE narrows long substring searches. Verify literal %, _ and \\ with ESCAPE.
        body = r"m.body LIKE :q ESCAPE '\'"
        if len(q) >= 3 and not re.search(r"[%_\\]", q) and has_search(db):
            body = "m.mid IN (SELECT rowid FROM search WHERE body LIKE :q)"
        if not role and not model:
            cond.append("(" + body + r" OR t.title LIKE :q ESCAPE '\')")
        else:
            cond.append(body)
    where = " AND ".join(thread) or "1"
    if cond:
        hit = r"min(CASE WHEN m.body LIKE :q ESCAPE '\' THEN m.seq END)" if q else "min(m.seq)"
        sql = f"""SELECT t.tid AS id,t.title,t.source,t.first,t.last,t.prompts,t.replies,t.auxiliary,t.relation,
           max(m.at) AS matched,
           {hit} AS hit,
           min(m.seq) AS earliest FROM threads t JOIN messages m USING(tid)
           WHERE {where} AND {" AND ".join(cond)}
           GROUP BY t.tid ORDER BY matched DESC,t.tid LIMIT :limit OFFSET :offset"""
    else:
        sql = f"""SELECT t.tid AS id,t.title,t.source,t.first,t.last,t.prompts,t.replies,t.auxiliary,t.relation,
           t.last AS matched,NULL AS hit,0 AS earliest FROM threads t
           WHERE {where} ORDER BY t.last DESC,t.tid LIMIT :limit OFFSET :offset"""
    rows = db.execute(sql, params).fetchall()
    result = []
    for row in rows[:size]:
        v = dict(row)
        seq = row["hit"] if row["hit"] is not None else row["earliest"]
        m = db.execute(
            "SELECT body,role FROM messages WHERE tid=? AND seq=?", (row["id"], seq)
        ).fetchone()
        if not m:
            continue
        body = m["body"]
        pos = max(0, body.lower().find(q.lower()) - 42) if q else 0
        v.update({"excerpt": body[pos : pos + 230], "role": m["role"], "hit": seq})
        result.append(v)
    return {"items": result, "more": len(rows) > size}


def thread(
    db, tid, offset=0, limit=80, q="", role="", model="", year=0, day="", after="", before=""
):
    size = min(max(1, int(limit)), 200)
    offset = max(int(offset), 0)
    row = db.execute(
        """SELECT tid AS id,owner,title,source,first,last,prompts,replies,auxiliary,relation
                     FROM threads WHERE tid=?""",
        (tid,),
    ).fetchone()
    if not row:
        raise KeyError("Conversation missing")
    links = [
        dict(r)
        for r in db.execute(
            """SELECT tid AS id,source,relation FROM threads
            WHERE owner=(SELECT owner FROM threads WHERE tid=?) AND tid!=? AND relation!='copy'""",
            (row["owner"], tid),
        )
    ]
    msgs = [
        dict(r)
        for r in db.execute(
            "SELECT seq,role,at,body,model FROM messages WHERE tid=? AND seq>=? ORDER BY seq LIMIT ?",
            (tid, offset, size),
        )
    ]
    matches = []
    if q := q.strip()[:240]:
        start, end = bounds(year, day, before, after)
        matches = [
            r[0]
            for r in db.execute(
                r"""SELECT seq FROM messages WHERE tid=? AND at>=? AND at<?
            AND (?='' OR role=?) AND (?='' OR model=?) AND body LIKE ? ESCAPE '\'
            ORDER BY seq""",
                (tid, start, end, role, role, model, model, escape_like(q)),
            )
        ]
    return {**dict(row), "messages": msgs, "links": links, "matches": matches}


def facets(db):
    """Search facets cover the whole library, independently of the selected recap."""
    rows = db.execute("""SELECT DISTINCT cast(strftime('%Y',at/1000,'unixepoch','localtime') AS INTEGER)
        FROM messages WHERE at>0 ORDER BY 1 DESC""")
    years = [r[0] for r in rows if r[0]]
    models = [
        r[0]
        for r in db.execute(
            "SELECT DISTINCT model FROM messages WHERE model!='' ORDER BY model COLLATE NOCASE"
        )
    ]
    sources = [r[0] for r in db.execute("SELECT DISTINCT source FROM threads ORDER BY source")]
    return {"years": years, "models": models, "sources": sources}
