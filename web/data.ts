import { createContext, useContext, useEffect, useState } from "react";

export type Count = { name: string; n: number };
export type Summary = {
  years: number[];
  year: number;
  threads: number;
  prompts: number;
  replies: number;
  active: number;
  undated: number;
  undatedTotal: number;
  streak: number;
  streakEnd: string;
  peak: string;
  peakN: number;
  first: string;
  firstId: string;
  firstSeq: number;
  last: string;
  dates: Record<string, number>;
  hours: number[];
  weekdays: number[];
  sources: Count[];
  models: Count[];
  modelCount: number;
  modeled: number;
  tokens: number;
  tools: number;
  agents: number;
  measured: number;
  inventory: { source: string; n: number; latest: number; prompts: number }[];
  excluded: { linked: number; copies: number; auxiliary: number };
  longest: null | { id: string; seq: number; n: number; days: number };
};
export type Status = {
  demo: boolean;
  preview?: boolean;
  revision: number;
  busy: boolean;
  total?: number;
  done?: number;
  source?: string;
  error?: string;
  errors?: Record<string, number>;
  updated?: number;
};
export type SourceList = {
  local: {
    source: string;
    found: number;
    files?: number;
    scanned?: number;
    threads?: number;
  }[];
  imports: { fid: string; name: string; threads: number; scanned: number }[];
  labels: Record<string, string>;
};
export type Find = {
  source?: string;
  year?: number;
  day?: string;
  q?: string;
  model?: string;
  role?: string;
  after?: string;
  before?: string;
  extra?: boolean;
};
export type Jump = { id: string; seq?: number };
export type Trail = Jump & { day: string };
export type Echo = {
  word: string;
  days: number;
  threads: number;
  gap: number;
  start: Trail;
  end: Trail;
  months: Record<string, number>;
  sources: string[];
};
export type Row = {
  id: string;
  source: string;
  first: number;
  last: number;
  title: string;
  prompts: number;
  replies: number;
  relation: string;
  auxiliary: boolean;
};
export type Hit = Row & {
  excerpt: string;
  hit: number;
  matched: number;
  role: string;
};
export type Result = { items: Hit[]; more: boolean };
export type Message = {
  seq: number;
  role: "user" | "assistant";
  at: number;
  model: string;
  body: string;
};
export type Facets = { years: number[]; models: string[]; sources: string[] };
export type Detail = Row & {
  owner: string;
  matches: number[];
  messages: Message[];
  links: Pick<Row, "id" | "source" | "relation">[];
};
export type Locale = "zh" | "en";
export type Translate = (en: string, zh: string) => string;
export const Lang = createContext<Locale>("en");
export const Labels = createContext<Record<string, string>>({});
export function useLabel() {
  const labels = useContext(Labels);
  return (key: string) => labels[key] || key;
}
export function useLang() {
  const lang = useContext(Lang);
  const zh = lang === "zh";
  const t: Translate = (en, cn) => (zh ? cn : en);
  const day = (v: number | string, full = false) => {
    if (!v) return t("Undated", "日期未知");
    const d = typeof v === "string" ? new Date(v + "T12:00:00") : new Date(v);
    return d.toLocaleDateString(zh ? "zh-CN" : "en-US", {
      month: "short",
      day: "numeric",
      year: full ? "numeric" : undefined,
    });
  };
  return { lang, zh, t, day };
}
export const fmt = (n: number) => n.toLocaleString("en-US");
export const count = (n: number, noun: string) =>
  fmt(n) + " " + noun + (n === 1 ? "" : "s");
export function compact(n: number, zh = false) {
  const spec: [number, string][] = zh
    ? [
        [1e8, "亿"],
        [1e4, "万"],
      ]
    : [
        [1e12, "T"],
        [1e9, "B"],
        [1e6, "M"],
        [1e4, "K"],
      ];
  for (const [v, s] of spec) {
    if (n >= v)
      return +(n / (s === "K" ? 1000 : v)).toFixed(n / v >= 100 ? 0 : 1) + s;
  }
  return fmt(n);
}
export const scenes = [
  "headland",
  "voyage",
  "whales",
  "shoal",
  "bells",
  "nautilus",
  "abyss",
  "dawn",
];
export const art = (key: string) => "./art/" + key + ".webp";

