import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  ArrowRight,
  LoaderCircle,
  Info,
  Search,
} from "lucide-react";
import {
  useLang,
  useLabel,
  api,
  fmt,
  compact,
  isoDay,
  type Echo,
  type Explore,
  type Summary,
  problem,
} from "./data";
import { Bands, Tide } from "./charts";

function Calendar({ s, explore }: { s: Summary; explore: Explore }) {
  const { t, zh, day } = useLang();
  const [yr, set] = useState(s.year || +s.peak.slice(0, 4) || s.years[0]);
  const [hot, hover] = useState("");
  const [focus, go] = useState(s.peak);
  const [x, select] = useState(s.peak);
  const selected = hot || x;
  if (!yr || !s.active) return null;
  const first = new Date(yr, 0, 1);
  const delta = (first.getDay() + 6) % 7;
  const len = new Date(yr, 1, 29).getMonth() === 1 ? 366 : 365;
  const cols = Math.ceil((delta + len) / 7);
  const dates = Array.from({ length: len }, (_, i) => {
    const dt = new Date(yr, 0, i + 1);
    return isoDay(yr, dt.getMonth(), dt.getDate());
  });
  const max = Math.max(1, ...dates.map((d) => s.dates[d] || 0));
  const start = (m: number) =>
    1 + Math.floor((delta + dates.indexOf(isoDay(yr, m, 1))) / 7);
  const active = focus?.startsWith(String(yr)) ? focus : dates[0];
  return (
    <section className="calendar block">
      <div className="row">
        <h2>{t("Days in conversation", "对话日历")}</h2>
        {!s.year && (
          <select
            aria-label={t("Calendar year", "日历年份")}
            value={yr}
            onChange={(e) => {
              set(+e.target.value);
              select("");
            }}
          >
            {s.years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        )}
      </div>
      <div className="calendarScroll">
        <div className="calendarInside" onMouseLeave={() => hover("")}>
          <div className="weekLabels">
            {[0, 2, 4, 6].map((i) => (
              <span key={i}>
                {zh
                  ? "一二三四五六日"[i]
                  : ["Mon", "", "Wed", "", "Fri", "", "Sun"][i]}
              </span>
            ))}
          </div>
          <div
            className="calCols"
            style={{ gridTemplateColumns: `repeat(${cols},1fr)` }}
          >
            {Array.from({ length: 12 }, (_, m) => (
              <span
                key={m}
                className="mon"
                style={{ gridColumn: start(m) + " / span 3", gridRow: 1 }}
              >
                {zh
                  ? m + 1 + "月"
                  : new Date(yr, m, 1).toLocaleDateString("en-US", {
                      month: "short",
                    })}
              </span>
            ))}
            {dates.map((d, i) => {
              const n = s.dates[d] || 0;
              const c = n ? Math.max(1, Math.ceil(5 * Math.sqrt(n / max))) : 0;
              return (
                <button
                  key={d}
                  className={"cell shade" + c}
                  style={{
                    gridRow: 2 + ((delta + i) % 7),
                    gridColumn: 1 + Math.floor((delta + i) / 7),
                  }}
                  aria-label={d + " · " + n}
                  aria-pressed={d === selected}
                  onMouseEnter={() => hover(d)}
                  tabIndex={d === active ? 0 : -1}
                  onFocus={() => {
                    go(d);
                    select(d);
                  }}
                  data-day={d}
                  onKeyDown={(e) => {
                    const diff: Record<string, number> = {
                      ArrowRight: 7,
                      ArrowLeft: -7,
                      ArrowUp: -1,
                      ArrowDown: 1,
                    };
                    if (diff[e.key]) {
                      e.preventDefault();
                      document
                        .querySelector<HTMLButtonElement>(
                          '[data-day="' + dates[i + diff[e.key]] + '"]',
                        )
                        ?.focus();
                    }
                  }}
                  onClick={() => {
                    select(d);
                    if (n) explore({ day: d, role: "user" });
                  }}
                />
              );
            })}
          </div>
        </div>
      </div>
      <div className="row calFoot">
        <span>
          {selected
            ? day(selected, true) +
              "  ·  " +
              fmt(s.dates[selected] || 0) +
              t(" prompts", " 次提问")
            : t(
                "Select a day to read its conversations.",
                "选择某一天，查看当天对话。",
              )}
        </span>
        <div className="scale">
          {t("Less", "少")}
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <i key={i} className={"shade" + i} />
          ))}
          {t("More", "多")}
        </div>
      </div>
    </section>
  );
}

