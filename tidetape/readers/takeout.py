"""Read Gemini records inside a Takeout Activity page without loading any resources."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

from ..model import Thread, digest, stamp

# Activity exports can move the timestamp between header and content. An
# ambiguous zone is still a separator but cannot locate a message on a calendar.
_DATE = re.compile(
    r"([A-Za-z]{3,9}) (\d{1,2}),? (\d{4}),? (\d{1,2}):(\d{2}):(\d{2})(?: ([AP]M))? (.+)", re.I
)
_CN = re.compile(
    r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*([上下]午)?\s*(\d{1,2}):(\d{2}):(\d{2})\s*(.*)"
)
_OFFSET = re.compile(r"(?:UTC|GMT)?([+-])(\d{1,2})(?::?(\d\d))?", re.I)
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_ZONES = {
    "UTC": 0,
    "GMT": 0,
    "PDT": -7,
    "PST": -8,
    "MDT": -6,
    "MST": -7,
    "CDT": -5,
    "EDT": -4,
    "EST": -5,
    "JST": 9,
    "CEST": 2,
    "CET": 1,
}
_PROMPT = re.compile(
    r"^(?:Prompted|Asked|提示了?|提问|询问了?|已输入提示|提示词|プロンプト|Frage gestellt|Question posée)(?:\s+with)?(?:\s*[:：]\s*|\s+|$)",
    re.I,
)


def activity_time(line):
    line = " ".join(line.split())
    if m := _DATE.fullmatch(line):
        name, day, year, hour, minute, second, half, zone = m.groups()
        if name[:3].lower() not in _MONTHS:
            return None
        month = _MONTHS.index(name[:3].lower()) + 1
    elif m := _CN.fullmatch(line):
        year, month, day, half, hour, minute, second, zone = m.groups()
    else:
        return None
    if half:
        hour = int(hour) % 12 + (12 if half.upper() in ("PM", "下午") else 0)
    if zone.upper() in _ZONES:
        delta = timedelta(hours=_ZONES[zone.upper()])
    elif m := _OFFSET.fullmatch(zone):
        delta = timedelta(hours=int(m[2]), minutes=int(m[3] or 0)) * (1 if m[1] == "+" else -1)
    else:
        return 0
    try:
        return stamp(
            datetime(
                int(year),
                int(month),
                int(day),
                int(hour),
                int(minute),
                int(second),
                tzinfo=timezone(delta),
            ).timestamp()
        )
    except ValueError:
        return 0


def record(header, content):
    head = [line.strip() for line in header.splitlines() if line.strip()]
    if not head or not re.search(r"\b(Gemini|Bard)\b", head[0], re.I):
        return None
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        return None
    # Only convert prompt records. Other activities (visits, settings) are ignored.
    hit = _PROMPT.match(lines[0])
    if hit:
        lines[0] = lines[0][hit.end() :].strip()
    elif not any(_PROMPT.match(line) for line in head[1:]):
        return None
    at = 0
    answer = ""
    date_line = ""
    for i, line in enumerate(lines):
        value = activity_time(line)
        if value is not None:
            at = value
            date_line = line
            answer = "\n".join(lines[i + 1 :])
            lines = lines[:i]
            break
    if not date_line:
        # Older exports place the prompt in the first content paragraph.
        for line in head[1:]:
            value = activity_time(line)
            if value is not None:
                date_line = line
                at = value
                answer = "\n".join(lines[1:])
                lines = lines[:1]
                break
    ask = "\n".join(lines).strip()
    if not ask:
        return None
    ident = digest("Prompted " + ask, str(at)) if at else digest(ask, date_line, answer)
    t = Thread("gemini", ident)
    t.add("user", ask, at)
    t.add("assistant", answer, at)
    return t


class Activity(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.depth = 0
        self.section = ""
        self.section_depth = 0
        self.hidden = 0
        self.ready = []

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "noscript"):
            self.hidden += 1
        if self.hidden:
            return
        if tag == "div":
            classes = (dict(attrs).get("class") or "").split()
            if "outer-cell" in classes:
                self.cells = {"header": [], "content": []}
                self.depth = 1
                self.section = ""
            elif self.depth:
                self.depth += 1
                if not self.section and ("header-cell" in classes or "content-cell" in classes):
                    self.section = "header" if "header-cell" in classes else "content"
                    self.section_depth = self.depth
        if tag in ("br", "p", "li", "h3", "div") and self.section:
            self.cells[self.section].append("\n")

    def handle_data(self, data):
        if self.section and not self.hidden:
            self.cells[self.section].append(data)

    def handle_endtag(self, tag):
        if tag in ("style", "script", "noscript"):
            self.hidden = max(0, self.hidden - 1)
        if self.hidden or not self.depth:
            return
        if tag in ("p", "li", "h3") and self.section:
            self.cells[self.section].append("\n")
        if tag == "div":
            if self.section_depth == self.depth:
                self.section = ""
            self.depth -= 1
            if self.depth == 0:
                t = record("".join(self.cells["header"]), "".join(self.cells["content"]))
                if t:
                    self.ready.append(t)
                self.cells = {}


def read(stream):
    parser = Activity()
    while chunk := stream.read(65536):
        parser.feed(chunk)
        yield from parser.ready
        parser.ready.clear()
    parser.close()
    yield from parser.ready
