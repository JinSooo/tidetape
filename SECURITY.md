# Privacy and security

Tidetape is a personal desktop tool. Treat the index like a folder of private correspondence.

## What gets read

- On the Sources screen, discovery looks for file names in [specific tool folders](docs/formats.md). Choose the stores you want before indexing. The command `tidetape scan` explicitly selects all detected sources unless you pass `--only`.
- Tidetape reads recognized chat logs and opens source databases in SQLite read-only mode. It does not log into websites, ask for cookies, edit assistant histories, send model requests or load remote images from a conversation.
- It stores visible text, conversation identifiers, titles, times, tool and model labels, limited relationships, and reported usage. Normalized text can contain paths, copied code, credentials or other sensitive data. Format filters cannot identify every sensitive string.
- The isolated `--demo` and built-in preview use a temporary fictional index. There is no analytics client or remote font service. Downloading dependencies and release assets requires access to the respective package or hosting service.

## Where data lives

| System | Default folder |
| --- | --- |
| macOS | `~/Library/Application Support/Tidetape` |
| Windows | `%LOCALAPPDATA%\Tidetape` |
| Linux | `$XDG_DATA_HOME/tidetape` or `~/.local/share/tidetape` |

The main file is `archive.sqlite3`. SQLite may also create `-wal` and `-shm` files. **The database and private exports are unencrypted.** The app requests owner-only permissions for new private directories and files on POSIX systems. Custom directories inherit their existing access rules. Use a private, disk-encrypted location outside shared or automatically synced folders.

Browser imports are staged temporarily inside the data folder. Private archive downloads use a temporary file there and a browser download. A crash can interrupt cleanup. Your browser profile, download folder, extensions, computer backups and screen captures have their own privacy properties.

Use **Sources → Remove from index** to forget a local store or an imported file. Repeated imports from other files can retain copies. Re-indexing a selected source can bring back conversations. To discard the whole local index, stop Tidetape and remove only its database and matching SQLite sidecars from your chosen data folder. Separate exports and backups are unaffected. This is logical removal, with no guarantee of secure erasure.

## Local interface

The launcher binds to `127.0.0.1`, normally on a random port. A per-launch key reaches the browser in the URL fragment. The page moves it into tab-scoped storage. API requests require that key and check the host and browser origin. Access logs are disabled. A restrictive content security policy, text-only user messages and sanitized Markdown limit what imported text can display.

Keep the launch URL private. Do not expose the port with a reverse proxy or tunnel. Anyone with access to the browser session, your operating system account or the index folder can potentially read your conversations. Stop the terminal process when you finish. Closing a tab alone does not stop the server.

## What can be shared

| Output | Contents |
| --- | --- |
| Recap PNG, ZIP and interactive HTML | Dates, tool labels, counts, charts and activity patterns. Generated without conversation bodies, titles, paths, IDs, recurring terms or model names. |
| Single-thread Markdown | Full text of one conversation. A Markdown viewer may follow external references in the exported text. |
| Private JSONL | Normalized messages and usage across the library, including linked and child records. Intended for private transfer. |
| Screenshots of the app | Everything visible, which may include private words, model names or original messages. |

Review every file before sharing. The HTML book embeds its art, fonts and playback code. Its project link opens GitHub only when you follow it. Open HTML files only from sources you trust.

## Reporting a problem

Use [GitHub private vulnerability reporting](https://github.com/JinSooo/tidetape/security/advisories/new) if available. If it is unavailable, open a minimal issue asking for a private channel. Never post real chat exports, launch URLs, database files, diagnostic archives or credentials. Use invented data to describe a format.

## 中文摘要

- 本机索引和私人 JSONL 都是明文。上表列出各系统的存储目录。导入会暂存文件，浏览器也可能保留下载记录。请使用私人目录。
- 分享画册会展示日期、工具名和活跃规律。归档、Markdown 和应用截图可能直接暴露对话内容。
- 页面只绑定本机回环地址。不要分享启动链接或把端口转发到公网。用完后在终端按 `Ctrl+C` 停止。
- 从「来源」移除记录不会改动原始文件，也不会清除其他副本和备份。如需清空本机索引，请先退出应用，再移除上述目录中的数据库和对应的 SQLite 辅助文件。
- 报告问题请使用虚构样例，勿提交私人记录或账号凭据。