function EchoPlot({ item }: { item: Echo }) {
  const { t } = useLang();
  const month = (d: string) => +d.slice(0, 4) * 12 + Number(d.slice(5, 7)) - 1;
  const start = month(item.start.day),
    end = month(item.end.day);
  const size = Math.min(36, end - start + 1);
  const buckets = Array<number>(size).fill(0);
  for (const [date, value] of Object.entries(item.months)) {
    const i = Math.floor(((month(date) - start) * size) / (end - start + 1));
    buckets[i] += value;
  }
  const max = Math.max(...buckets, 1);
  const total = buckets.reduce((a, b) => a + b, 0);
  return (
    <div
      className="echoBar"
      role="img"
      aria-label={t(
        `Mentions by month, ${total} prompts in all`,
        `每月提及的变化，共 ${total} 次提问`,
      )}
    >
      {buckets.map((n, i) => (
        <i
          key={i}
          className={n === max ? "high" : ""}
          style={{ height: Math.max(2, (40 * n) / max) }}
        />
      ))}
    </div>
  );
}

function Returns({
  s,
  source,
  explore,
}: {
  s: Summary;
  source: string;
  explore: Explore;
}) {
  const { t, day } = useLang(),
    label = useLabel();
  const [words, set] = useState<Echo[] | null>(null);
  const [idx, choose] = useState(0);
  const [error, fail] = useState("");
  useEffect(() => {
    let live = true;
    set(null);
    choose(0);
    api<Echo[]>("echoes", { year: s.year, source }).then(
      (res) => {
        if (live) set(res);
      },
      (e) => {
        if (live) fail(problem(e, t));
      },
    );
    return () => {
      live = false;
    };
  }, [s, source]);
  const item = words?.[idx];
  const span = item
    ? Math.round(
        (+new Date(item.end.day) - +new Date(item.start.day)) / 86400000,
      )
    : 0;
  const filter = { q: item?.word, role: "user" };
  return (
    <section className="block echoes">
      <div className="row">
        <h2>{t("What kept coming back", "回声")}</h2>
        <details className="help">
          <summary aria-label={t("How words are selected", "选词规则")}>
            <Info size={16} />
          </summary>
          <p>
            {t(
              "Repeated terms from the first 650 characters of prompts on different days and in different threads. A local heuristic for English and Chinese. Open search to find every literal match.",
              "从每次提问的前 650 个字符里寻找在不同日期、不同对话中反复出现的中英文词，仅在本机计算。点搜索可查找全文匹配。",
            )}
          </p>
        </details>
      </div>
      {!words && !error && (
        <p role="status" className="notice">
          <LoaderCircle className="spin" />
          {t("Tracing recurring words…", "正在寻找反复出现的词…")}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {words?.length === 0 && (
        <p className="subtle">
          {t(
            "Words will appear here when they recur over multiple dates and threads.",
            "当相同的词在不同日期和对话中出现时，它们会显示在这里。",
          )}
        </p>
      )}
      {item && (
        <>
          <div className="words">
            {words!.slice(0, 12).map((e, i) => (
              <button
                className={i === idx ? "sel" : ""}
                key={e.word}
                aria-pressed={i === idx}
                onClick={() => choose(i)}
              >
                {e.word}
              </button>
            ))}
          </div>
          <div className="echoMain">
            <div className="echoTitle">
              <h3>“{item.word}”</h3>
              <span>
                {t(
                  `You mentioned this on ${item.days} days in ${item.threads} conversations spanning ${span} days.`,
                  `从第一次到最近一次提及，相隔 ${span} 天。这个词出现在 ${item.days} 天、${item.threads} 段对话里。`,
                )}
              </span>
              <small>{item.sources.map(label).join("   ·   ")}</small>
            </div>
            <div className="endpoints">
              <button onClick={() => explore(filter, item.start)}>
                <span>
                  {t("First mention", "第一次提及")}
                  <b>{day(item.start.day, true)}</b>
                </span>
                <ArrowUpRight size={16} />
              </button>
              <EchoPlot item={item} />
              <button onClick={() => explore(filter, item.end)}>
                <span>
                  {t("Last mention", "最近一次提及")}
                  <b>{day(item.end.day, true)}</b>
                </span>
                <ArrowUpRight size={16} />
              </button>
            </div>
          </div>
          <button className="inlineAction" onClick={() => explore(filter)}>
            <Search size={16} />
            {t("Find every mention", "查找所有提及")}
            <ArrowRight size={16} />
          </button>
        </>
      )}
    </section>
  );
}

function Rankings({
  s,
  explore,
  kind,
}: {
  s: Summary;
  explore: Explore;
  kind: "sources" | "models";
}) {
  const { t } = useLang();
  const label = useLabel();
  const [expand, show] = useState(false);
  const rows = s[kind];
  const source = kind === "sources";
  return (
    <section className="ranks block">
      <div className="row">
        <h2>{source ? t("Tools", "工具") : t("Models", "模型")}</h2>
        <small>{t("Prompts", "提问次数")}</small>
      </div>
      {!rows.length && (
        <p className="subtle">
          {t("No matching records.", "没有相应的记录。")}
        </p>
      )}
      {rows.slice(0, expand ? undefined : 6).map((item) => (
        <button
          key={item.name}
          onClick={() =>
            explore({ [source ? "source" : "model"]: item.name, role: "user" })
          }
        >
          <span>{source ? label(item.name) : item.name}</span>
          <b>{fmt(item.n)}</b>
          <ChevronRight size={15} />
          <i
            style={{ width: Math.min(100, (100 * item.n) / rows[0].n) + "%" }}
          />
        </button>
      ))}
      {!source && (
        <small>
          {t(
            `Model recorded for ${fmt(s.modeled)} of ${fmt(s.prompts)} prompts.`,
            `${fmt(s.prompts)} 次提问中，${fmt(s.modeled)} 次有模型记录。`,
          )}
        </small>
      )}
      {rows.length > 6 && (
        <button className="inlineAction" onClick={() => show(!expand)}>
          {expand ? t("Show less", "收起") : t("Show more", "展开更多")}
        </button>
      )}
    </section>
  );
}

export function Atlas({
  s,
  source,
  explore,
  toolFilter,
}: {
  s: Summary;
  source: string;
  explore: Explore;
  toolFilter: ReactNode;
}) {
  const { zh, t, day } = useLang();
  const excluded = s.excluded;
  const metrics = [
    [t("Questions", "提问"), fmt(s.prompts)],
    [t("Conversations", "对话"), fmt(s.threads)],
    [t("Days active", "提问天数"), fmt(s.active)],
    [t("Longest streak", "连续天数"), fmt(s.streak)],
    [
      t("Reported tokens", "已报告 Token"),
      s.tokens ? compact(s.tokens, zh) : "–",
    ],
    [t("Tool calls", "工具调用"), s.tools ? fmt(s.tools) : "–"],
  ];
  return (
    <main className="atlas inner" id="main">
      <div className="mobileTools">{toolFilter}</div>
      <section className="atlasTop">
        <div>
          <div className="eyebrow">
            <i />
            {s.year || t("All years", "全部年份")}
          </div>
          <h1>{t("Your atlas", "对话轨迹")}</h1>
          <p>
            {s.active
              ? day(s.first, true) + "  –  " + day(s.last, true)
              : t("No dated prompts", "暂无带日期的提问")}
          </p>
        </div>
        <Tide s={s} />
      </section>
      <dl className="totals">
        {metrics.map(([name, v]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd title={name === metrics[4][0] ? fmt(s.tokens) : undefined}>
              {v}
            </dd>
          </div>
        ))}
      </dl>
      <div className="method">
        {t(
          `${fmt(s.measured)} conversations report tokens. `,
          `当前范围有 ${fmt(s.measured)} 段对话报告了 Token 用量。`,
        )}
        {!!s.undatedTotal &&
          t(
            `${fmt(s.undatedTotal)} undated prompts appear only in All years. `,
            `另有 ${fmt(s.undatedTotal)} 次提问缺少时间戳，只在全部年份中显示。`,
          )}
        <details>
          <summary>{t("How counts work", "统计口径")}</summary>
          <p>
            {t(
              `Dates use this computer’s local time. Unknown dates appear only under All years. Each author message counts as one prompt. Token totals follow the source and may include cache reads. Across the library we excluded ${excluded.linked} linked provider histories, ${excluded.copies} copies and ${excluded.auxiliary} child threads. Usage from linked providers is attributed to the parent.`,
              `日期按这台电脑的本地时间计算，日期未知的消息只进入全部年份。每条用户消息算一次提问。Token 按各工具上报的数值累计，可能包含缓存读取。全库统计排除了 ${excluded.linked} 份关联底层会话、${excluded.copies} 份副本和 ${excluded.auxiliary} 段子任务。关联底层会话的用量计入主对话。`,
            )}
          </p>
        </details>
      </div>
      <Calendar s={s} explore={explore} />
      <Returns s={s} source={source} explore={explore} />
      <div className="two">
        <Rankings kind="sources" s={s} explore={explore} />
        <Rankings kind="models" s={s} explore={explore} />
      </div>
      {s.active > 0 && (
        <div className="two">
          <section className="block">
            <h2>{t("Hour of day", "提问时段")}</h2>
            <Bands s={s} mode="hours" />
          </section>
          <section className="block">
            <h2>{t("By month", "每月提问")}</h2>
            <Bands s={s} mode="months" />
          </section>
        </div>
      )}
    </main>
  );
}