let preview = false;
export function showSample(value: boolean) {
  preview = value;
}
let auth = "";
try {
  const h = location.hash.substring(1);
  if (h && /^[\w-]{40,50}$/.test(h)) {
    auth = h;
    history.replaceState(null, "", location.pathname);
    sessionStorage.setItem("tidetape.launch", h);
  } else auth = sessionStorage.getItem("tidetape.launch") || "";
} catch {
  /* The fragment still works when storage is disabled. */
}

export async function api<T>(
  route: string,
  body: object = {},
  format?: string,
): Promise<T> {
  const file = body instanceof File;
  const res = await fetch("/api/" + route, {
    method: "POST",
    cache: "no-store",
    credentials: "omit",
    headers: {
      "X-Tidetape": auth,
      "X-Sample": preview ? "1" : "0",
      ...(file
        ? {
            "X-Filename": encodeURIComponent(body.name),
            "X-Format": format || "other",
          }
        : { "Content-Type": "application/json" }),
    },
    body: file ? body : JSON.stringify(body),
  });
  if (res.ok && route === "portable") return (await res.blob()) as T;
  const value = await res.json();
  if (!res.ok) throw new Error(value.error || "unknown");
  return value as T;
}

export function showDialog(
  trigger: HTMLButtonElement,
  dialog: HTMLDialogElement | null,
) {
  // A pointer click in WebKit need not focus the button. Give the native
  // dialog an explicit return target before it moves focus into the modal.
  trigger.focus({ preventScroll: true });
  dialog?.showModal();
}

export function problem(e: unknown, t: Translate) {
  const message = e instanceof Error ? e.message : String(e);
  return (
    (
      {
        locked: t(
          "Open Tidetape again from the terminal to unlock this tab.",
          "请从终端重新启动 Tidetape，打开授权标签页。",
        ),
        empty: t(
          "No readable conversations found. Check the export format.",
          "没有找到可读对话，请检查导出格式。",
        ),
        storage: t(
          "Could not read the archive. Check disk space and file access.",
          "无法读取归档，请检查磁盘空间和文件权限。",
        ),
        format: t(
          "Could not read this format. The existing index is unchanged.",
          "格式无法识别，原有索引保持不变。",
        ),
        busy: t(
          "An import is running. Try again when it finishes.",
          "正在导入，请稍后再试。",
        ),
        large_export: t(
          "This library is over 2 GB. Use tidetape export private.jsonl in the terminal.",
          "归档超过 2 GB，请在终端运行 tidetape export private.jsonl。",
        ),
        size: t(
          "Choose a file smaller than 2 GB or import its parts separately.",
          "请选择小于 2 GB 的文件，或分批导入。",
        ),
        demo: t("This sample library is read only.", "示例库只供浏览。"),
      } as Record<string, string>
    )[message] ||
    t(
      "Could not connect. Make sure Tidetape is still running.",
      "连接失败，请确认 Tidetape 仍在运行。",
    )
  );
}

export function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

export function useMotion() {
  const [on, change] = useState(
    !matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  useEffect(() => {
    const q = matchMedia("(prefers-reduced-motion: reduce)");
    const listener = () => change(!q.matches);
    q.addEventListener("change", listener);
    return () => q.removeEventListener("change", listener);
  }, []);
  return on;
}

export type Explore = (filter: Find, jump?: Jump) => void;
export function isoDay(year: number, month: number, day: number) {
  return (
    year +
    "-" +
    String(month + 1).padStart(2, "0") +
    "-" +
    String(day).padStart(2, "0")
  );
}
