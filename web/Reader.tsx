import { useEffect, useLayoutEffect, useState, useRef, useMemo } from "react";
import { marked } from "marked";
import DOMPurify from "dompurify";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Copy,
  Download,
  ChevronLeft,
  ChevronRight,
  LoaderCircle,
  MessageSquare,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import {
  api,
  problem,
  download,
  useLang,
  useLabel,
  type Detail,
  type Jump,
  type Hit,
  type Result,
  type Message,
  type Find,
  type Summary,
  type Facets,
} from "./data";

const htmlEsc = (str: string) =>
  str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
marked.use({
  renderer: {
    image({ text }) {
      return htmlEsc(text);
    },
    html({ text }) {
      return htmlEsc(text);
    },
    link({ text }) {
      return htmlEsc(text);
    },
  },
});
function renderMessage(msg: Message, q: string) {
  let safe = "";
  if (msg.role === "user" || msg.body.length > 120000) safe = htmlEsc(msg.body);
  else {
    try {
      safe = DOMPurify.sanitize(
        marked.parse(msg.body, {
          async: false,
          gfm: true,
          breaks: true,
        }) as string,
        {
          ALLOWED_TAGS: [
            "p",
            "br",
            "blockquote",
            "pre",
            "code",
            "em",
            "strong",
            "del",
            "hr",
            "li",
            "ol",
            "ul",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "table",
            "thead",
            "tbody",
            "tr",
            "th",
            "td",
          ],
          ALLOWED_ATTR: [],
          ALLOW_DATA_ATTR: false,
          ALLOW_ARIA_ATTR: false,
        },
      );
    } catch {
      safe = htmlEsc(msg.body);
    }
  }
  if (!q) return safe;
  const template = document.createElement("template");
  template.innerHTML = safe;
  const walk = document.createTreeWalker(
    template.content,
    NodeFilter.SHOW_TEXT,
  );
  const nodes: Text[] = [];
  let node;
  while ((node = walk.nextNode())) nodes.push(node as Text);
  let left = 150;
  for (const n of nodes) {
    const block = document.createDocumentFragment();
    let i = 0,
      at = 0;
    const value = n.data.toLowerCase();
    while (left > 0 && (at = value.indexOf(q.toLowerCase(), i)) >= 0) {
      block.append(n.data.slice(i, at));
      const mark = document.createElement("mark");
      mark.textContent = n.data.slice(at, at + q.length);
      block.append(mark);
      i = at + q.length;
      left--;
    }
    if (i) {
      block.append(n.data.slice(i));
      n.replaceWith(block);
    }
  }
  return template.innerHTML;
}

function Turn({
  message: m,
  q,
  hit,
}: {
  message: Message;
  q: string;
  hit: boolean;
}) {
  const { t, day, zh } = useLang();
  const [copied, note] = useState("");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(m.body);
      note("ok");
    } catch {
      note("error");
    }
    setTimeout(() => note(""), 1800);
  };
  const body = useMemo(() => renderMessage(m, q), [m, q]);
  return (
    <article
      className={"turn " + m.role + (hit ? " target" : "")}
      data-seq={m.seq}
    >
      <div className="turnInfo">
        <b>
          {m.role === "user"
            ? t("You", "你")
            : m.model || t("Assistant", "助手")}
        </b>
        {m.at > 0 && (
          <time>
            {day(m.at)} ·{" "}
            {new Date(m.at).toLocaleTimeString(zh ? "zh-CN" : "en-US", {
              hour: "2-digit",
              minute: "2-digit",
              hour12: false,
            })}
          </time>
        )}
        <button
          className="icon"
          onClick={copy}
          aria-label={
            copied === "ok"
              ? t("Copied", "已复制")
              : t("Copy message", "复制消息")
          }
        >
          {copied === "ok" ? <Check /> : <Copy />}
        </button>
        {copied === "error" && (
          <small role="alert">
            {t("Select the text to copy it", "请选择文本复制")}
          </small>
        )}
      </div>
      <div
        className={
          "prose" +
          (m.role === "user" || m.body.length > 120000 ? " plain" : "")
        }
        dangerouslySetInnerHTML={{ __html: body }}
      />
    </article>
  );
}

function Highlight({ body, q }: { body: string; q: string }) {
  if (!q) return <>{body}</>;
  const pos = body.toLowerCase().indexOf(q.toLowerCase());
  return pos < 0 ? (
    <>{body}</>
  ) : (
    <>
      {body.slice(0, pos)}
      <mark>{body.slice(pos, pos + q.length)}</mark>
      {body.slice(pos + q.length)}
    </>
  );
}

