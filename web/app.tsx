import { createRoot } from "react-dom/client";
import { useState, useEffect, useRef } from "react";
import {
  Database,
  ChevronDown,
  Languages,
  LoaderCircle,
  Compass,
  LibraryBig,
  BookOpen,
  LockKeyhole,
  ArrowRight,
} from "lucide-react";
import {
  Lang,
  Labels,
  api,
  showSample,
  type Locale,
  type Summary,
  type Facets,
  type Status,
  type SourceList,
  type Find,
  type Jump,
  problem,
  useLang,
} from "./data";
import { Story } from "./Story";
import { Atlas } from "./Atlas";
import { Reader } from "./Reader";
import { Sources } from "./Sources";

type Page = "story" | "atlas" | "reader" | "sources";

function Mark() {
  return (
    <svg
      viewBox="0 0 40 40"
      width="40"
      height="40"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M10 18a10.1 10.1 0 0 1 20 0 Q26 20 21 17 T10 18"
        fill="currentColor"
      />
      <path
        d="M6 23 Q12 18 20 22 T34 21 M9 28 Q14 24 20 27 T31 27 M14 32 Q17 30 21 32 L25 33"
        stroke="currentColor"
        strokeWidth={2.3}
        strokeLinecap="round"
      />
    </svg>
  );
}
function App({
  toggle,
  sample,
}: {
  toggle: () => void;
  sample: (yes: boolean) => void;
}) {
  const { t, zh } = useLang();
  const [tab, setTab] = useState<Page>("story");
  const [year, pick] = useState(0);
  const [source, select] = useState("");
  const [readerYear, chooseYear] = useState(0);
  const [facets, setFacets] = useState<Facets>();
  const chapter = useRef(0);
  const [library, set] = useState<SourceList>();
  const [status, info] = useState<Status>();
  const [s, display] = useState<Summary>();
  const [query, find] = useState<Find>({});
  const [target, hit] = useState<Jump>();
  const [error, fail] = useState("");
  const [pending, start] = useState(false);
  const version = useRef(0);
  const top = useRef<HTMLButtonElement>(null);
  const canRecap = !!s?.inventory.length;
  const blank = !canRecap && !s?.excluded.auxiliary;
  const show = blank || (!canRecap && tab !== "reader") ? "sources" : tab;
  const go = (page: Page) => {
    if (page === "reader" && show !== "reader") {
      find({});
      hit(undefined);
      chooseYear(0);
      api<Facets>("facets").then(setFacets, () => setFacets(undefined));
    }
    setTab(page);
    window.scrollTo(0, 0);
  };
  const refresh = async (
    initial = false,
    requestedYear = year,
    requestedSource = source,
  ) => {
    const i = ++version.current;
    try {
      start(true);
      fail("");
      const [result, sources, state] = await Promise.all([
        api<Summary>("summary", {
          year: requestedYear,
          source: requestedSource,
        }),
        api<SourceList>("sources"),
        api<Status>("status"),
      ]);
      if (i !== version.current) return;
      set(sources);
      info(state);
      if (!result.inventory.length) {
        select("");
        pick(0);
        display(result);
        setTab("sources");
        return;
      }
      const preferred =
        initial || (requestedYear && !result.years.includes(requestedYear))
          ? result.years[0] || 0
          : requestedYear;
      if (
        requestedSource &&
        !result.inventory.some((v) => v.source === requestedSource)
      ) {
        return await refresh(false, 0, "");
      }
      let next = result;
      if (preferred !== requestedYear)
        next = await api<Summary>("summary", {
          year: preferred,
          source: requestedSource,
        });
      if (i !== version.current) return;
      if (initial || s?.year !== preferred || source !== requestedSource)
        chapter.current = 0;
      display(next);
      pick(preferred);
      select(requestedSource);
    } catch (e) {
      if (i === version.current) fail(problem(e, t));
    } finally {
      if (i === version.current) start(false);
    }
  };
  useEffect(() => {
    void refresh(true);
  }, []);
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if (
        (e.metaKey || e.ctrlKey) &&
        e.key.toLowerCase() === "k" &&
        show !== "reader" &&
        !document.querySelector("dialog[open]") &&
        !blank
      ) {
        e.preventDefault();
        go("reader");
        setTimeout(
          () =>
            document
              .querySelector<HTMLInputElement>(".queryRow input")
              ?.focus(),
          60,
        );
      }
    };
    document.addEventListener("keydown", f);
    return () => document.removeEventListener("keydown", f);
  }, [show, blank, source]);
  function explore(filter: Find = {}, jump?: Jump) {
    go("reader");
    find({ source, ...filter });
    chooseYear(year);
    hit(jump);
  }
  if (error || !library || !status || !s)
    return (
      <main id="main" className="startup">
        <div className="brand">
          <Mark />
          Tidetape
        </div>
        {error ? (
          <div className="notice" role="alert">
            <LockKeyhole size={18} />
            {error}
          </div>
        ) : (
          <LoaderCircle className="spin" />
        )}
      </main>
    );
  const pages = [
    { id: "story", title: t("Recap", "回顾"), Icon: BookOpen },
    { id: "atlas", title: t("Atlas", "轨迹"), Icon: Compass },
    { id: "reader", title: t("Archive", "对话"), Icon: LibraryBig },
  ] as const;
  const options = s.inventory;
  const story = show === "story";
  const inReader = show === "reader";
  const yearList = inReader && facets ? facets.years : s.years;
  const toolFilter = (
    <div className="pick optional">
      <select
        value={source}
        onChange={(e) => refresh(false, year, e.target.value)}
        aria-label={t("Filter by tool", "按工具筛选")}
      >
        <option value="">{t("All tools", "全部工具")}</option>
        {options.map((o) => (
          <option value={o.source} key={o.source}>
            {library.labels[o.source]}
          </option>
        ))}
      </select>
      <ChevronDown />
    </div>
  );
  return (
    <Labels.Provider value={library.labels}>
      <div className={"app " + show + "App"}>
        <a href="#main" className="skip">
          {t("Skip to content", "跳到内容")}
        </a>
        <header className={"topbar " + (story ? "overArt" : "")}>
          <div className="homeBlock">
            <button
              type="button"
              ref={top}
              className="brand"
              onClick={() => go(canRecap ? "story" : "sources")}
            >
              <Mark />
              <span translate="no">Tidetape</span>
            </button>
            {status.preview ? (
              <button
                className="demoTag exitDemo"
                onClick={() => sample(false)}
              >
                {t("Exit sample", "退出示例")}
              </button>
            ) : (
              status.demo && (
                <span className="demoTag">{t("Sample", "示例")}</span>
              )
            )}
          </div>
          {!blank && (
            <nav aria-label={t("Main", "主导航")}>
              {pages
                .filter(({ id }) => canRecap || id === "reader")
                .map(({ id, title, Icon }) => (
                  <button
                    key={id}
                    aria-current={show === id ? "page" : undefined}
                    onClick={() => go(id)}
                  >
                    <Icon size={16} />
                    {title}
                  </button>
                ))}
              <button
                className="mobileSources"
                onClick={() => go("sources")}
                aria-current={show === "sources" ? "page" : undefined}
              >
                <Database />
                {t("Sources", "来源")}
              </button>
            </nav>
          )}
          <div className="topTools">
            {show !== "sources" && (
              <>
                {show === "atlas" && toolFilter}
                {show === "story" && source && (
                  <button
                    className="textBtn"
                    onClick={() => refresh(false, year, "")}
                  >
                    {library.labels[source]} ×
                  </button>
                )}
                <div className="pick">
                  <select
                    value={inReader ? readerYear : year}
                    onChange={(e) => {
                      const y = +e.target.value;
                      if (inReader) chooseYear(y);
                      else void refresh(false, y, source);
                    }}
                    aria-label={t("Year", "年份")}
                  >
                    <option value={0}>{t("All years", "全部年份")}</option>
                    {yearList.map((y) => (
                      <option key={y} value={y}>
                        {y}
                      </option>
                    ))}
                  </select>
                  <ChevronDown />
                </div>
              </>
            )}
            <button
              type="button"
              onClick={toggle}
              className="icon lang"
              aria-label={zh ? "English" : "切换到中文"}
              title={zh ? "English" : "中文"}
            >
              <Languages />
            </button>
            <button
              className="topSources"
              aria-label={t("Sources", "来源")}
              aria-current={show === "sources" ? "page" : undefined}
              onClick={() => go("sources")}
            >
              <Database size={16} />
              <span>{t("Sources", "来源")}</span>
            </button>
          </div>
          {pending && <i className="working" />}
        </header>
        {show === "sources" ? (
          <Sources
            key={status.demo ? "sample" : "library"}
            preview={() => sample(true)}
            sources={library}
            status={status}
            first={blank}
            refresh={() => refresh(blank)}
            openStory={canRecap ? () => go("story") : undefined}
          />
        ) : show === "reader" ? (
          <Reader
            s={s}
            facets={facets}
            initial={query}
            jump={target}
            year={readerYear}
            changeYear={chooseYear}
          />
        ) : show === "atlas" ? (
          <Atlas
            toolFilter={toolFilter}
            key={s.year + source}
            s={s}
            source={source}
            explore={explore}
          />
        ) : (
          <Story
            chapter={chapter}
            key={s.year + source}
            s={s}
            explore={explore}
            atlas={() => go("atlas")}
            demo={status.demo}
          />
        )}
      </div>
    </Labels.Provider>
  );
}
function Root() {
  const [preview, switchTo] = useState(false);
  const sample = (yes: boolean) => {
    showSample(yes);
    switchTo(yes);
    window.scrollTo(0, 0);
  };
  const [lang, set] = useState<Locale>(() =>
    navigator.language.toLowerCase().startsWith("zh") ? "zh" : "en",
  );
  useEffect(() => {
    document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  }, [lang]);
  return (
    <Lang.Provider value={lang}>
      {/* Changing libraries unmounts the entire previous navigation and its requests. */}
      <App
        key={preview ? "sample" : "private"}
        sample={sample}
        toggle={() => set(lang === "zh" ? "en" : "zh")}
      />
    </Lang.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<Root />);
