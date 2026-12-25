<p align="center"><img src="tidetape/public/mark.svg" width="64" alt=""></p>
<h1 align="center">Tidetape</h1>
<p align="center"><strong>把散落各处的 AI 对话放在一起读，再用八幅画回看这一年。</strong></p>
<p align="center">
  <a href="README.md">English</a> ·
  <a href="https://github.com/JinSooo/tidetape/releases/latest">下载应用</a> ·
  <a href="https://github.com/JinSooo/tidetape/releases/download/v0.1.0/Tidetape-2026-demo-zh.html">中文离线样例</a> ·
  <a href="docs/formats.md">支持的格式</a> ·
  <a href="SECURITY.md">隐私说明</a>
</p>

[![灯塔与海面，Tidetape 中文示例封面](docs/images/zh-cover.webp)](https://github.com/JinSooo/tidetape/releases/latest)

还记得当时问了什么，却想不起在哪个 AI 里聊过？在 Tidetape 里搜一个词，能找到那段对话，也能看到自己第一次和最近一次提起它是什么时候。

**无需账号、API Key 或云端模型。** 应用在你的电脑上运行，用浏览器打开。支持简体中文和英文。这里的截图和公开样例全部来自虚构对话。

## 先看一看

- **只看画册** [下载中文 HTML 样例](https://github.com/JinSooo/tidetape/releases/download/v0.1.0/Tidetape-2026-demo-zh.html)，用浏览器打开。可以自动播放、按左右方向键翻页，也可以在手机上滑动。
- **下载桌面版** 到[发布页](https://github.com/JinSooo/tidetape/releases/latest)选择对应的系统和芯片，解压后运行 `Tidetape`，保留终端窗口。构建包没有开发者签名，系统可能提示风险。也可以选择下方的 Python 安装方式，或从源码构建。
- **已经安装 [uv](https://docs.astral.sh/uv/)** 运行下面的命令，可以先用虚构数据体验完整应用。

```sh
uvx --python 3.14 --from https://github.com/JinSooo/tidetape/releases/download/v0.1.0/tidetape-0.1.0-py3-none-any.whl tidetape --demo
```

去掉 `--demo` 就能打开自己的库。首次下载需要联网，安装后可以离线使用。在终端按 `Ctrl+C` 停止运行。

## 收进自己的记录

1. 打开「来源」，查看探测到的本机工具，勾选想读的来源，点「索引所选工具」。第一次可能要几分钟。以后再点一次，就可以更新。
2. 网页端的聊天记录需要自己申请导出，把文件拖进「导入文件」。已支持的结构可以自动识别，通用文本可以手动选来源名称。
3. 打开「回顾」选年份。想重读原话，点「轨迹」里的日期、模型或反复提起的词。按 `⌘ K` 或 `Ctrl K` 搜全文，「对话」默认覆盖所有年份和日期未知的记录。

| 接入方式 | 支持范围 |
| --- | --- |
| 本机智能体 | Codex、Claude Code、Gemini CLI、Qwen Code、GitHub Copilot CLI、OpenCode、Goose、Pi、OpenClaw、Amp、Droid、Kimi Code |
| 编辑器与客户端 | T3 Code、Cursor、VS Code Chat、Zed、Cline、Roo Code、Kilo Code、Continue、LM Studio、Antigravity 的部分搜索索引 |
| 桌面会话关联 | Claude Desktop 中能关联到本地 Claude Code 日志的编程会话 |
| 专用文件解析 | ChatGPT、Claude、Gemini Takeout、Google AI Studio、DeepSeek、Grok、Open WebUI、LibreChat、Cherry Studio、Chatbox、LobeChat、NextChat、SillyTavern、Aider |
| 通用文本和数据 | 豆包、元宝、Kimi、千问、文心、Perplexity、Poe 等导出的兼容 JSON、JSONL、CSV、Markdown 或文本，需有发言角色标记 |

各应用版本的格式可能不同。无法读取的加密记录、云端独有的聊天和已经丢失的内容不在覆盖范围内。Tidetape 不会登录你的第三方账号。详见[目录、格式与样例](docs/formats.md)。

<table>
<tr>
<td width="50%"><a href="docs/images/zh-atlas.webp"><img src="docs/images/zh-atlas.webp" alt="对话日历和统计"></a></td>
<td width="50%"><a href="docs/images/zh-archive.webp"><img src="docs/images/zh-archive.webp" alt="全文搜索和原始对话"></a></td>
</tr>
<tr>
<td><strong>轨迹</strong> 点亮的每一天，都能打开当时的对话。</td>
<td><strong>对话</strong> 搜索一个词，在长对话里逐条跳转。</td>
</tr>
</table>

## 数字怎么来的

每条经过来源规则过滤的用户消息算一次提问。日期取自消息时间，按当前电脑的本地时区划分。没有可靠时间戳的消息会出现在「全部年份」中。最后一页的十二条潮纹对应十二个月，波峰来自每天的提问量。选择全部年份时，同月同日会叠加。

T3 Code 与底层工具已关联的会话只计一次，有可靠来源标识的重复会话和子任务默认不计入主对话。通用文件里的局部编号只在同一份导出中去重。打开「筛选」可以把它们一起搜出来。「回声」用本机规则找出你反复提过的词，可以点回原文核对。Token 和工具调用取自应用上报的用量，部分来源包含缓存输入，部分来源没有记录，不能据此推算账单。

## 分享和迁移

- **给别人看回顾** 可保存单张 1920 × 1080 PNG、全套八张 ZIP 或一个离线交互 HTML。画册会显示日期、工具名和统计数字，模型页会换成连续提问天数。发出前请自行检查。
- **合并多台电脑** 在另一台电脑的「来源」点「导出私人归档」，把 JSONL 通过私密方式传过来，在主电脑导入。文件含所有年份的明文对话。单段对话导出的 Markdown 也包含原文。
- **本机存储** 索引以明文 SQLite 保存在用户目录。从来源页移除记录只会清除对应索引，原始文件保留。详见[隐私和数据位置](SECURITY.md)。

![由每日提问量画出的十二条潮纹](docs/images/zh-ending.webp)

## 命令行

长期使用可运行 `uv tool install --python 3.14 https://github.com/JinSooo/tidetape/releases/download/v0.1.0/tidetape-0.1.0-py3-none-any.whl` 安装。在源码目录中，每条命令前加 `uv run` 即可。

```sh
tidetape
tidetape scan --only codex claude-code t3
tidetape import conversations.json takeout.zip
tidetape import --format doubao chat.md
tidetape stats --year 2026
tidetape export private.jsonl
```

`tidetape scan` 会读取全部可识别的本机来源。可在子命令前加 `--data-dir 路径` 指定私有目录。命令行导出不会覆盖已有文件。

## 从源码启动

需要 Node.js 24 以上、[uv](https://docs.astral.sh/uv/) 和 Python 3.10 以上。Python 3.14 自带 Zstandard，早期版本会安装 `zstandard`。

```sh
git clone https://github.com/JinSooo/tidetape.git
cd tidetape
npm ci
npm run build
uv sync --frozen
uv run tidetape --demo
```

[参与贡献与测试](CONTRIBUTING.md) · [设计说明](DESIGN.md) · [MIT 许可证](LICENSE)

八幅插画由 OpenAI 图像生成工具为 Tidetape 创作。字体使用 Newsreader 和 Hanken Grotesk，图标来自 Lucide。发行包随附依赖许可说明。