const PAGE = 40;
function Conversation({
  jump,
  back,
  go,
  q,
  filter,
  year,
}: {
  jump: Jump;
  back: () => void;
  go: (j: Jump) => void;
  q: string;
  filter: Find;
  year: number;
}) {
  const { t, day } = useLang(),
    label = useLabel();
  const [start, page] = useState(Math.floor((jump.seq || 0) / PAGE) * PAGE);
  const [thread, set] = useState<Detail>();
  const [error, fail] = useState("");
  const [linkError, bad] = useState("");
  const [saving, busy] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let live = true;
    fail("");
    set(undefined);
    api<Detail>("thread", {
      tid: jump.id,
      offset: start,
      limit: PAGE,
      q,
      year,
      role: filter.role,
      model: filter.model,
      day: filter.day,
      after: filter.after,
      before: filter.before,
    }).then(
      (r) => {
        if (live) set(r);
      },
      (e) => {
        if (live) fail(problem(e, t));
      },
    );
    return () => {
      live = false;
    };
  }, [start, jump.id, q, year, filter]);
  useEffect(() => {
    const el = panel.current;
    if (!el || !thread) return;
    const hit = el.querySelector<HTMLElement>('[data-seq="' + jump.seq + '"]');
    const match = hit?.querySelector("mark");
    const y = match
      ? match.getBoundingClientRect().top -
        el.getBoundingClientRect().top +
        el.scrollTop -
        90
      : 0;
    el.scrollTop = hit ? Math.max(0, hit.offsetTop - 18, y) : 0;
  }, [thread, jump.seq]);
  const save = async () => {
    if (!thread) return;
    busy(true);
    bad("");
    try {
      const parts: string[] = [
        "# " + thread.title + "\n\n" + label(thread.source) + "\n\n",
      ];
      const count = thread.prompts + thread.replies;
      for (let i = 0; i < count; i += 200) {
        const block = await api<Detail>("thread", {
          tid: thread.id,
          offset: i,
          limit: 200,
        });
        for (const m of block.messages)
          parts.push(
            "## " +
              (m.role === "user" ? "User" : "Assistant") +
              (m.at ? " · " + new Date(m.at).toISOString() : "") +
              "\n\n" +
              m.body +
              "\n\n",
          );
      }
      download(
        new Blob(parts, { type: "text/markdown;charset=utf-8" }),
        "Tidetape-private-" + thread.id.slice(0, 8) + ".md",
      );
    } catch (e) {
      bad(problem(e, t));
    } finally {
      busy(false);
    }
  };
  const n = thread ? thread.prompts + thread.replies : 0;
  const matches = thread?.matches || [];
  const chosen = matches.indexOf(jump.seq ?? -1);
  const step = (delta: number) =>
    go({
      id: jump.id,
      seq: matches[
        (Math.max(0, chosen) + delta + matches.length) % matches.length
      ],
    });
  return (
    <section className="reader" aria-label={t("Conversation", "对话内容")}>
      <div className="readerTop">
        <button
          className="icon smallBack"
          onClick={back}
          aria-label={t("Back to results", "返回列表")}
        >
          <ArrowLeft />
        </button>
        {thread && (
          <>
            <div className="threadName">
              <h1 title={thread.title}>{thread.title}</h1>
              <small>
                {label(thread.source)} · {day(thread.last, true)} ·{" "}
                {thread.prompts} {t("prompts", "次提问")}
              </small>
            </div>
            <button
              className="icon"
              disabled={saving}
              aria-label={t("Export private Markdown", "导出私人 Markdown")}
              title={t("Export private Markdown", "导出私人 Markdown")}
              onClick={save}
            >
              {saving ? <LoaderCircle className="spin" /> : <Download />}
            </button>
          </>
        )}
      </div>
      {matches.length > 1 && (
        <div className="matches">
          <button
            className="icon"
            aria-label={t("Previous matching message", "上一条命中消息")}
            onClick={() => step(-1)}
          >
            <ChevronLeft />
          </button>
          <span role="status">
            {chosen < 0 ? "–" : chosen + 1} / {matches.length}
            {t(" matching messages", " 条命中消息")}
          </span>
          <button
            className="icon"
            aria-label={t("Next matching message", "下一条命中消息")}
            onClick={() => step(1)}
          >
            <ChevronRight />
          </button>
        </div>
      )}
      {linkError && <p role="alert">{linkError}</p>}
      {thread?.links.length ? (
        <div className="links">
          <span>{t("Related records", "关联记录")}</span>
          {thread.links.map((v, i) => (
            <button key={v.id} onClick={() => go({ id: v.id })}>
              {label(v.source)} {i + 1}
              <ArrowRight size={13} />
            </button>
          ))}
        </div>
      ) : null}
      <div className="turns" ref={panel}>
        {error ? (
          <div role="alert" className="notice">
            {error}
          </div>
        ) : thread ? (
          thread.messages.map((m) => (
            <Turn
              key={m.seq}
              q={q}
              hit={!!q && m.seq === jump.seq}
              message={m}
            />
          ))
        ) : (
          <div className="notice">
            <LoaderCircle className="spin" />
          </div>
        )}
      </div>
      {n > PAGE && (
        <div className="pager">
          <button
            disabled={!start}
            onClick={() => page(Math.max(start - PAGE, 0))}
          >
            <ChevronLeft />
            {t("Earlier", "上一页")}
          </button>
          <span>
            {start + 1}–{Math.min(n, start + PAGE)} / {n}
          </span>
          <button
            disabled={start + PAGE >= n}
            onClick={() => page(start + PAGE)}
          >
            {t("Later", "下一页")}
            <ChevronRight />
          </button>
        </div>
      )}
    </section>
  );
}

