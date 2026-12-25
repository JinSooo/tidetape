<p align="center">
  <img src="tidetape/public/mark.svg" alt="" width="64">
</p>
<h1 align="center">Tidetape</h1>
<p align="center"><strong>A private library of your AI conversations. A year in eight illustrated chapters.</strong></p>
<p align="center">
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="https://github.com/JinSooo/tidetape/releases/latest">Download</a> ·
  <a href="https://github.com/JinSooo/tidetape/releases/download/v0.1.0/Tidetape-2026-demo-en.html">Offline sample</a> ·
  <a href="docs/formats.md">Sources</a> ·
  <a href="SECURITY.md">Privacy</a>
</p>

[![Tidetape sample recap, a moonlit lighthouse at the edge of the ocean](docs/images/en-cover.webp)](https://github.com/JinSooo/tidetape/releases/latest)

Remember a question but forget which assistant you asked? Tidetape searches across your coding agents, editors and exported chats. Follow a word from the first time you used it to the last. Turn the pattern of your questions into an illustrated book that opens offline.

**No account, API key or cloud model.** Tidetape runs on your computer and opens in your browser. The interface is available in English and Simplified Chinese. All screenshots and public samples use fictional conversations.

## Try it

**Just the story** · [Save the sample HTML file](https://github.com/JinSooo/tidetape/releases/download/v0.1.0/Tidetape-2026-demo-en.html) and open it in a recent browser. Use ← and →, swipe, or press Play.

**Desktop download** · [Choose a release for your computer](https://github.com/JinSooo/tidetape/releases/latest), unzip it and launch `Tidetape`. Leave its terminal open. These community builds are unsigned and may trigger operating system warnings. You can use the Python wheel or build from source instead.

**With [uv](https://docs.astral.sh/uv/)** · Open the full app on a temporary fictional library.

```sh
uvx --python 3.14 --from https://github.com/JinSooo/tidetape/releases/download/v0.1.0/tidetape-0.1.0-py3-none-any.whl tidetape --demo
```

Remove `--demo` to open your private library. Press `Ctrl+C` in the terminal to stop the app. Installing the package may require a network connection. The installed app works offline.

## Bring your history together

1. Open **Sources**. Review the detected stores, select the ones you want and choose **Index selected tools**. The first scan can take a few minutes. Run it again to pick up new conversations.
2. Drop in a chat export. Choose **Auto-detect** for known formats. For a compatible text or JSON file, you can set its source by name.
3. Open **Recap**, choose a year and play. **Atlas** links dates, models and recurring words to the conversations behind them. **Archive** starts across all years, including undated messages. Press `⌘ K` or `Ctrl K` to search.

| How it connects | Sources |
| --- | --- |
| Local agents | Codex, Claude Code, Gemini CLI, Qwen Code, GitHub Copilot CLI, OpenCode, Goose, Pi, OpenClaw, Amp, Droid, Kimi Code |
| Editors and apps | T3 Code, Cursor, VS Code Chat, Zed, Cline, Roo Code, Kilo Code, Continue, LM Studio, Antigravity’s partial search index |
| Linked desktop sessions | Claude Desktop coding sessions that point to a local Claude Code log |
| Dedicated file readers | ChatGPT, Claude, Gemini Takeout, Google AI Studio, DeepSeek, Grok, Open WebUI, LibreChat, Cherry Studio, Chatbox, LobeChat, NextChat, SillyTavern, Aider |
| Other tools | Role-tagged JSON, JSONL, CSV, Markdown or text. Works for compatible exports from tools such as Perplexity, Poe, Kimi, Doubao and Yuanbao. |

See the [format guide](docs/formats.md) for exact layouts, known gaps and import examples. This is a local index. It cannot recover conversations missing from a source or sign in to online accounts.

<table>
<tr>
<td width="50%"><a href="docs/images/en-atlas.webp"><img src="docs/images/en-atlas.webp" alt="Activity calendar with the busiest day selected"></a></td>
<td width="50%"><a href="docs/images/en-archive.webp"><img src="docs/images/en-archive.webp" alt="Full-text search with highlighted conversation results"></a></td>
</tr>
<tr>
<td><strong>Atlas</strong> · Pick a day to read what you asked.</td>
<td><strong>Archive</strong> · Jump between matches, even in long threads.</td>
</tr>
</table>

## What the numbers mean

A prompt is a visible user message after source-specific filtering. Tidetape uses message timestamps in your computer’s time zone. **All years** includes undated messages. The twelve lines at the end of the recap follow the shape of daily activity, one line per month. Multiple years fold onto the same calendar.

Linked T3 provider logs, copies with matching source IDs and child threads are kept out of the main conversation count. Generic file IDs are scoped to a single export. You can include them in search. Tokens and tool calls come from logs that report them. Coverage varies, cached inputs can be included, and the figures are unsuitable for billing. Recurring words use a local heuristic and link back to the text. [Counting and limits](docs/formats.md#counting-and-limits)

## Share a story or move a library

- **Save recap** exports one 1920 × 1080 PNG, an eight-image ZIP or a self-contained interactive HTML book. These show dates, tool names and activity counts. The model chapter becomes a streak chapter. Review the result before publishing it.
- **Export private archive** in Sources writes **unencrypted full text** to JSONL. Move this file privately and import it on another computer to combine libraries. Individual Markdown exports also contain full text.
- The SQLite index stores plain text in your user data folder. Removing a source in Tidetape leaves the originals alone. See [storage locations and safety](SECURITY.md).

![The last chapter draws a personal wave pattern from daily prompt counts](docs/images/en-ending.webp)

## Command line

For a persistent command, install the wheel once with `uv tool install --python 3.14 https://github.com/JinSooo/tidetape/releases/download/v0.1.0/tidetape-0.1.0-py3-none-any.whl`. In a source checkout, prefix each command with `uv run`.

```sh
tidetape
tidetape scan --only codex claude-code t3
tidetape import conversations.json takeout.zip
tidetape import --format doubao chat.md
tidetape stats --year 2026
tidetape export private.jsonl
```

`tidetape scan` reads every detected store. `--data-dir PATH` before the command chooses another private index. `tidetape export` refuses to overwrite an existing file.

## Build from source

Use Node.js 24+, [uv](https://docs.astral.sh/uv/) and Python 3.10+. The 3.14 runtime includes Zstandard. Earlier versions use the `zstandard` package.

```sh
git clone https://github.com/JinSooo/tidetape.git
cd tidetape
npm ci
npm run build
uv sync --frozen
uv run tidetape --demo
```

[Contributing and tests](CONTRIBUTING.md) · [Design](DESIGN.md) · [MIT license](LICENSE)

The eight illustrations were generated for Tidetape with OpenAI image generation. The interface uses Newsreader, Hanken Grotesk and Lucide. Bundled dependency notices travel with the release.
