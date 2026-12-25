import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  Download,
  Expand,
  Minimize,
  Pause,
  Play,
  RefreshCcw,
  ImageDown,
  Images,
  BookOpen,
  X,
  LoaderCircle,
  Sun,
} from "lucide-react";
import {
  useLang,
  useLabel,
  showDialog,
  useMotion,
  art,
  scenes,
  type Explore,
  type Summary,
} from "./data";
import { plates } from "./plates";
import { Bands, Tide, Water } from "./charts";
import { savePlates } from "./export";
import { saveAlbum } from "./album";

export function Story({
  s,
  explore,
  atlas,
  demo,
  chapter,
}: {
  s: Summary;
  explore: Explore;
  atlas: () => void;
  demo: boolean;
  chapter: { current: number };
}) {
  const { t, zh, day } = useLang();
  const label = useLabel();
  const all = plates(s, t, label, day);
  const [index, indexTo] = useState(chapter.current);
  const [playing, play] = useState(false);
  const [full, expand] = useState(false);
  const [still, freeze] = useState(false);
  const [progress, track] = useState(0);
  const [saving, save] = useState(0);
  const [error, setError] = useState(false);
  const [ready, loaded] = useState(-1);
  const dialog = useRef<HTMLDialogElement>(null);
  const swipe = useRef<number[]>([]);
  const motion = useMotion();
  const p = all[index],
    final = index === all.length - 1;
  const move = (i: number) => {
    chapter.current = Math.min(all.length - 1, Math.max(i, 0));
    indexTo(chapter.current);
    track(0);
  };
  const toggle = () => {
    if (playing) {
      play(false);
      return;
    }
    if (index === 0 || final) move(1);
    play(true);
  };
  useEffect(() => {
    const img = new Image();
    let active = true;
    img.src = art(scenes[index]);
    function done() {
      if (!active) return;
      loaded(index);
      if (index < scenes.length - 1) new Image().src = art(scenes[index + 1]);
    }
    img.decode().then(done, done);
    if (final) play(false);
    return () => {
      active = false;
    };
  }, [index]);
  useEffect(() => {
    if (!playing || ready !== index || final) return;
    let since = performance.now();
    const timer = setInterval(() => {
      const now = performance.now();
      if (!document.hidden) {
        const delta = (now - since) / 9000;
        track((v) => v + delta);
      }
      since = now;
    }, 90);
    return () => clearInterval(timer);
  }, [playing, ready, index]);
  useEffect(() => {
    if (progress >= 1) move(index + 1);
  }, [progress, index]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        dialog.current?.open ||
        e.altKey ||
        e.ctrlKey ||
        e.metaKey ||
        (e.target instanceof Element &&
          e.target.closest("select,input,textarea,[role=menu]"))
      )
        return;
      if (e.key === "ArrowRight") move(index + 1);
      if (e.key === "ArrowLeft") move(index - 1);
      if (e.key === "Home") move(0);
      if (e.key === "End") move(7);
      if (
        e.key === " " &&
        !(e.target instanceof Element && e.target.closest("button,a"))
      ) {
        e.preventDefault();
        toggle();
      }
      if (e.key === "Escape" && full) {
        document.exitFullscreen?.().catch(() => {});
        expand(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  useEffect(() => {
    const change = () => expand(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", change);
    return () => document.removeEventListener("fullscreenchange", change);
  }, []);
  const fullscreen = async () => {
    if (full) {
      if (document.fullscreenElement) await document.exitFullscreen();
      expand(false);
    } else {
      try {
        await document.documentElement.requestFullscreen();
      } catch {
        /* iPhone uses the edge-to-edge layout. */
      }
      expand(true);
    }
  };
  const openShare = (event: React.MouseEvent<HTMLButtonElement>) => {
    play(false);
    setError(false);
    showDialog(event.currentTarget, dialog.current);
  };
  const write = async (which: number | "all" | "album") => {
    save(1);
    setError(false);
    try {
      if (which === "album") await saveAlbum(s, t, label, day, demo, save);
      else await savePlates(s, which, t, label, day, demo, save);
      dialog.current?.close();
    } catch {
      setError(true);
    } finally {
      save(0);
    }
  };
  const open = (...args: Parameters<Explore>) => {
    if (document.fullscreenElement) void document.exitFullscreen();
    explore(...args);
  };
  const k = t("Save recap", "保存回顾");
  return (
    <main
      id="main"
      className={"story scene" + index + (full ? " wide" : "")}
      aria-label={t("Personal recap", "个人回顾")}
      onTouchStart={(e) => {
        swipe.current = [e.touches[0].clientX, e.touches[0].clientY];
      }}
      onTouchEnd={(e) => {
        if (dialog.current?.open || !swipe.current.length) return;
        const [x, y] = swipe.current;
        const dx = e.changedTouches[0].clientX - x;
        if (
          Math.abs(dx) > 55 &&
          Math.abs(dx) > Math.abs(e.changedTouches[0].clientY - y) * 1.7
        )
          move(index + (dx < 0 ? 1 : -1));
      }}
    >
      <div className="illustration" aria-hidden="true">
        {scenes.map((src, i) =>
          Math.abs(index - i) <= 1 ? (
            <img
              key={src}
              className={index === i ? "visible" : ""}
              src={art(src)}
              width="1672"
              height="941"
              fetchPriority={i === index ? "high" : "low"}
              alt=""
            />
          ) : null,
        )}
        <Water index={index} quiet={still} />
        <div className="shade" />
      </div>
      <div className="storyBody">
        <section
          className={"plate " + (index === 0 ? "cover" : "")}
          key={index}
          aria-live="polite"
          aria-atomic="true"
        >
          <div className="eyebrow">
            <i />
            {index === 0 ? String(p.value) : "0" + (index + 1)}
            <b>·</b>
            {index === 0 ? p.heading : p.name}
          </div>
          {index === 0 ? (
            <>
              <h1>
                {zh
                  ? s.year
                    ? "这一年，"
                    : "一路上，"
                  : s.year
                    ? "A year of"
                    : "A life of"}
                <br />
                <em>{t("asking.", "你问过的事")}</em>
              </h1>
              <p>{p.copy}</p>
              <button className="primary heroButton" onClick={toggle}>
                <Play size={16} fill="currentColor" strokeWidth={1.5} />
                {t("Play my recap", "播放我的回顾")}
              </button>
            </>
          ) : (
            <>
              <h1 className="metricTitle">{p.heading}</h1>
              <div
                className={"metricValue " + (p.value.length > 12 ? "long" : "")}
              >
                {p.value}
              </div>
              {p.chart === "tides" && <Tide s={s} />}
              <p>{p.copy}</p>
              {p.chart && p.chart !== "tides" && <Bands s={s} mode={p.chart} />}
              {p.stats && (
                <div className={"plateStats " + (final ? "ending" : "")}>
                  {p.stats.map((item) =>
                    item.filter ? (
                      <button
                        key={item.name}
                        onClick={() => open(item.filter!)}
                      >
                        <span>{item.name}</span>
                        <b>{item.value}</b>
                      </button>
                    ) : (
                      <div key={item.name}>
                        <span>{item.name}</span>
                        <b>{item.value}</b>
                      </div>
                    ),
                  )}
                </div>
              )}
              {p.action && (
                <button
                  className="inlineAction"
                  onClick={() => open(p.filter || {}, p.jump)}
                >
                  {p.action}
                  <ArrowUpRight size={16} />
                </button>
              )}
              {final && (
                <div className="actions">
                  <button className="primary" onClick={openShare}>
                    <Download size={17} />
                    {k}
                  </button>
                  <button
                    className="inlineAction"
                    onClick={() => {
                      if (document.fullscreenElement)
                        void document.exitFullscreen();
                      atlas();
                    }}
                  >
                    {t("Explore atlas", "探索轨迹")}
                    <ArrowRight size={16} />
                  </button>
                </div>
              )}
            </>
          )}
        </section>
      </div>
      <div className="deckControls">
        <div className="controls">
          <div className="buttonGroup">
            <button
              className="icon circle"
              onClick={() => move(index - 1)}
              disabled={!index}
              aria-label={t("Previous chapter", "上一章")}
            >
              <ArrowLeft />
            </button>
            <button
              className="icon circle"
              onClick={() => (final ? move(0) : move(index + 1))}
              aria-label={
                final ? t("Restart", "回到开头") : t("Next chapter", "下一章")
              }
            >
              {final ? <RefreshCcw /> : <ArrowRight />}
            </button>
            {index > 0 && !final && (
              <button
                className="icon"
                onClick={toggle}
                aria-label={playing ? t("Pause", "暂停") : t("Play", "播放")}
              >
                {playing ? <Pause /> : <Play />}
              </button>
            )}
            <span className="chapterName">{p.name}</span>
          </div>
          <div className="buttonGroup">
            {motion && (
              <button
                className={"icon air " + (still ? "dim" : "")}
                aria-pressed={!still}
                aria-label={t("Ambient motion", "环境动效")}
                title={t("Ambient motion", "环境动效")}
                onClick={() => freeze(!still)}
              >
                <Sun />
              </button>
            )}
            <button
              className="icon"
              aria-label={k}
              title={k}
              onClick={openShare}
            >
              <Download />
            </button>
            <button
              className="icon"
              aria-label={
                full
                  ? t("Exit full screen", "退出全屏")
                  : t("Full screen", "全屏")
              }
              title={t("Full screen", "全屏")}
              onClick={fullscreen}
            >
              {full ? <Minimize /> : <Expand />}
            </button>
          </div>
        </div>
        <div className="scrubber">
          <span>0{index + 1}</span>
          {all.map((page, i) => (
            <button
              aria-label={page.name}
              aria-current={index === i ? "step" : undefined}
              key={i}
              onClick={() => move(i)}
              title={page.name}
            >
              <i>
                <b
                  style={{
                    transform:
                      "scaleX(" +
                      (i < index
                        ? 1
                        : i === index
                          ? playing || progress
                            ? progress
                            : 1
                          : 0) +
                      ")",
                  }}
                />
              </i>
            </button>
          ))}
          <span>08</span>
        </div>
      </div>
      <dialog
        ref={dialog}
        aria-labelledby="shareTitle"
        onCancel={(e) => {
          if (saving) e.preventDefault();
        }}
      >
        <div className="dialogIn">
          <div className="row">
            <h2 id="shareTitle">{k}</h2>
            <button
              className="icon"
              aria-label={t("Close", "关闭")}
              disabled={!!saving}
              onClick={() => dialog.current?.close()}
            >
              <X />
            </button>
          </div>
          <p>
            {t(
              "Files include dates, tool names and counts. Conversations, paths and model names stay private. The model page becomes a streak card.",
              "文件会包含日期、工具名和统计数字。不会放入对话、路径和模型名，模型页会换成连续提问天数。",
            )}
          </p>
          <button
            className="choice"
            disabled={!!saving}
            onClick={() => write(index)}
          >
            <ImageDown />
            <span>
              {t("This chapter", "保存当前页")}
              <small>PNG · 1920 × 1080</small>
            </span>
          </button>
          <button
            className="choice"
            disabled={!!saving}
            onClick={() => write("all")}
          >
            <Images />
            <span>
              {t("All eight chapters", "保存全部 8 页")}
              <small>ZIP · 8 PNG</small>
            </span>
          </button>
          <button
            className="choice"
            disabled={!!saving}
            onClick={() => write("album")}
          >
            <BookOpen />
            <span>
              {t("Interactive book", "离线交互画册")}
              <small>
                {t(
                  "HTML · Open in a browser, even offline",
                  "HTML · 无需安装，浏览器离线打开",
                )}
              </small>
            </span>
          </button>
          {saving > 0 && (
            <div className="notice" role="status">
              <LoaderCircle className="spin" />
              {t("Rendering", "正在绘制")} {saving} / 8
            </div>
          )}
          {error && (
            <div role="alert">
              {t(
                "Export failed. Reopen Tidetape and try again.",
                "导出失败，请重新打开 Tidetape 后再试。",
              )}
            </div>
          )}
        </div>
      </dialog>
    </main>
  );
}