export function Reader({
  s,
  facets,
  initial,
  jump,
  year,
  changeYear,
}: {
  s: Summary;
  facets?: Facets;
  initial: Find;
  jump?: Jump;
  year: number;
  changeYear: (y: number) => void;
}) {
  const { t, day } = useLang(),
    label = useLabel();
  const lastYear = useRef(year);
  const [filter, set] = useState<Find>(initial);
  const [current, go] = useState<Jump | undefined>(jump);
  const [opened, focus] = useState(!!jump);
  const [result, update] = useState<Result>({ items: [], more: false });
  const [advanced, more] = useState(
    !!(initial.role || initial.before || initial.after || initial.model),
  );
  const [error, fail] = useState("");
  const [loading, wait] = useState(true);
  const list = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const serial = useRef(0);
  const q = filter.q?.trim() || "";
  const invalid = !!(
    filter.after &&
    filter.before &&
    filter.after > filter.before
  );
  const includeExtra = !!filter.extra || !s.inventory.length;
  const sources =
    includeExtra && facets ? facets.sources : s.inventory.map((v) => v.source);
  const models = facets?.models || s.models.map((v) => v.name);
  const change = (data: Find) => {
    set({ ...filter, ...data });
    go(undefined);
    focus(false);
    update({ items: [], more: false });
  };
  const select = (j: Jump) => {
    go(j);
    focus(true);
  };
  function load(append = false) {
    const id = ++serial.current;
    fail("");
    wait(true);
    api<Result>("search", {
      ...filter,
      extra: includeExtra,
      year,
      offset: append ? result.items.length : 0,
    })
      .then(
        (rows) => {
          if (id !== serial.current) return;
          update(
            append
              ? { items: [...result.items, ...rows.items], more: rows.more }
              : rows,
          );
          if (!append) {
            if (list.current) list.current.scrollTop = 0;
            go(
              (c) =>
                c ||
                (rows.items[0]
                  ? { id: rows.items[0].id, seq: rows.items[0].hit }
                  : undefined),
            );
          }
        },
        (e) => {
          if (serial.current === id) fail(problem(e, t));
        },
      )
      .finally(() => {
        if (serial.current === id) wait(false);
      });
  }
  useLayoutEffect(() => {
    if (lastYear.current !== year) {
      lastYear.current = year;
      update({ items: [], more: false });
      go(undefined);
      focus(false);
      if (year && (filter.day || filter.after || filter.before)) {
        set((f) => ({ ...f, day: "", after: "", before: "" }));
        return;
      }
    }
    if (invalid) {
      wait(false);
      update({ items: [], more: false });
      fail("");
      return;
    }
    wait(true);
    const timer = setTimeout(() => load(), q ? 190 : 0);
    return () => {
      clearTimeout(timer);
      serial.current++;
    };
  }, [filter, year]);
  useEffect(() => {
    function keys(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        focus(false);
        requestAnimationFrame(() => search.current?.focus());
      }
      if (e.key === "Escape" && opened) focus(false);
    }
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  }, [opened]);
  const reset = () => {
    update({ items: [], more: false });
    set({});
    go(undefined);
    focus(false);
    changeYear(0);
  };
  return (
    <main id="main" className={"archive " + (opened ? "reading" : "")}>
      <aside className="results" aria-label={t("Search results", "搜索结果")}>
        <div className="findTools">
          <div className="queryRow">
            <Search size={19} />
            <input
              name="query"
              autoComplete="off"
              spellCheck={false}
              aria-label={t("Search all messages", "搜索所有消息")}
              placeholder={t("Search conversations…", "搜索标题与对话全文…")}
              ref={search}
              value={filter.q || ""}
              maxLength={240}
              onChange={(e) => change({ q: e.target.value })}
            />
            {filter.q ? (
              <button
                className="icon"
                aria-label={t("Clear search", "清空搜索")}
                onClick={() => change({ q: "" })}
              >
                <X />
              </button>
            ) : (
              <kbd>{navigator.platform.includes("Mac") ? "⌘" : "Ctrl"} K</kbd>
            )}
          </div>
          <div className="filterRow">
            <select
              aria-label={t("Tool", "工具")}
              value={filter.source || ""}
              onChange={(e) => change({ source: e.target.value })}
            >
              <option value="">{t("All tools", "所有工具")}</option>
              {sources.map((v) => (
                <option value={v} key={v}>
                  {label(v)}
                </option>
              ))}
            </select>
            <button
              className={"minor " + (advanced ? "active" : "")}
              aria-pressed={advanced}
              onClick={() => more(!advanced)}
            >
              <SlidersHorizontal size={15} />
              {t("Filters", "筛选")}
            </button>
          </div>
          {advanced && (
            <div className="advanced">
              <select
                aria-label={t("Author", "角色")}
                value={filter.role || ""}
                onChange={(e) => change({ role: e.target.value })}
              >
                <option value="">{t("Both sides", "双方消息")}</option>
                <option value="user">{t("My prompts", "我的提问")}</option>
                <option value="assistant">{t("Replies", "助手回复")}</option>
              </select>
              <select
                aria-label={t("Model", "模型")}
                value={filter.model || ""}
                onChange={(e) => change({ model: e.target.value })}
              >
                <option value="">{t("All models", "全部模型")}</option>
                {models.map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
              <label>
                {t("From", "从")}
                <input
                  type="date"
                  min="2000-01-01"
                  max="2099-12-31"
                  aria-invalid={invalid}
                  value={filter.after || ""}
                  onChange={(e) => {
                    changeYear(0);
                    change({ after: e.target.value, day: "" });
                  }}
                />
              </label>
              <label>
                {t("To", "到")}
                <input
                  type="date"
                  min="2000-01-01"
                  max="2099-12-31"
                  aria-invalid={invalid}
                  value={filter.before || ""}
                  onChange={(e) => {
                    changeYear(0);
                    change({ before: e.target.value, day: "" });
                  }}
                />
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={includeExtra}
                  disabled={!s.inventory.length}
                  onChange={(e) =>
                    change({
                      extra: e.target.checked,
                      source:
                        !e.target.checked &&
                        !s.inventory.some((v) => v.source === filter.source)
                          ? ""
                          : filter.source,
                    })
                  }
                />
                {t("Include subagents and copies", "包含子代理与关联副本")}
              </label>
            </div>
          )}
          {filter.day && (
            <button className="dayChip" onClick={() => change({ day: "" })}>
              {day(filter.day, true)}
              <X size={14} />
            </button>
          )}
          <div className="row infoLine">
            <span role="status">
              {loading
                ? t("Searching…", "搜索中…")
                : result.items.length +
                  (result.more ? "+" : "") +
                  t(" conversations", " 段对话")}
            </span>
            {Object.values(filter).some(Boolean) || year ? (
              <button className="textBtn" onClick={reset}>
                {t("Reset", "重置")}
              </button>
            ) : null}
          </div>
        </div>
        <div className="hitList" ref={list}>
          {invalid ? (
            <p role="alert">
              {t(
                "The end date must be on or after the start date.",
                "结束日期不能早于起始日期。",
              )}
            </p>
          ) : error ? (
            <p role="alert">{error}</p>
          ) : !loading && !result.items.length ? (
            <div className="empty">
              <Search />
              <h3>{t("No matches", "没有找到对话")}</h3>
              <button onClick={reset} className="inlineAction">
                {t("Clear filters", "清空筛选")}
              </button>
            </div>
          ) : null}
          {result.items.map((r: Hit) => (
            <button
              key={r.id}
              className={"hit " + (r.id === current?.id ? "selected" : "")}
              aria-current={r.id === current?.id ? "true" : undefined}
              onClick={() => select({ id: r.id, seq: r.hit })}
            >
              <div>
                <span>
                  {label(r.source)}
                  {r.auxiliary
                    ? t(" · Child", " · 子代理")
                    : r.relation
                      ? t(" · Copy", " · 副本")
                      : ""}
                </span>
                <time>{day(r.matched, true)}</time>
              </div>
              <strong>
                <Highlight body={r.title} q={q} />
              </strong>
              <p>
                <Highlight body={r.excerpt} q={q} />
              </p>
            </button>
          ))}
          {result.more && (
            <button
              className="more"
              disabled={loading}
              onClick={() => load(true)}
            >
              {t("Load more", "加载更多")}
              <ArrowRight size={15} />
            </button>
          )}
        </div>
      </aside>
      {current ? (
        <Conversation
          filter={filter}
          year={year}
          key={current.id + "-" + current.seq}
          jump={current}
          q={q}
          go={select}
          back={() => focus(false)}
        />
      ) : (
        <section className="reader empty">
          <MessageSquare />
          <span>{t("Choose a conversation", "选择一段对话")}</span>
        </section>
      )}
    </main>
  );
}
