import { useEffect, useRef, useState } from "react";
import { fmt, isoDay, type Summary, useLang, useMotion } from "./data";

export function monthsOf(dates: Record<string, number>) {
  const values = Array(12).fill(0) as number[];
  for (const [dt, n] of Object.entries(dates)) values[+dt.slice(5, 7) - 1] += n;
  return values;
}

export function Bands({ s, mode }: { s: Summary; mode: "months" | "hours" }) {
  const { t, zh } = useLang();
  const values = mode === "hours" ? s.hours : monthsOf(s.dates);
  const peak = Math.max(...values, 1);
  const [hot, setHot] = useState<number | null>(null);
  const name = (i: number) =>
    mode === "hours"
      ? String(i).padStart(2, "0") + ":00"
      : zh
        ? i + 1 + "月"
        : new Date(2026, i, 1).toLocaleDateString("en-US", { month: "short" });
  const indices = mode === "hours" ? [0, 6, 12, 18, 23] : [0, 3, 6, 9, 11];
  return (
    <div
      className="bands"
      role="img"
      aria-label={values.map((n, i) => name(i) + " " + n).join(", ")}
    >
      <div className="bars" onMouseLeave={() => setHot(null)}>
        {values.map((n, i) => (
          <div className="barSpace" key={i} onMouseEnter={() => setHot(i)}>
            <i
              className={n === peak ? "high" : ""}
              style={{ height: Math.max(n ? 4 : 1, (100 * n) / peak) + "%" }}
            />
            {hot === i && (
              <span className="tooltip">
                {name(i)} · {fmt(n)} {t("prompts", "次")}
              </span>
            )}
          </div>
        ))}
      </div>
      <div className="axis">
        {indices.map((i) => (
          <span key={i}>{name(i)}</span>
        ))}
      </div>
    </div>
  );
}

// Twelve contour lines, 31 ordered daily values per line. Smooth each crest with a
// narrow Gaussian so peaks do not disappear on small screens. No random samples.
export function trace(
  ctx: CanvasRenderingContext2D,
  dates: Summary["dates"],
  w: number,
  h: number,
) {
  const matrix = Array.from({ length: 12 }, () => new Array(31).fill(0));
  for (const [key, v] of Object.entries(dates)) {
    const [, month, d] = key.split("-").map(Number);
    matrix[month - 1][d - 1] += v;
  }
  const max = Math.max(1, ...matrix.flat());
  ctx.save();
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  for (let i = 0; i < 12; i++) {
    const base = h * (0.34 + i * 0.057);
    const grad = ctx.createLinearGradient(0, 0, w, 0);
    grad.addColorStop(0, "#80ccc6");
    grad.addColorStop(0.5, "#f8dfb5");
    grad.addColorStop(1, "#efa168");
    ctx.beginPath();
    for (let p = 0; p <= 640; p++) {
      const day = (p / 640) * 32 - 1;
      let strength = 0;
      for (
        let j = Math.max(0, Math.floor(day) - 2);
        j <= Math.min(30, Math.ceil(day) + 2);
        j++
      ) {
        strength +=
          Math.sqrt(matrix[i][j] / max) * Math.exp(-4.8 * (j - day) ** 2);
      }
      const x = w * (0.03 + (0.91 * p) / 640 + (11 - i) * 0.0042);
      const y = base - strength * h * 0.31;
      if (!p) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.globalAlpha = 0.5 + 0.04 * i;
    ctx.lineWidth = w / 465 + 0.4;
    ctx.strokeStyle = grad;
    ctx.stroke();
    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    ctx.globalCompositeOperation = "destination-out";
    ctx.globalAlpha = 0.64;
    ctx.fill();
    ctx.globalCompositeOperation = "source-over";
  }
  ctx.restore();
}

export function Tide({ s }: { s: Summary }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const { t } = useLang();
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ctx = el.getContext("2d")!;
    ctx.clearRect(0, 0, el.width, el.height);
    trace(ctx, s.dates, el.width, el.height);
  }, [s]);
  return (
    <canvas
      ref={ref}
      width={1120}
      height={360}
      className="tide"
      role="img"
      aria-label={t(
        "Twelve monthly contours of daily prompts",
        "每日提问次数生成的十二个月份波形",
      )}
    />
  );
}

export function Water({
  index,
  quiet = false,
}: {
  index: number;
  quiet?: boolean;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const motion = useMotion();
  useEffect(() => {
    const c = ref.current;
    if (!c || !motion || quiet) return;
    const ctx = c.getContext("2d")!;
    let raf = 0,
      last = -100;
    const sky = index === 0 || index === 1 || index === 7;
    const dots = Array.from({ length: sky ? 95 : 80 }, (_, i) => ({
      x: Math.random(),
      y: Math.random(),
      r: 0.35 + Math.random() ** 3 * 1.6,
      drift: Math.random(),
      speed: Math.random() * 0.5 + 0.5,
      phase: i * 1.72,
    }));
    function frame(ms: number) {
      raf = requestAnimationFrame(frame);
      if (ms - last < 42 || document.hidden) return;
      last = ms;
      const width = c!.clientWidth,
        height = c!.clientHeight;
      if (c!.width !== width || c!.height !== height) {
        c!.width = width;
        c!.height = height;
      }
      ctx.clearRect(0, 0, width, height);
      const u = ms / 1000;
      for (const p of dots) {
        const x = p.x * width + (sky ? 0 : Math.sin(u * 0.35 + p.phase) * 12);
        const y = sky
          ? p.y * height * 0.43
          : height - ((p.y * height + u * p.speed * 14) % height);
        const flicker = Math.sin(p.phase + u * p.speed * 2) * 0.5 + 0.5;
        ctx.fillStyle = sky
          ? "#ffedcc"
          : p.drift > 0.63
            ? "#ffd79b"
            : "#b4f7ff";
        ctx.globalAlpha = (sky ? 0.85 : 0.45) * flicker ** 2;
        ctx.beginPath();
        ctx.arc(x, y, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
      if (sky && index !== 7) {
        const at = (u % 16) - 3;
        if (at > 0 && at < 1.5) {
          const x = width * (0.77 - at * 0.22),
            y = height * (0.05 + at * 0.12);
          ctx.globalAlpha = Math.sin((Math.PI * at) / 1.5) * 0.65;
          const g = ctx.createLinearGradient(
            x,
            y,
            x + width * 0.08,
            y - height * 0.044,
          );
          g.addColorStop(0, "#ffedcb");
          g.addColorStop(1, "rgba(235,245,255,0)");
          ctx.strokeStyle = g;
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.moveTo(x, y);
          ctx.lineTo(x + width * 0.08, y - height * 0.044);
          ctx.stroke();
        }
      }
    }
    frame(performance.now());
    return () => {
      cancelAnimationFrame(raf);
      ctx.clearRect(0, 0, c.width, c.height);
    };
  }, [motion, index, quiet]);
  return <canvas className="water" aria-hidden ref={ref} />;
}
