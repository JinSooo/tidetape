"""A reproducible fictional archive. No user files or accounts are queried."""

from __future__ import annotations

import random
from datetime import datetime, timedelta

from .model import Thread
from .store import reconcile, replace

# Original miniature conversations about a coastal field station.
STORIES = [
    (
        "The lighthouse field guide",
        "How do I identify a lighthouse from its flashes?",
        "Record the color, the length of a full cycle and the pattern inside it. A chart might show **Fl(3) 15s**. That means three flashes repeat every 15 seconds.",
    ),
    (
        "A tide clock for the harbor",
        "How can we show the tide on a small screen?",
        "Try a single curve with the next high water marked. Pair it with the time in the harbor's time zone.\n\n- Keep the current height legible\n- Mark the last observation\n- Show units beside the number",
    ),
    (
        "鲸歌的频谱",
        "如何把鲸歌画成能读懂的频谱图？",
        "让时间从左到右流动，频率从低到高排列。用亮度表示声音的强弱。选取一段背景海浪，与鲸歌放在同一量程下比较。",
    ),
    (
        "Identifying the call of a tern",
        "What makes a tern easy to recognize in flight?",
        "Look for the forked tail and long, angled wings. A tern often hovers for a moment before diving. Try recording what you actually saw before looking up the name.",
    ),
    (
        "The kelp forest archive",
        "How should we catalog the kelp forest photographs?",
        "Give each site a stable code. Keep the original capture time and the photographer's notes together, then group repeat visits by site.\n\n```python\nvisits = sorted(frames, key=lambda frame: frame.taken_at)\n```",
    ),
    (
        "Sketching a moonrise",
        "How do we plan a moonrise photo over the breakwater?",
        "Scout a sightline in daylight. Leave enough room for a reflection, and take a second exposure for detail in the moon.",
    ),
    (
        "为海岛做一本植物志",
        "怎样给海岛植物志安排目录？",
        "可以按照一次散步的路线来组织，从沙滩、礁石到山坡。每一页都附上采集月份和观察点，读者下次登岛就能找到同一株植物。",
    ),
    (
        "A map of migrating whales",
        "What is a clear way to map migrating whales?",
        "Use one thin line for each tagged animal and a small dot for each observation. Leave a gap where observations stop. A straight line across a gap suggests a route we did not observe.",
    ),
    (
        "Restoring a hydrophone recording",
        "How can I compare hydrophone recordings from two days?",
        "Start with matched time windows and the same gain. Listen to each clip, then inspect the spectrogram for stable tones that might come from the equipment.",
    ),
    (
        "Harbor notes in SQLite",
        "Can SQLite store a month of harbor readings?",
        "Yes. Index the station and observation time together.\n\n```sql\nCREATE INDEX by_time ON readings (station, observed_at);\n```\n\nKeep the raw unit on each row.",
    ),
]
MODELS = [
    ("codex", "gpt-5.4"),
    ("claude-code", "claude-opus-4-6"),
    ("chatgpt", "gpt-5.4"),
    ("gemini", "Gemini 3 Pro"),
    ("cursor", "claude-sonnet-4-6"),
    ("opencode", "Qwen3 Coder"),
    ("claude", "claude-sonnet-4-6"),
]
FOLLOW = [
    (
        "What would you put in the field notes?",
        "Date, place, weather and a short description. Reserve a line for the next visit.",
    ),
    (
        "Can you give me a smaller first experiment?",
        "Try one observation at the same time on three consecutive days. Review the result before adding a second variable.",
    ),
    (
        "How do I explain the uncertainty?",
        "Say what was measured, what was estimated, and which observations would change your interpretation.",
    ),
    (
        "怎么把这次观察讲给小朋友听？",
        "先让孩子猜一猜下一次会发生什么，再一起看看当天的记录。把猜想和看到的现象分别写下来。",
    ),
    (
        "Which comparison is most useful?",
        "Start with the same location a month earlier. Mark anything that changed in the equipment or the weather.",
    ),
]


def fictional(year=2026):
    rng = random.Random(17)
    for day in range(355):
        dt = datetime(year, 1, 1) + timedelta(days=day)
        if rng.random() < (0.37 if dt.weekday() >= 5 else 0.16) and day not in (1, 353):
            continue
        for j in range(rng.choices([1, 2, 3, 4, 7], [5, 7, 5, 3, 2])[0]):
            source, model = rng.choices(MODELS, [29, 21, 17, 13, 10, 6, 4])[0]
            title, q, a = rng.choices(STORIES, [9, 11, 7, 5, 9, 5, 4, 8, 5, 7])[0]
            t = Thread(source, f"sample-{day}-{j}", title)
            clock = dt.replace(hour=int(rng.triangular(6, 24, 21)), minute=rng.randrange(59))
            extra = rng.randrange(1, 6)
            for user, reply in [(q, a)] + rng.sample(FOLLOW, extra):
                if clock.year != year:
                    break
                t.add("user", user, clock.timestamp(), model)
                clock += timedelta(seconds=rng.randrange(2, 39))
                t.add("assistant", reply, clock.timestamp(), model)
                if source in ("codex", "claude-code", "opencode", "cursor"):
                    t.measure(
                        clock.timestamp(),
                        rng.randrange(500, 105000),
                        rng.randrange(12),
                        int(rng.random() > 0.94),
                    )
                clock += timedelta(minutes=rng.randrange(1, 7))
            yield t


def load(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        replace(db, "demo", "sample", "1", fictional())
        reconcile(db)
