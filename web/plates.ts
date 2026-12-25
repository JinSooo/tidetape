import {
  compact,
  count,
  fmt,
  type Summary,
  type Translate,
  type Find,
  type Jump,
} from "./data";

type Metric = { name: string; value: string; filter?: Find };
export type Plate = {
  name: string;
  heading: string;
  value: string;
  copy: string;
  stats?: Metric[];
  chart?: "hours" | "months" | "tides";
  jump?: Jump;
  filter?: Find;
  action?: string;
};

export function plates(
  s: Summary,
  t: Translate,
  label: (name: string) => string,
  day: (v: string, full?: boolean) => string,
  sharing = false,
): Plate[] {
  const zh = t("", "zh") === "zh";
  const num = (n: number) => fmt(n);
  const top = s.sources[0],
    lead = s.models[0];
  const dates = Object.keys(s.dates);
  const peak = s.hours.indexOf(Math.max(...s.hours));
  const sourceCount = s.sources.length;
  const h = String(peak).padStart(2, "0") + ":00";
  const until = String((peak + 1) % 24).padStart(2, "0") + ":00";
  const year = s.year || t("All years", "全部年份");
  const by = (v: number, n: string, cn: string) => t(count(v, n), num(v) + cn);
  const story = sourceCount
    ? t(
        `${by(s.prompts, "prompt", "")} across ${by(s.threads, "conversation", "")} and ${by(sourceCount, "tool", "")}.`,
        `${sourceCount} 个工具 · ${num(s.threads)} 段对话 · ${num(s.prompts)} 次提问`,
      )
    : t(
        `${by(s.threads, "conversation", "")} in the archive.`,
        `共收录 ${num(s.threads)} 段对话。`,
      );
  const minutes =
    peak < 5
      ? t("after midnight", "夜深时")
      : peak < 9
        ? t("in the early morning", "清晨")
        : peak < 12
          ? t("in the morning", "上午")
          : peak < 14
            ? t("around noon", "午间")
            : peak < 18
              ? t("in the afternoon", "下午")
              : t("in the evening", "入夜后");
  const s1: Plate = {
    name: t("Departure", "启航"),
    heading: t("The conversation almanac", "AI 对话年鉴"),
    value: String(year),
    copy: story,
  };
  const s2: Plate = {
    name: t("First light", "初见"),
    heading: t("Your first recorded question", "最初的提问"),
    value: day(s.first, !s.year),
    copy: t(
      `From here to ${day(s.last, !s.year)}, you came back on ${count(s.active, "different day")}.`,
      `到 ${day(s.last, !s.year)}，你一共在 ${num(s.active)} 天里提过问题。`,
    ),
    chart: "months",
    jump: { id: s.firstId, seq: s.firstSeq },
    action: t("Revisit the first question", "重读最初的提问"),
  };
  if (!s.first) {
    s2.value = num(s.threads);
    s2.heading = t("Conversations in your library", "收录的对话");
    s2.copy = t(
      "These messages have no reliable timestamps. The timeline will begin with your first dated import.",
      "这批消息缺少可靠的时间戳。导入带日期的记录后，就能看到时间线。",
    );
    delete s2.chart;
    delete s2.jump;
    delete s2.action;
  } else if (s.active === 1) {
    s2.copy = t(
      `You left ${count(s.peakN, "question")} on this day.`,
      `这一天，你留下了 ${num(s.peakN)} 个问题。`,
    );
  }
  const s3: Plate = {
    name: t("Deep water", "深潜"),
    heading: t("Most questions in a single thread", "同一段对话里，最多问了"),
    value: s.longest ? num(s.longest.n) : num(s.replies),
    copy: s.longest?.days
      ? t(
          `That conversation stretches across ${count(s.longest.days, "active day")}. In total your archive holds ${count(s.replies, "reply").replace("replys", "replies")}.`,
          `你在 ${s.longest.days} 天里反复追问。所有对话合计收录 ${num(s.replies)} 条回复。`,
        )
      : t("An exchange you can come back to.", "有些问题，值得慢慢聊。"),
    jump: s.longest ? { id: s.longest.id, seq: s.longest.seq } : undefined,
    action: s.longest ? t("Read this conversation", "回到这段对话") : undefined,
  };
  if (!s.longest) s3.heading = t("Replies on record", "收录的回答");
  const s4: Plate = {
    name: t("Rhythm", "潮汐"),
    heading: t("The hour you asked the most", "你最常提问的时刻"),
    value: h,
    copy: t(
      `Your busiest hour was ${minutes}. You sent ${count(s.hours[peak], "prompt")} between ${h} and ${until}.`,
      `你在${minutes}最活跃。${h} 到 ${until} 之间，一共提问 ${num(s.hours[peak])} 次。`,
    ),
    chart: "hours",
    filter: { day: s.peak },
    action: t("Visit your busiest day", "回看最忙的一天"),
  };
  if (!s.active) {
    s4.heading = t("Questions kept", "保留下来的提问");
    s4.value = num(s.prompts);
    s4.copy = t(
      "Without timestamps we leave the hour of day open.",
      "这些提问没有时间戳，暂时看不出每天的使用节奏。",
    );
    delete s4.chart;
    delete s4.action;
  }
  const s5: Plate = {
    name: t("Companions", "同行"),
    heading: t("Where you asked the most", "你最常提问的地方"),
    value: top ? label(top.name) : t("No prompts", "暂无提问"),
    copy: top
      ? t(
          `${count(top.n, "question")} here, ${Math.round((top.n / s.prompts) * 100)}% of your total.`,
          `你在这里提问 ${num(top.n)} 次，占全部提问的 ${Math.round((top.n / s.prompts) * 100)}%。`,
        )
      : "",
    stats: s.sources.slice(1, 4).map((c) => ({
      name: label(c.name),
      value: num(c.n),
      filter: { source: c.name, role: "user" },
    })),
    filter: top ? { source: top.name } : undefined,
    action: top ? t("Browse these conversations", "查看这些对话") : undefined,
  };
  const s6: Plate = {
    name: t("Voices", "回响"),
    heading: t("Your most used model", "最常和你对话的模型"),
    value: lead?.name || "",
    copy: lead
      ? t(
          `${count(lead.n, "prompt")} went to this model. ${num(s.modeled)} of ${num(s.prompts)} prompts include a model name.`,
          `你向它提问了 ${num(lead.n)} 次。全部 ${num(s.prompts)} 次提问中，有 ${num(s.modeled)} 次记录了模型名称。`,
        )
      : "",
    stats: s.models.slice(1, 3).map((c) => ({
      name: c.name,
      value: num(c.n),
      filter: { model: c.name, role: "user" },
    })),
    filter: lead ? { model: lead.name, role: "user" } : undefined,
    action: lead ? t("Open matching threads", "打开相关对话") : undefined,
  };
  if (sharing || !lead) {
    s6.heading = t("The longest streak", "最长连续提问");
    s6.value = s.streak
      ? t(count(s.streak, "day"), num(s.streak) + " 天")
      : num(s.threads);
    s6.copy = s.streak
      ? t(
          `One or more questions every day through ${day(s.streakEnd, true)}.`,
          `到 ${day(s.streakEnd, true)} 那天，你连续 ${num(s.streak)} 天都在提问。`,
        )
      : t(
          "Conversations kept, including those without dates.",
          "这些对话都保留下来了，包括没有日期的记录。",
        );
    if (!s.streak) s6.heading = t("In the archive", "收录的对话");
    s6.stats = [];
    delete s6.action;
    delete s6.filter;
  }
  const s7: Plate = {
    name: t("Soundings", "测深"),
    heading: t("Reported tokens", "有记录的 Token 用量"),
    value: compact(s.tokens, zh),
    copy: t(
      `${num(s.measured)} of ${num(s.threads)} conversations reported token use. Each tool counts differently, including cached input where available.`,
      `${num(s.threads)} 段对话里，${num(s.measured)} 段记录了用量。各工具口径不同，可能包含缓存输入。`,
    ),
    stats: [
      ...(s.tools
        ? [{ name: t("Tool calls", "工具调用"), value: num(s.tools) }]
        : []),
      ...(s.agents
        ? [{ name: t("Subagent calls", "子代理调用"), value: num(s.agents) }]
        : []),
    ],
  };
  if (!s.tokens) {
    s7.heading = t("Questions on your busiest day", "提问最多的一天");
    s7.value = s.peak ? day(s.peak, !s.year) : num(s.replies);
    s7.copy = s.peak
      ? t(
          `You asked ${count(s.peakN, "question")} that day.`,
          `这一天，你留下了 ${num(s.peakN)} 个问题。`,
        )
      : t(
          "Your sources did not report token totals.",
          "这些记录没有提供 Token 用量。",
        );
    if (!s.peak) s7.heading = t("Replies on record", "收录的回答");
  }
  const s8: Plate = {
    name: t("Homecoming", "归航"),
    heading: t("The shape of your questions", "提问的潮纹"),
    value: String(year),
    copy: dates.length
      ? t(
          "One line for each month. Each crest traces a day of questions.",
          "每月一条线，波峰是提问多的日子。",
        )
      : story,
    chart: "tides",
    stats: [
      { name: t("Questions", "提问"), value: num(s.prompts) },
      { name: t("Active days", "活跃天数"), value: num(s.active) },
      { name: t("Best streak", "连续天数"), value: num(s.streak) },
    ],
  };
  return [s1, s2, s3, s4, s5, s6, s7, s8];
}
