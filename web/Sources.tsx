import {
  HardDriveDownload,
  Play,
  Check,
  ChevronDown,
  ChevronRight,
  Database,
  FileText,
  FolderOpen,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  api,
  download,
  showDialog,
  problem,
  useLabel,
  useLang,
  type SourceList,
  type Status,
  fmt,
} from "./data";

const accepted = ".json,.jsonl,.zip,.ndjson,.html,.htm,.txt,.md,.csv";

export function Sources({
  sources: src,
  status,
  refresh,
  openStory,
  preview,
  first,
}: {
  preview: () => void;
  sources: SourceList;
  status: Status;
  refresh: () => Promise<void>;
  openStory?: () => void;
  first: boolean;
}) {
  const { t, day } = useLang(),
    label = useLabel();
  const input = useRef<HTMLInputElement>(null);
  const modal = useRef<HTMLDialogElement>(null);
  const transfer = useRef<HTMLDialogElement>(null);
  const [picked, pick] = useState<string[]>(
    src.local
      .filter((s) => s.found && (!s.files ? first : true))
      .map((s) => s.source),
  );
  const [format, hint] = useState("other");
  const [drag, over] = useState(false);
  const [error, fail] = useState("");
  const [done, note] = useState("");
  const [working, set] = useState(status.busy);
  const [progress, report] = useState(status);
  const [pending, ask] = useState<{
    key: string;
    manual: boolean;
    name: string;
  }>();
  const inDemo = status.demo;
  const active = working || inDemo;
  const exportFile = async () => {
    set(true);
    fail("");
    note("");
    transfer.current?.close();
    try {
      const archive = await api<Blob>("portable", { includeFullText: true });
      download(
        archive,
        "Tidetape-private-" + new Date().toISOString().slice(0, 10) + ".jsonl",
      );
    } catch (e) {
      fail(problem(e, t));
    } finally {
      set(false);
    }
  };
  const removed = async () => {
    if (!pending) return;
    set(true);
    fail("");
    note("");
    modal.current?.close();
    try {
      await api("remove", { key: pending.key, manual: pending.manual });
      pick((prev) => prev.filter((n) => n !== pending.key));
      await refresh();
      note(
        t(
          "Removed from the index. Original files are unchanged.",
          "已从索引移除，原文件保持不变。",
        ),
      );
    } catch (e) {
      fail(problem(e, t));
    } finally {
      set(false);
    }
  };
  const confirm = (
    trigger: HTMLButtonElement,
    key: string,
    manual: boolean,
    name: string,
  ) => {
    ask({ key, manual, name });
    showDialog(trigger, modal.current);
  };
  const watch = async () => {
    let r: Status;
    do {
      await new Promise((resolve) => setTimeout(resolve, 500));
      r = await api<Status>("status");
      report(r);
    } while (r.busy);
    if (r.error)
      fail(
        t(
          "The scan stopped. Check file access and try again.",
          "扫描中断，请检查文件权限后再试。",
        ),
      );
    else if (r.errors && Object.keys(r.errors).length)
      fail(
        t("Some inputs could not be read. ", "部分输入读取失败。") +
          Object.entries(r.errors)
            .map(([s, n]) => label(s) + " × " + n)
            .join(", "),
      );
    note(
      t(
        `Scan finished. ${fmt(r.updated || 0)} inputs updated.`,
        `扫描结束，更新了 ${fmt(r.updated || 0)} 个输入文件。`,
      ),
    );
    await refresh();
  };
  useEffect(() => {
    if (status.busy)
      watch()
        .catch((e) => fail(problem(e, t)))
        .finally(() => set(false));
  }, []);
  const scan = async () => {
    set(true);
    fail("");
    note("");
    report({ ...status, busy: true, total: 0, source: "" });
    try {
      await api("scan", { sources: picked });
      await watch();
    } catch (e) {
      fail(problem(e, t));
    } finally {
      set(false);
    }
  };
  const upload = async (files: FileList | null) => {
    if (!files?.length || active) return;
    set(true);
    fail("");
    note("");
    let count = 0,
      errors: string[] = [];
    for (const file of Array.from(files)) {
      try {
        if (file.size > 2 * 1024 ** 3) throw new Error("size");
        const n = await api<{ imported: number }>("import", file, format);
        count += n.imported;
      } catch (e) {
        errors.push(file.name + " · " + problem(e, t));
      }
    }
    if (count)
      note(
        t(
          count === 1
            ? "Read one conversation."
            : `Read ${fmt(count)} conversations before deduplication.`,
          `读取 ${fmt(count)} 段对话，统计时会自动去重。`,
        ),
      );
    try {
      await refresh();
    } catch (e) {
      errors.push(problem(e, t));
    }
    if (errors.length) fail(errors.join("\n"));
    if (input.current) input.current.value = "";
    set(false);
  };
  const formatNames = [
    "other",
    "chatgpt",
    "claude",
    "deepseek",
    "gemini",
    "aistudio",
    "grok",
    "openwebui",
    "librechat",
    "cherry",
    "nextchat",
    "lobechat",
    "sillytavern",
    "aider",
    "doubao",
    "yuanbao",
    "kimi-chat",
    "qwen-chat",
    "copilot-chat",
    "wenxin",
    "windsurf",
    "zai",
    "mistral",
    "perplexity",
    "poe",
    "chatbox",
    "lmstudio",
    "amp",
    "continue",
    "claude-code",
    "codex",
    "copilot",
    "cursor",
    "pi",
    "openclaw",
    "gemini-cli",
    "qwen",
    "vscode",
    "roo",
    "cline",
    "kilo",
    "droid",
    "kimi",
  ];
  return (
    <main className="sourcePage inner" id="main">
      <div className={"sourceHeading " + (first ? "welcome" : "")}>
        <div className="eyebrow">
          <ShieldCheck size={16} />
          {t("On this device", "数据留在本机")}
        </div>
        <h1>
          {first
            ? t("Your AI conversations, together", "把对话收在一起")
            : t("Your sources", "数据来源")}
        </h1>
        <p>
          {t(
            "Read local history or add exports from your accounts. The searchable index stores plain text in your user folder. No account or cloud service required.",
            "读取本机历史，或导入各平台的导出文件。可搜索的明文索引保存在你的用户目录，无需登录，也不会上传。",
          )}
        </p>
        {first && (
          <>
            <div className="sampleArt" aria-hidden="true" />
            <button
              className="inlineAction"
              onClick={preview}
              disabled={working}
            >
              <Play size={15} fill="currentColor" />
              {t("Try a sample recap", "先看示例回顾")}
            </button>
          </>
        )}
      </div>
      {inDemo && (
        <div className="notice">
          <InfoDemo />
        </div>
      )}
      <div className="feedback" aria-live="polite">
        {working && (
          <div className="notice">
            <LoaderCircle className="spin" />
            {progress.busy
              ? t("Indexing…", "正在索引…")
              : t("Working…", "处理中…")}{" "}
            {progress.source ? label(progress.source) : ""}{" "}
            {progress.busy && progress.total
              ? `${fmt(progress.done || 0)} / ${fmt(progress.total)}`
              : ""}
          </div>
        )}
        {done && (
          <div className="notice">
            <Check />
            {done}
            {openStory && (
              <button className="textBtn" onClick={openStory}>
                {t("View recap", "查看回顾")}
                <ChevronRight size={15} />
              </button>
            )}
          </div>
        )}
        {error && (
          <div className="notice error" role="alert">
            {error}
          </div>
        )}
      </div>
      <div className="sourceCols">
        <section className="block">
          <div className="row">
            <h2>{t("On this computer", "本机记录")}</h2>
            {!!src.local.length && (
              <button
                className="textBtn"
                disabled={active}
                onClick={() =>
                  pick(
                    picked.length === src.local.filter((s) => s.found).length
                      ? []
                      : src.local.filter((s) => s.found).map((s) => s.source),
                  )
                }
              >
                {picked.length === src.local.filter((s) => s.found).length
                  ? t("Clear selection", "取消全选")
                  : t("Select all", "全选")}
              </button>
            )}
          </div>
          {src.local.length === 0 && (
            <div className="empty localEmpty">
              <FolderOpen />
              <p>
                {inDemo
                  ? t(
                      "Discovery is off for the demo.",
                      "示例模式不会探测本机。",
                    )
                  : t(
                      "No supported stores found. Import a conversation export to get started.",
                      "未检测到支持的本机记录。可以从导出文件开始。",
                    )}
              </p>
            </div>
          )}
          {src.local.map((item) => (
            <div key={item.source} className="srcRow">
              <label>
                <input
                  type="checkbox"
                  disabled={active || !item.found}
                  checked={picked.includes(item.source)}
                  onChange={() =>
                    pick((prev) =>
                      prev.includes(item.source)
                        ? prev.filter((v) => v !== item.source)
                        : [...prev, item.source],
                    )
                  }
                />
                <span>
                  <strong>{label(item.source)}</strong>
                  <small>
                    {item.files
                      ? t(
                          `${fmt(item.threads || 0)} indexed · ${day(item.scanned!)}`,
                          `已索引 ${fmt(item.threads || 0)} 段 · ${day(item.scanned!)}`,
                        )
                      : t(
                          `${fmt(item.found)} input ${item.found === 1 ? "file" : "files"} found`,
                          `检测到 ${fmt(item.found)} 个输入文件`,
                        )}
                    {item.source === "antigravity" &&
                      t(" · Partial search index", " · 部分可搜索记录")}
                    {item.source === "claude-code" &&
                      t(
                        " · Includes linked Desktop chats",
                        " · 含关联桌面对话",
                      )}
                    {!item.found && t(" · Offline", " · 不可用")}
                  </small>
                </span>
              </label>
              {item.files ? (
                <button
                  className="icon remove"
                  disabled={active}
                  aria-label={t("Remove ", "从索引移除 ") + label(item.source)}
                  onClick={(event) =>
                    confirm(
                      event.currentTarget,
                      item.source,
                      false,
                      label(item.source),
                    )
                  }
                >
                  <Trash2 />
                </button>
              ) : null}
            </div>
          ))}
          {src.local.length > 0 && (
            <button
              className="primary scan"
              disabled={active || !picked.length}
              onClick={scan}
            >
              <RefreshCw size={16} />
              {t("Index selected tools", "索引所选工具")}
            </button>
          )}
          <p className="caption">
            {t(
              "Only selected stores are refreshed. Removing a store clears its entries from this index. Source files stay untouched.",
              "只刷新勾选的来源。移除某个来源只会清除本地索引中的对应记录，原文件不变。",
            )}
          </p>
        </section>
        <section className="block">
          <h2>{t("Add an export", "导入文件")}</h2>
          <input
            ref={input}
            hidden
            type="file"
            multiple
            accept={accepted}
            disabled={active}
            onChange={(e) => upload(e.target.files)}
          />
          <button
            className={"dropzone " + (drag ? "over" : "")}
            disabled={active}
            onClick={() => input.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              over(true);
            }}
            onDragLeave={() => over(false)}
            onDrop={(e) => {
              e.preventDefault();
              over(false);
              void upload(e.dataTransfer.files);
            }}
          >
            <Upload size={28} />
            <strong>
              {t("Drop files here or browse", "拖放文件，或点击选择")}
            </strong>
            <small>ZIP · JSON · JSONL · HTML · CSV · Markdown</small>
          </button>
          <label className="format">
            <span>{t("Format", "格式")}</span>
            <select
              disabled={active}
              value={format}
              onChange={(e) => hint(e.target.value)}
            >
              {formatNames.map((s) => (
                <option value={s} key={s}>
                  {s === "other" ? t("Auto-detect", "自动识别") : label(s)}
                </option>
              ))}
            </select>
          </label>
          <details className="guide">
            <summary>
              {t("How to bring in web conversations", "如何导入网页版对话")}
              <ChevronDown size={16} />
            </summary>
            <p>
              {t(
                "ChatGPT, Claude and DeepSeek · Request a data export in your account settings. Choose the ZIP or conversations JSON, including numbered parts.",
                "ChatGPT、Claude 和 DeepSeek 可在账号设置中申请导出，选择 ZIP 或 conversations JSON，支持分卷。",
              )}
            </p>
            <p>
              {t(
                "Gemini · Choose My Activity in Google Takeout, select Gemini Apps and add MyActivity.json or MyActivity.html. Some activity records contain prompts only.",
                "Gemini 请在 Google Takeout「我的活动」中选择 Gemini 应用，支持 MyActivity.json 和 MyActivity.html。活动记录可能只有提问。",
              )}
            </p>
            <p>
              {t(
                "Grok · Choose prod-grok-backend.json. For other tools use a JSON array of role/content messages. Explicit format hints label compatible arrays.",
                "Grok 选择 prod-grok-backend.json。其他工具可用含 role、content 的消息数组，手动选择工具名可标注兼容的记录。",
              )}
            </p>
            <p>
              {t(
                "For Doubao, Kimi, Yuanbao and similar tools, choose their name and use a text export with separate User and Assistant headings, or a compatible role/content array.",
                "豆包、Kimi、元宝等可手动选择来源，导入以「用户」「助手」或工具名标注发言的 Markdown、文本，或兼容的 role/content 数组。",
              )}
            </p>
            <p>
              {t(
                "On another computer, use Sources → Export private archive. Transfer the resulting JSONL privately, then import it here.",
                "在另一台电脑的「来源」页选择「导出私人归档」，通过私密方式传输 JSONL 文件，再把它导入这里。",
              )}
            </p>
          </details>
          {!!src.imports.length && (
            <h3 className="importsTitle">
              {t("Imported files", "已导入的文件")}
            </h3>
          )}
          {src.imports.map((it) => (
            <div key={it.fid} className="srcRow">
              <FileText size={19} />
              <span>
                <strong>{it.name}</strong>
                <small>
                  {fmt(it.threads)} {t("conversations", "段对话")} ·{" "}
                  {day(it.scanned, true)}
                </small>
              </span>
              <button
                className="icon remove"
                aria-label={t("Remove ", "移除 ") + it.name}
                disabled={active}
                onClick={(event) =>
                  confirm(event.currentTarget, it.fid, true, it.name)
                }
              >
                <Trash2 />
              </button>
            </div>
          ))}
        </section>
      </div>
      {!first && !inDemo && (
        <section className="block transfer">
          <div>
            <h2>{t("Bring another computer in", "汇总多台电脑")}</h2>
            <p className="subtle">
              {t(
                "Save the indexed conversations from this computer. Transfer the file privately, then add it on the other computer.",
                "将本机已索引的对话导出为 JSONL，私下传到另一台电脑，在那里导入即可合并。",
              )}
            </p>
          </div>
          <button
            className="minor"
            disabled={active}
            onClick={(event) =>
              showDialog(event.currentTarget, transfer.current)
            }
          >
            <HardDriveDownload size={16} />
            {t("Export private archive", "导出私人归档")}
          </button>
        </section>
      )}
      <dialog ref={transfer} aria-labelledby="transferHeading">
        <div className="dialogIn">
          <h2 id="transferHeading">
            {t("Save full conversations?", "导出完整对话？")}
          </h2>
          <p>
            {t(
              "This unencrypted file contains questions, replies, model names and usage across all years, including child threads. Messages can contain secrets. Save it to a private folder and keep it out of public repositories.",
              "文件未加密，包含所有年份的提问、回复、模型名和用量，也包含子代理的记录。正文可能含敏感信息，请保存在私人目录，切勿上传到公开仓库。",
            )}
          </p>
          <div className="actions">
            <button className="minor" onClick={() => transfer.current?.close()}>
              {t("Cancel", "取消")}
            </button>
            <button className="primary" onClick={exportFile}>
              {t("Save private JSONL", "保存私人 JSONL")}
            </button>
          </div>
        </div>
      </dialog>
      <dialog ref={modal} aria-labelledby="removeTitle">
        <div className="dialogIn">
          <div className="row">
            <h2 id="removeTitle">{t("Remove from index?", "从索引移除？")}</h2>
            <button
              className="icon"
              aria-label={t("Cancel", "取消")}
              onClick={() => modal.current?.close()}
            >
              <X />
            </button>
          </div>
          <p>{pending?.name}</p>
          <p>
            {t(
              "This removes the indexed conversations from this source. The original file or tool history stays in place.",
              "这会移除该来源已索引的对话。原始文件和工具里的历史会保留。",
            )}
          </p>
          <div className="actions">
            <button onClick={() => modal.current?.close()} className="minor">
              {t("Cancel", "取消")}
            </button>
            <button className="danger" onClick={removed}>
              {t("Remove from index", "从索引移除")}
            </button>
          </div>
        </div>
      </dialog>
    </main>
  );
}

function InfoDemo() {
  const { t } = useLang();
  return (
    <>
      <Database size={17} />
      {t(
        "Fictional sample library. Run tidetape without --demo to import your own conversations.",
        "这里展示的是虚构样例。运行 tidetape 时去掉 --demo，即可导入自己的对话。",
      )}
    </>
  );
}
