"""The small, deliberately lossy boundary between source logs and the archive."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

LABELS = {
    "codex": "Codex",
    "claude-code": "Claude Code",
    "claude-desktop": "Claude Desktop",
    "gemini-cli": "Gemini CLI",
    "qwen": "Qwen Code",
    "t3": "T3 Code",
    "cursor": "Cursor",
    "zed": "Zed",
    "opencode": "OpenCode",
    "copilot": "GitHub Copilot CLI",
    "vscode": "VS Code Chat",
    "cline": "Cline",
    "roo": "Roo Code",
    "kilo": "Kilo Code",
    "goose": "Goose",
    "pi": "Pi",
    "openclaw": "OpenClaw",
    "aider": "Aider",
    "continue": "Continue",
    "amp": "Amp",
    "antigravity": "Antigravity",
    "droid": "Droid",
    "kimi": "Kimi Code",
    "lmstudio": "LM Studio",
    "chatgpt": "ChatGPT",
    "claude": "Claude",
    "gemini": "Gemini",
    "aistudio": "Google AI Studio",
    "deepseek": "DeepSeek",
    "grok": "Grok",
    "openwebui": "Open WebUI",
    "nextchat": "NextChat",
    "lobechat": "LobeChat",
    "sillytavern": "SillyTavern",
    "cherry": "Cherry Studio",
    "chatbox": "Chatbox",
    "librechat": "LibreChat",
    "mistral": "Le Chat",
    "perplexity": "Perplexity",
    "poe": "Poe",
    "doubao": "豆包",
    "yuanbao": "腾讯元宝",
    "kimi-chat": "Kimi",
    "qwen-chat": "千问",
    "copilot-chat": "Microsoft Copilot",
    "wenxin": "文心",
    "windsurf": "Windsurf",
    "zai": "Z.ai",
    "other": "Other",
}
ROLES = {
    "human": "user",
    "user": "user",
    "me": "user",
    "prompt": "user",
    "you": "user",
    "assistant": "assistant",
    "ai": "assistant",
    "bot": "assistant",
    "chatgpt": "assistant",
    "agent": "assistant",
    "gemini": "assistant",
    "model": "assistant",
    "response": "assistant",
    "grok": "assistant",
    "claude": "assistant",
    "ai_assistant": "assistant",
    "用户": "user",
    "提问": "user",
    "我": "user",
    "人类": "user",
    "回答": "assistant",
    "助手": "assistant",
    "机器人": "assistant",
    "deepseek": "assistant",
    "kimi": "assistant",
    "qwen": "assistant",
    "千问": "assistant",
    "通义千问": "assistant",
    "豆包": "assistant",
    "腾讯元宝": "assistant",
    "元宝": "assistant",
    "文心一言": "assistant",
    "copilot": "assistant",
    "perplexity": "assistant",
}


def digest(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode()).hexdigest()[:32]


def clean(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value.replace("\0", "").encode("utf-8", "replace").decode().strip()


def number(n: Any) -> int:
    try:
        n = int(n)
        return n if 0 < n < 10**15 else 0
    except (ValueError, TypeError, OverflowError):
        return 0


def stamp(t: Any) -> int:
    """UTC milliseconds. Zero is unknown. Naive ISO dates are read as local time."""
    if not t or isinstance(t, bool):
        return 0
    try:
        if isinstance(t, str):
            t = t.strip()
            if not re.fullmatch(r"\d+(\.\d+)?", t):
                # Python 3.10 only accepts three or six fractional digits.
                t = re.sub(
                    r"(?<=\d:\d\d)[.,](\d+)", lambda m: "." + m[1][:3].ljust(3, "0"), t, count=1
                )
                t = datetime.fromisoformat(
                    t.removesuffix("Z") + ("+00:00" if t.endswith("Z") else "")
                )
                t = t.timestamp()
        v = float(t)
        if not math.isfinite(v) or v <= 0:
            return 0
        if v < 10**11:
            v *= 1000
        while v > 10**14:
            v /= 1000
        return int(v) if 946684800000 <= v < 4102444800000 else 0
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


def text(value: Any) -> str:
    """Extract visible text only. Never stringify an arbitrary message or tool payload."""
    if isinstance(value, str):
        return clean(value)
    if isinstance(value, list):
        return "\n\n".join(filter(None, (text(i) for i in value)))
    if not isinstance(value, dict):
        return ""
    kind = str(value.get("type") or value.get("content_type") or "").lower()
    if (
        value.get("thought")
        or value.get("isThought")
        or kind
        not in {
            "",
            "text",
            "input_text",
            "output_text",
            "text_delta",
            "markdown",
            "markdowncontent",
            "multimodal_text",
            "message",
            "user",
            "assistant",
            "response",
            "answer",
            "string",
        }
    ):
        return ""
    for key in ("text", "parts", "content", "value", "markdown"):
        if key in value:
            return text(value[key])
    return ""


def model_name(m: Any) -> str:
    if isinstance(m, dict):
        m = m.get("modelId") or m.get("name") or m.get("id") or m.get("model")
    return clean(m)[:160]


def tokens(o: Any) -> int:
    if not isinstance(o, dict):
        return 0
    n = number(
        o.get("total_tokens") or o.get("totalTokens") or o.get("totalTokenCount") or o.get("total")
    )
    if n:
        return n
    # OpenAI's cached tokens are a subset of input. Anthropic reports them separately.
    return (
        number(
            o.get("input_tokens")
            or o.get("inputTokens")
            or o.get("prompt_tokens")
            or o.get("input")
            or o.get("promptTokenCount")
        )
        + number(
            o.get("output_tokens")
            or o.get("outputTokens")
            or o.get("completion_tokens")
            or o.get("output")
            or o.get("candidatesTokenCount")
        )
        + number(o.get("cache_read_input_tokens"))
        + number(o.get("cache_creation_input_tokens"))
    )


@dataclass(slots=True)
class Message:
    role: str
    body: str
    at: int = 0
    model: str = ""


@dataclass(slots=True)
class Usage:
    at: int
    tokens: int = 0
    tools: int = 0
    agents: int = 0


@dataclass(slots=True)
class Thread:
    source: str
    native: str = ""
    title: str = ""
    messages: list[Message] = field(default_factory=list)
    usage: list[Usage] = field(default_factory=list)
    linked: list[tuple[str, str]] = field(default_factory=list)
    auxiliary: bool = False
    # A conversation date is kept separate from actual message times.
    date: int = 0
    # Generic exports can use counters such as '1' that are only unique inside one file.
    local_id: bool = False

    def add(self, role: Any, body: Any, at: Any = None, model: Any = "") -> None:
        role = ROLES.get(clean(role).lower())
        body = text(body)
        if role and body:
            self.messages.append(Message(role, body, stamp(at), model_name(model)))

    def measure(self, at: Any, total: Any = 0, tools: Any = 0, agents: Any = 0) -> None:
        if total or tools or agents:
            self.usage.append(Usage(stamp(at), number(total), number(tools), number(agents)))

    def normalize(self):
        if self.source not in LABELS:
            raise ValueError("Unknown source")
        self.native = clean(self.native)[:512]
        if not self.native:
            self.native = digest(*(f"{m.role}/{m.at}/{m.body}" for m in self.messages))
        first = next((m.body for m in self.messages if m.role == "user"), self.messages[0].body)
        self.title = " ".join((clean(self.title) or first).split())[:180]
        # Resolve the model of a prompt from the immediately following response only.
        model = ""
        for m in reversed(self.messages):
            if m.role == "assistant":
                model = m.model or model
            else:
                m.model = m.model or model
                model = ""
        return self


def utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat() if ms else ""
