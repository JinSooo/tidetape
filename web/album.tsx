/**
 * An offline copy is a rendered document. Only the visible fields below become
 * text. It never serializes a summary, a conversation ID or the live DOM.
 */
import { ArrowLeft, ArrowRight, Pause, Play, RefreshCcw } from "lucide-react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import {
  art,
  scenes,
  download,
  Lang,
  type Translate,
  type Summary,
} from "./data";
import { Bands, trace } from "./charts";
import { plates, type Plate } from "./plates";

async function asset(path: string) {
  const r = await fetch(path);
  if (!r.ok) throw new Error("asset");
  return r;
}

async function dataUrl(path: string) {
  const blob = await (await asset(path)).blob();
  return new Promise<string>((resolve, reject) => {
    const f = new FileReader();
    f.onerror = () => reject(new Error("asset"));
    f.onload = () => resolve(String(f.result));
    f.readAsDataURL(blob);
  });
}

function Paper({
  s,
  slides,
  images,
  logo,
  wave,
  t,
  demo,
}: {
  s: Summary;
  slides: Plate[];
  images: string[];
  logo: string;
  wave: string;
  t: Translate;
  demo: boolean;
}) {
  const zh = t("", "zh") === "zh";
  return (
    <Lang.Provider value={zh ? "zh" : "en"}>
      <div className="app storyApp">
        <header className="topbar overArt">
          <div className="brand" translate="no">
            <img src={logo} alt="" width={40} height={40} />
            Tidetape
          </div>
          {demo && <span className="demoTag">{t("Sample", "示例")}</span>}
          <span className="folio">{s.year || t("All years", "全部年份")}</span>
        </header>
        <main className="story scene0">
          <div className="illustration" aria-hidden="true">
            {images.map((src, i) => (
              <img key={i} className={!i ? "visible" : ""} src={src} alt="" />
            ))}
            <div className="shade" />
          </div>
          <div className="storyBody" aria-live="polite" aria-atomic="true">
            {slides.map((p, i) => (
              <section
                hidden={!!i}
                key={i}
                className={"plate " + (!i ? "cover" : "")}
              >
                <div className="eyebrow">
                  <i />
                  {i ? "0" + (i + 1) : p.value}
                  <b>·</b>
                  {i ? p.name : p.heading}
                </div>
                {i === 0 ? (
                  <h1>
                    {s.year
                      ? t("A year of", "这一年，")
                      : t("A life of", "一路上，")}
                    <br />
                    <em>{t("asking.", "你问过的事")}</em>
                  </h1>
                ) : (
                  <>
                    <h1 className="metricTitle">{p.heading}</h1>
                    <div
                      className={
                        "metricValue " + (p.value.length > 12 ? "long" : "")
                      }
                    >
                      {p.value}
                    </div>
                  </>
                )}
                {p.chart === "tides" && (
                  <img className="tide" src={wave} alt="" />
                )}
                <p>{p.copy}</p>
                {p.chart && p.chart !== "tides" && (
                  <Bands mode={p.chart} s={s} />
                )}
                {p.stats?.length ? (
                  <div className={"plateStats " + (i === 7 ? "ending" : "")}>
                    {p.stats.map((v) => (
                      <div key={v.name}>
                        <span>{v.name}</span>
                        <b>{v.value}</b>
                      </div>
                    ))}
                  </div>
                ) : null}
                {!i && (
                  <button className="primary heroButton" id="play">
                    <Play size={16} fill="currentColor" />
                    {t("Play recap", "播放回顾")}
                  </button>
                )}
                {i === 7 && (
                  <button className="inlineAction" id="restart">
                    <RefreshCcw size={16} />
                    {t("Start again", "重新播放")}
                  </button>
                )}
              </section>
            ))}
          </div>
          <div className="deckControls">
            <div className="controls">
              <div className="buttonGroup">
                <button
                  id="previous"
                  className="icon circle"
                  disabled
                  aria-label={t("Previous chapter", "上一章")}
                >
                  <ArrowLeft />
                </button>
                <button
                  id="next"
                  className="icon circle"
                  aria-label={t("Next chapter", "下一章")}
                >
                  <ArrowRight />
                </button>
                <button
                  id="toggle"
                  className="icon"
                  data-play={t("Play", "播放")}
                  data-pause={t("Pause", "暂停")}
                  aria-label={t("Play", "播放")}
                >
                  <Play />
                  <Pause />
                </button>
                <span className="chapterName">{slides[0].name}</span>
              </div>
              <a
                rel="noreferrer noopener"
                href="https://github.com/JinSooo/tidetape"
                target="_blank"
              >
                Tidetape ↗
              </a>
            </div>
            <div className="scrubber">
              <span>01</span>
              {slides.map(({ name }, i) => (
                <button
                  key={i}
                  title={name}
                  aria-label={name}
                  aria-current={i === 0 ? "step" : undefined}
                >
                  <i>
                    <b
                      style={{ transform: "scaleX(" + (i === 0 ? 1 : 0) + ")" }}
                    />
                  </i>
                </button>
              ))}
              <span>08</span>
            </div>
          </div>
        </main>
      </div>
    </Lang.Provider>
  );
}

export async function saveAlbum(
  s: Summary,
  t: Translate,
  label: (n: string) => string,
  day: (v: string, full?: boolean) => string,
  demo: boolean,
  progress: (n: number) => void,
) {
  const slides = plates(s, t, label, day, true);
  const zh = t("", "z") === "z";
  const images: string[] = [];
  for (const key of scenes) {
    images.push(await dataUrl(art(key)));
    progress(images.length);
  }
  const wave = document.createElement("canvas");
  wave.width = 1200;
  wave.height = 350;
  trace(wave.getContext("2d")!, s.dates, wave.width, wave.height);
  const [css, script, logo] = await Promise.all([
    asset("./bundle/paper.css").then((r) => r.text()),
    asset("./bundle/player.js").then((r) => r.text()),
    dataUrl("./mark.svg"),
  ]);
  const host = document.createElement("div");
  const root = createRoot(host);
  flushSync(() =>
    root.render(
      <Paper
        s={s}
        slides={slides}
        images={images}
        logo={logo}
        wave={wave.toDataURL()}
        t={t}
        demo={demo}
      />,
    ),
  );
  const body = host.innerHTML;
  root.unmount();
  // Browser hash validation keeps the standalone player independent of any host.
  const content = script.replace(/\r\n?/g, "\n");
  const hash = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(content),
  );
  const key = btoa(String.fromCharCode(...new Uint8Array(hash)));
  const head = `<!DOCTYPE html><html lang="${zh ? "zh-CN" : "en"}"><head><meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; script-src 'sha256-${key}'; base-uri 'none'; form-action 'none'">
  <meta name="referrer" content="no-referrer"><title>Tidetape · ${s.year || "Recap"}</title>
  <link rel="icon" href="${logo}"><style>${css}</style></head><body>`;
  const html = new Blob(
    [head, body, "<script>", content, "</script></body></html>"],
    { type: "text/html;charset=utf-8" },
  );
  download(
    html,
    "Tidetape-" +
      (s.year || "all") +
      (demo ? "-demo" : "") +
      (zh ? "-zh" : "-en") +
      ".html",
  );
}
