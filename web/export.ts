import { zipSync } from "fflate";
import {
  art,
  scenes,
  download,
  fmt,
  type Summary,
  type Translate,
} from "./data";
import { type Plate, plates } from "./plates";
import { monthsOf, trace } from "./charts";

function flow(
  ctx: CanvasRenderingContext2D,
  s: string,
  width: number,
  x: number,
  y: number,
  leading: number,
) {
  const words = s.match(/[a-zA-Z0-9.,’'-]+ *|[^\s] */gu) || [];
  let line = "";
  for (const part of words) {
    if (line && ctx.measureText(line + part).width > width) {
      ctx.fillText(line.trim(), x, y);
      y += leading;
      line = "";
    }
    line += part;
  }
  if (line) ctx.fillText(line.trim(), x, y);
  return y + leading;
}

export async function poster(
  s: Summary,
  plate: Plate,
  index: number,
  zh: boolean,
  demo: boolean,
) {
  const canvas = document.createElement("canvas");
  canvas.width = 1920;
  canvas.height = 1080;
  const ctx = canvas.getContext("2d")!;
  const image = new Image();
  image.src = art(scenes[index]);
  await image.decode();
  await document.fonts.ready;
  const sans = '"Hanken","PingFang SC","Microsoft Yahei",sans-serif';
  const display =
    '"Newsreader","Songti SC","Source Han Serif SC","SimSun",serif';
  const paper = "#fff8e9",
    gold = "#ffcf98",
    silver = "#d9e1e6";
  ctx.drawImage(image, 0, 0, 1920, 1080);
  const dark = ctx.createLinearGradient(0, 0, 1290, 0);
  dark.addColorStop(0, "rgba(3,13,25,.87)");
  dark.addColorStop(0.59, "rgba(4,14,25,.61)");
  dark.addColorStop(1, "rgba(4,12,22,0)");
  ctx.fillStyle = dark;
  ctx.fillRect(0, 0, 1920, 1080);
  const foot = ctx.createLinearGradient(0, 800, 0, 1080);
  foot.addColorStop(0, "rgba(2,10,22,0)");
  foot.addColorStop(1, "rgba(2,10,22,.72)");
  ctx.fillStyle = foot;
  ctx.fillRect(0, 800, 1920, 280);
  const x = 138;
  const txt = (
    str: string,
    x: number,
    y: number,
    font: string,
    color = paper,
    max = 800,
  ) => {
    ctx.fillStyle = color;
    ctx.font = font;
    ctx.fillText(str, x, y, max);
  };
  const f = (px: number) => "500 " + px + "px " + sans;
  const serif = (px: number) => "430 " + px + "px " + display;
  ctx.save();
  ctx.translate(x, 69);
  ctx.scale(1.65, 1.65);
  ctx.fillStyle = gold;
  ctx.fill(new Path2D("M10 18a10.1 10.1 0 0 1 20 0 Q26 20 21 17 T10 18"));
  ctx.strokeStyle = gold;
  ctx.lineWidth = 2.2;
  ctx.lineCap = "round";
  ctx.stroke(
    new Path2D(
      "M6 23 Q12 18 20 22 T34 21 M9 28 Q14 24 20 27 T31 27 M14 32 Q17 30 21 32 L25 33",
    ),
  );
  ctx.restore();
  txt("Tidetape", x + 79, 119, serif(46));
  const head =
    (s.year || (zh ? "全部年份" : "ALL YEARS")) +
    "     /     " +
    plate.name.toUpperCase();
  if (index === 0) {
    txt(
      String(plate.value) + "     /     " + plate.heading.toUpperCase(),
      x,
      295,
      f(26),
      gold,
    );
    txt(
      zh
        ? s.year
          ? "这一年，"
          : "一路上，"
        : s.year
          ? "A year of"
          : "A life of",
      x,
      485,
      serif(zh ? 136 : 155),
    );
    txt(
      zh ? "你问过的事" : "asking.",
      x,
      665,
      zh ? serif(136) : "italic 430 179px " + display,
      gold,
    );
    ctx.font = f(36);
    ctx.fillStyle = silver;
    flow(ctx, plate.copy, 730, x, 779, 52);
  } else if (index === 7) {
    txt(head, x, 225, f(25), gold);
    txt(plate.heading, x, 342, serif(zh ? 76 : 72));
    const waves = document.createElement("canvas");
    waves.width = 815;
    waves.height = 272;
    trace(waves.getContext("2d")!, s.dates, 815, 272);
    ctx.drawImage(waves, x - 20, 383);
    plate.stats?.forEach((v, i) => {
      txt(v.value, x + i * 265, 772, serif(78), gold, 230);
      txt(v.name, x + i * 265, 818, f(29), paper, 250);
    });
    txt(plate.copy, x, 893, f(25), silver, 850);
  } else {
    txt(head, x, 245, f(25), gold);
    txt(plate.heading, x, 360, f(38), paper);
    txt(plate.value, x, 535, serif(158), gold, 780);
    ctx.font = f(34);
    ctx.fillStyle = silver;
    let top = flow(ctx, plate.copy, 730, x, 620, 49) + 40;
    if (plate.stats) {
      for (const metric of plate.stats) {
        txt(metric.name, x, top, f(32), paper, 485);
        ctx.textAlign = "right";
        txt(metric.value, x + 680, top, f(34), gold, 180);
        ctx.textAlign = "left";
        top += 60;
      }
    }
    if (plate.chart) {
      const values = plate.chart === "hours" ? s.hours : monthsOf(s.dates);
      const peak = Math.max(...values, 1);
      const w = 680 / values.length;
      values.forEach((n, i) => {
        const h = Math.max(3, (n / peak) * 110);
        ctx.fillStyle = n === peak ? gold : "#90c6c8";
        ctx.fillRect(x + w * i, 868 - h, w * 0.63, h);
      });
      txt(plate.chart === "hours" ? "00:00" : "01", x, 908, f(24), silver);
      txt(
        plate.chart === "hours" ? "23:00" : "12",
        x + 637,
        908,
        f(24),
        silver,
      );
    }
  }
  txt(
    (demo ? (zh ? "示例数据   ·   " : "SAMPLE DATA   ·   ") : "") +
      "TIDETAPE    /    " +
      (s.year || "ALL"),
    x,
    1008,
    f(23),
    silver,
  );
  ctx.textAlign = "right";
  txt(String(index + 1).padStart(2, "0") + "   /   08", 1782, 1008, f(23));
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob(
      (b) => (b ? resolve(b) : reject(new Error("image"))),
      "image/png",
    ),
  );
}

export async function savePlates(
  s: Summary,
  selected: number | "all",
  t: Translate,
  label: (n: string) => string,
  day: (v: string, full?: boolean) => string,
  demo: boolean,
  progress: (n: number) => void,
) {
  const shots = plates(s, t, label, day, true);
  const files: Record<string, Uint8Array> = {};
  const title = "Tidetape-" + (s.year || "all") + (demo ? "-demo" : "");
  for (let i = 0; i < shots.length; i++) {
    if (selected !== "all" && i !== selected) continue;
    progress(i + 1);
    const img = await poster(s, shots[i], i, t("", "z") === "z", demo);
    const name = title + "-0" + (i + 1) + "-" + scenes[i] + ".png";
    if (selected !== "all") {
      download(img, name);
      return;
    }
    files[name] = new Uint8Array(await img.arrayBuffer());
  }
  download(
    new Blob([zipSync(files, { level: 0 }) as BlobPart], {
      type: "application/zip",
    }),
    title + ".zip",
  );
}
