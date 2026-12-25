"""Find words the author came back to. Runs only on prompts, entirely on device.

Counts describe literal occurrences, never inferred intent. A candidate must occur
on separate days in separate threads. Avoid paths, URLs, code, addresses, IDs and
very long words. Results stay in the private reader, not in a share image.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from math import log2

from .query import bounds

NOISE = re.compile(
    r"\x60{3}.*?(?:\x60{3}|$)|<[^>\n]+>|(?:https?://|www\.)\S+|\S*[\\/@=]\S*|[\w-]{26,}", re.DOTALL
)
WORDS = re.compile(
    r"(?<![\w.-])([a-zA-Z][a-zA-Z0-9+-]{2,23})(?![a-zA-Z0-9])|[\u3400-\u9fff]{2,}", re.ASCII
)
EN = set(
    """the and that this has have from just there their with your then each were but are
any how what why when where which can could would should make you please file files path task
context tool tools one two use using time new more here need read only start show next into
end for not about help write work via now like after before some way will name run add section
current out our get also other first see all data text system check repo project answer users
user local must request agent agents code session assistant attached return default type output
include content format source app under call ready main create update command follow instructions
message image terminal result model true false good use without don't change implement skill
skills markdown none json description goal action summary case status read-only required list
following input document provided available based team does looks each best instead""".split()
)
ZH_BOUNDARY = re.compile(
    r"(?:帮忙|帮我|看看|一下|一个|有没有|之前|继续|完成|使用|需要|怎么|怎么做|为了|感觉|可以|这里|里面|就是|觉得|现在|已经|不要|问题|处理|如果|然后|这个|这些|没有|是不是|是否|什么|进行|一下子|或者|还是|关于|要求|直接|时候|自己|以及|根据|看到|一下吧|其实|的话|目前|其他|什么样|相关|用户|今天|这样|注意|应该|为什么|开始|确认|知道|对应|如何|希望|给我|检查|本次|所有|一起|对于|只读|一下|执行|支持|一定|后面|[的这了个在把要就你我他它有是和没再也那着来去吗都用让很能呢把被做跟请为等到给从上按后下先看对将但比说想好啊吧该与多很会还只又或并能则在])"
)
ZH_IGNORE = set(
    "文件 路径 输入 输出 信息 当前 内容 一次 结果 返回 记录 上下文 任务 目前 事情 需要 进行 系统 分析 检查 执行 必须 工具 部分 具体 不是 只有 相关 之前 可能 继续 已经 时间 发生 重要 修改 最终 说明 通过 真实 之后 优先 保留 直接 确认 实际 验证 所以 另外 如果 一些 一样 明确 操作 影响 方式 特别 不要 场景 提交 之后 方案 这个 发现 不能 根据 里面 更新 其实 是否 确定 一下 时候 代码 设计 进一步 当前 改动 可以 建议 不用 使用 实现 一起 比较 体验 东西 有点 因为 完成 逻辑 例如 注意 需要 简单 主要 原因 项目 本地 回复 不同 现在 页面 情况 正常 条件 看到 清楚 之前 还是 前面 目前 感觉 这个功能 能够 比如 需求 功能 最好 以上 目标".split()
)


def terms(body):
    for match in WORDS.finditer(NOISE.sub(" ", body[:650])):
        if match[1]:
            word = match[1]
            if word.lower() not in EN and not any(c.isdigit() for c in word[1:]):
                yield word
        else:
            for chunk in ZH_BOUNDARY.split(match[0]):
                if 2 <= len(chunk) <= 7 and chunk not in ZH_IGNORE:
                    yield chunk


def echoes(db, year=0, source=""):
    start, end = bounds(year)
    query = """SELECT substr(m.body,1,650),m.at,t.source,m.tid,m.seq
        FROM messages m JOIN threads t USING(tid) WHERE t.relation='' AND t.auxiliary=0
        AND m.role='user' AND m.at>0 AND m.at>=? AND m.at<?"""
    if source:
        query += " AND t.source=?"
    rows = db.execute(
        query + " ORDER BY m.at,m.mid", (start, end, source) if source else (start, end)
    )
    bag = {}
    days = set()
    for body, at, src, tid, seq in rows:
        day = datetime.fromtimestamp(at / 1000).date()
        days.add(day)
        seen = set()
        for word in terms(body):
            key = word.lower()
            if key in seen:
                continue
            seen.add(key)
            if len(seen) > 32:
                break
            if key not in bag:
                if len(bag) > 45000:
                    continue
                bag[key] = {
                    "days": set(),
                    "threads": set(),
                    "sources": set(),
                    "months": Counter(),
                    "case": Counter(),
                    "first": (day, tid, seq),
                    "last": None,
                    "gap": 0,
                }
            info = bag[key]
            info["days"].add(day)
            info["threads"].add(tid)
            info["sources"].add(src)
            info["months"][day.isoformat()[:7]] += 1
            info["case"][word] += 1
            if info["last"]:
                info["gap"] = max(info["gap"], (day - info["last"][0]).days)
            info["last"] = (day, tid, seq)
    result = []
    for info in bag.values():
        n = len(info["days"])
        count = len(info["threads"])
        if n < 2 or count < 2 or (len(days) > 20 and n > len(days) * 0.84):
            continue
        first, last = info["first"], info["last"]
        word = info["case"].most_common(1)[0][0]
        bonus = (
            1.18
            if (word.isascii() and not word.islower()) or (not word.isascii() and len(word) >= 3)
            else 1
        )
        weight = (n**0.55) * (1 + log2(count + 1) / 5) * (1 + len(info["sources"]) / 8) * bonus
        result.append(
            (
                weight,
                {
                    "word": word,
                    "days": n,
                    "threads": count,
                    "months": dict(info["months"]),
                    "sources": sorted(info["sources"]),
                    "gap": info["gap"],
                    "start": {"day": str(first[0]), "id": first[1], "seq": first[2]},
                    "end": {"day": str(last[0]), "id": last[1], "seq": last[2]},
                },
            )
        )
    result.sort(key=lambda row: row[0], reverse=True)
    return [r for _, r in result[:16]]
