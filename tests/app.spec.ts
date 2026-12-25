import { test as base, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { pathToFileURL } from "node:url";
import { readFile } from "node:fs/promises";
import { unzipSync } from "fflate";
import { launch } from "../scripts/harness.mjs";

const test = base.extend<{ openArchive: (mode?: string) => Promise<void> }>({
  openArchive: async ({ page }, use) => {
    let server: Awaited<ReturnType<typeof launch>>;
    const errors: string[] = [],
      external: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.protocol.startsWith("http") && url.origin !== server.origin) {
        external.push(url.hostname);
        return route.abort();
      }
      return route.continue();
    });
    await use(async (mode = "demo") => {
      server = await launch(mode);
      await page.goto(server.url);
      await expect(page.locator("main:not(.startup)")).toBeVisible();
      expect(page.url()).toBe(server.origin + "/");
      await page.evaluate(() => document.fonts.ready);
    });
    if (server!) await server.close();
    expect(errors).toEqual([]);
    expect(external).toEqual([]);
  },
});

test("navigate the story, pause, close a dialog, and export all eight plates", async ({
  page,
  openArchive,
}) => {
  await openArchive();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "asking.",
  );
  await page.getByText("Play my recap").click();
  await expect(page.locator(".scene1")).toBeVisible();
  await page.getByRole("button", { name: "Pause" }).click();
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(".scene2")).toBeVisible();
  await page.keyboard.press("End");
  await expect(page.locator(".scene7")).toBeVisible();
  const btn = page
    .locator(".deckControls")
    .getByRole("button", { name: "Save recap" });
  await btn.click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(btn).toBeFocused();
  await page.keyboard.press("Enter");
  const download = page.waitForEvent("download");
  await page.getByText("All eight chapters").click();
  const zip = unzipSync(await readFile(await (await download).path()));
  expect(Object.keys(zip)).toHaveLength(8);
  for (const [name, body] of Object.entries(zip)) {
    expect(name).toMatch(/^Tidetape-2026-demo-0[1-8]-[a-z]+\.png$/);
    const view = new DataView(body.buffer, body.byteOffset, body.byteLength);
    expect(view.getUint32(16)).toBe(1920);
    expect(view.getUint32(20)).toBe(1080);
    expect(body.length).toBeGreaterThan(100000);
  }
});

test("revisit an echo and search code, English, and Chinese", async ({
  page,
  openArchive,
}) => {
  await openArchive();
  await page.getByRole("button", { name: "Atlas", exact: true }).click();
  await expect(page.locator(".echoMain")).toBeVisible();
  await page.locator(".words button").nth(1).click();
  await page.locator(".endpoints button").first().click();
  await expect(page.locator(".turn mark").first()).toBeVisible();
  const input = page.getByRole("textbox", { name: "Search all messages" });
  await input.fill("鲸歌");
  await expect(page.locator(".hit mark").first()).toHaveText("鲸歌");
  await page.locator(".hit").first().click();
  await expect(page.locator(".turn").first()).toContainText("鲸歌");
  await page.getByRole("button", { name: "Reset" }).click();
  await input.fill("readings");
  await expect(page.locator(".prose pre").first()).toBeVisible();
  await input.fill("xyznonexistent");
  await expect(page.getByText("No matches")).toBeVisible();
  await page.keyboard.press("Control+k");
  await expect(input).toBeFocused();
});

test("select a heatmap day by keyboard, open the archive, and read only matching prompts", async ({
  page,
  openArchive,
}) => {
  await openArchive();
  await page.locator("nav button").nth(1).click();
  const first = page.locator('[data-day="2026-01-02"]');
  await first.focus();
  await first.press("ArrowDown");
  await expect(page.locator('[data-day="2026-01-03"]')).toBeFocused();
  await first.press("Enter");
  await expect(page.locator(".dayChip")).toContainText("Jan 2");
  await expect(page.locator(".hit time").first()).toContainText("Jan 2");
});

test("empty profile, preview isolation, scan, import, no external content and remove", async ({
  page,
  openArchive,
}) => {
  await openArchive("empty");
  await page.getByText("Try a sample recap").click();
  await expect(page.locator(".scene0")).toBeVisible();
  await page.getByText("Exit sample").click();
  await expect(page.getByText("Try a sample recap")).toBeVisible();
  await page.getByText("Index selected tools").click();
  await expect(page.getByText("View recap")).toBeVisible();
  const file = page.locator("input[type=file]");
  const input = [
    {
      id: "o",
      title: "Notebook Ω",
      messages: [
        {
          role: "user",
          content: "Searchable turn about sea glass",
          timestamp: "2026-11-02T00:01:00Z",
        },
        {
          role: "assistant",
          content:
            '![beacon](https://example.invalid/pixel) **safe** <img src="https://example.invalid/test"> <script>alert(1)</script>',
          timestamp: "2026-11-02T00:02:00Z",
        },
      ],
    },
  ];
  await file.setInputFiles({
    name: "bad.json",
    mimeType: "application/json",
    buffer: Buffer.from("[]"),
  });
  await expect(page.getByRole("alert")).toContainText(
    "No readable conversations",
  );
  await file.setInputFiles({
    name: "test.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(input)),
  });
  await expect(page.locator(".srcRow").getByText("test.json")).toBeVisible();
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await expect(page.locator(".prose strong")).toHaveText("safe");
  await expect(page.locator(".prose script,.prose img,.prose a")).toHaveCount(
    0,
  );
  const dl = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export private Markdown" }).click();
  expect(await readFile(await (await dl).path(), "utf-8")).toContain(
    "sea glass",
  );
  await page.getByRole("button", { name: "Sources", exact: true }).click();
  const remove = page.getByRole("button", { name: "Remove test.json" });
  await remove.click();
  await page.keyboard.press("Escape");
  await expect(remove).toBeFocused();
  await remove.click();
  await page
    .getByRole("button", { name: "Remove from index", exact: true })
    .click();
  await expect(page.locator(".srcRow").getByText("test.json")).toHaveCount(0);
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await expect(page.locator(".hit")).toHaveCount(1);
  await expect(page.locator(".turn")).toContainText("Hello from a fixture");
});

test("mobile Chinese reading and story controls", async ({
  page,
  openArchive,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openArchive();
  await page.getByRole("button", { name: "切换到中文" }).click();
  for (const b of await page.locator(".scrubber button").all()) {
    await b.click();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(390);
  }
  await page.locator("nav").getByText("对话").click();
  await page.locator(".hit").first().click();
  await expect(page.locator(".turn").first()).toBeVisible();
  await page.getByLabel("返回列表").click();
  await expect(page.locator(".hit").first()).toBeVisible();
  await page.locator("nav").getByText("来源").click();
  await expect(page.locator(".sourceHeading")).toBeVisible();
});

test("automatic accessibility checks on all main views", async ({
  page,
  openArchive,
}) => {
  await openArchive();
  for (const view of ["Recap", "Atlas", "Archive", "Sources"]) {
    if (view !== "Recap")
      await page.getByRole("button", { name: view, exact: true }).click();
    if (view === "Archive")
      await expect(page.locator(".turn").first()).toBeVisible();
    if (view === "Atlas") await expect(page.locator(".echoMain")).toBeVisible();
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect
      .soft(
        results.violations.map((r) => [
          view,
          r.id,
          r.nodes.slice(0, 2).map((n) => n.target),
        ]),
      )
      .toEqual([]);
  }
});

test("search spans years, undated messages and pages inside a long conversation", async ({
  page,
  openArchive,
}) => {
  await openArchive("empty");
  const messages = Array.from({ length: 84 }, (_, i) => ({
    role: i % 2 ? "assistant" : "user",
    content:
      (i === 2 || i === 42 || i === 80 ? "returning lantern" : "row") + " " + i,
    timestamp: i < 41 ? "2025-07-01T10:00:00Z" : "2026-07-12T10:00:00Z",
    model: "test-model",
  }));
  const data = [
    { messages, title: "Across years" },
    { messages: [{ role: "user", content: "Undated driftwood" }] },
  ];
  await page.locator("input[type=file]").setInputFiles({
    name: "diary.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(data)),
  });
  await page.getByText("View recap").click();
  await page.getByLabel("First light").click();
  await page.getByText("Revisit the first question").click();
  await expect(page.locator('[data-seq="42"]')).toBeInViewport();
  await page.getByRole("button", { name: "Recap", exact: true }).click();
  await expect(page.locator(".scene1")).toBeVisible();
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await expect(page.getByLabel("Year", { exact: true })).toHaveValue("0");
  const search = page.getByRole("textbox", { name: "Search all messages" });
  await search.fill("driftwood");
  await expect(page.locator(".turn mark")).toContainText("driftwood");
  await search.fill("lantern");
  await expect(page.locator(".matches")).toContainText("1 / 3");
  const next = page.getByRole("button", { name: "Next matching message" });
  for (const i of [42, 80, 2]) {
    await next.click();
    await expect(page.locator(".turn.target mark")).toBeInViewport();
    await expect(page.locator(".turn.target")).toHaveAttribute(
      "data-seq",
      String(i),
    );
  }
  await page.getByLabel("Year", { exact: true }).selectOption("2026");
  await expect(page.locator(".matches")).toContainText("1 / 2");
  await page.getByRole("button", { name: "Filters" }).click();
  await page.getByLabel("From", { exact: true }).fill("2026-07-13");
  await page.getByLabel("To", { exact: true }).fill("2026-07-12");
  await expect(page.getByRole("alert")).toContainText("end date");
  await page.getByLabel("From", { exact: true }).fill("2026-07-12");
  await expect(page.locator(".matches")).toContainText("1 / 2");
});

test("standalone book contains only display data, works from disk and never calls the server", async ({
  page,
  openArchive,
}, testInfo) => {
  await openArchive("empty");
  const privateData = [
    {
      title: "HIDDEN_TITLE",
      id: "HIDDEN_ID",
      messages: [
        {
          role: "user",
          content: "HIDDEN_PROMPT",
          timestamp: "2026-06-12T15:17:00Z",
        },
        {
          role: "assistant",
          model: "HIDDEN_MODEL",
          content: "HIDDEN_REPLY",
          timestamp: "2026-06-12T15:17:05Z",
        },
      ],
    },
  ];
  await page.locator("input[type=file]").setInputFiles({
    name: "HIDDEN_FILE.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(privateData)),
  });
  await page.getByText("View recap").click();
  await page.getByLabel("Voices").click();
  await expect(page.locator(".metricValue")).toHaveText("HIDDEN_MODEL");
  await page.getByRole("button", { name: "Save recap", exact: true }).click();
  const save = page.waitForEvent("download");
  await page.getByText("Interactive book").click();
  const path = testInfo.outputPath("book.html");
  await (await save).saveAs(path);
  const html = await readFile(path, "utf8");
  expect(html.includes("HIDDEN_")).toBe(false);
  expect(html.includes("tidetape.launch")).toBe(false);
  expect(html.includes("/api/")).toBe(false);
  let requests = 0;
  page.on("request", (r) => {
    if (/^https?:/.test(r.url())) requests++;
  });
  await page.context().setOffline(true);
  await page.goto(pathToFileURL(path).href);
  await page.getByText("Play recap").click();
  await expect(page.locator(".scene1")).toBeVisible();
  await page.getByRole("button", { name: "Pause" }).click();
  await page.getByLabel("Voices").click();
  await expect(page.locator(".metricTitle:visible")).toHaveText(
    "The longest streak",
  );
  await page.keyboard.press("End");
  await expect(page.locator(".scene7 .plate:visible .tide")).toBeVisible();
  await expect
    .poll(() =>
      page.evaluate(() =>
        Array.from(document.images).every((img) => !!img.naturalWidth),
      ),
    )
    .toBeTruthy();
  expect(requests).toBe(0);
});

test("private transfer requires confirmation and can be merged twice", async ({
  page,
  openArchive,
}) => {
  await openArchive("empty");
  await page.getByText("Index selected tools").click();
  const button = page.getByRole("button", { name: "Export private archive" });
  await button.click();
  await expect(page.getByRole("dialog")).toContainText("unencrypted");
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(button).toBeFocused();
  await button.click();
  const download = page.waitForEvent("download");
  await page.getByText("Save private JSONL").click();
  const file = await download;
  const buffer = await readFile(await file.path());
  expect(JSON.parse(buffer.toString()).messages[0].text).toBe(
    "Hello from a fixture",
  );
  for (let i = 0; i < 2; i++) {
    const saved = page.waitForResponse((r) => r.url().endsWith("/api/import"));
    await page.locator("input[type=file]").setInputFiles({
      name: file.suggestedFilename(),
      buffer,
      mimeType: "application/x-ndjson",
    });
    expect((await saved).status()).toBe(200);
    await expect(button).toBeEnabled();
  }
  await expect(
    page.locator(".srcRow").getByText(file.suggestedFilename()),
  ).toHaveCount(1);
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await expect(page.locator(".hit")).toHaveCount(1);
});

test("switching libraries hides navigation until the private summary arrives", async ({
  page,
  openArchive,
}) => {
  await openArchive("empty");
  await page.getByText("Try a sample recap").click();
  await expect(page.locator(".scene0")).toBeVisible();
  const second = await page.context().newPage();
  const origin = page.url();
  await second.goto(
    origin +
      "#" +
      (await page.evaluate(() => sessionStorage.getItem("tidetape.launch"))),
  );
  await second.getByText("Index selected tools").click();
  await expect(second.getByText("View recap")).toBeVisible();
  await second.close();
  let resume!: () => void;
  const block = new Promise<void>((resolve) => {
    resume = resolve;
  });
  await page.route("**/api/summary", async (route) => {
    await block;
    await route.continue();
  });
  const request = page.waitForRequest("**/api/summary");
  await page.getByText("Exit sample").click();
  await request;
  try {
    expect(await page.locator("nav,.demoTag,.hit").count()).toBe(0);
    await page.keyboard.press("Control+k");
    expect(await page.locator(".archive").count()).toBe(0);
  } finally {
    resume();
  }
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await expect(page.locator(".turn")).toContainText("Hello from a fixture");
  await expect(page.locator(".demoTag")).toHaveCount(0);
});

test("slow searches never leave clickable results for the previous year", async ({
  page,
  openArchive,
}) => {
  await openArchive("empty");
  await page.locator("input[type=file]").setInputFiles({
    name: "years.json",
    mimeType: "application/json",
    buffer: Buffer.from(
      JSON.stringify(
        [2025, 2026].map((y) => ({
          id: y,
          title: "Trip " + y,
          messages: [
            {
              role: "user",
              content: "needle " + y,
              timestamp: y + "-02-03T12:00:00Z",
            },
          ],
        })),
      ),
    ),
  });
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  const year = page.getByLabel("Year", { exact: true });
  await year.selectOption("2025");
  await page
    .getByRole("textbox", { name: "Search all messages" })
    .fill("needle");
  await expect(page.locator(".turn")).toContainText("needle 2025");
  let resume!: () => void;
  const block = new Promise<void>((resolve) => {
    resume = resolve;
  });
  await page.route("**/api/search", async (route) => {
    await block;
    await route.continue();
  });
  const request = page.waitForRequest("**/api/search");
  await year.selectOption("2026");
  await request;
  try {
    expect(await page.locator(".hit, .turn").count()).toBe(0);
  } finally {
    resume();
  }
  await expect(page.locator(".turn")).toContainText("needle 2026");
});

test("an auxiliary-only library can be read and transferred without inventing a recap", async ({
  page,
  openArchive,
}) => {
  await openArchive("empty");
  await page.locator("input[type=file]").setInputFiles({
    name: "private.jsonl",
    mimeType: "application/json",
    buffer: Buffer.from(
      JSON.stringify({
        tidetape: 1,
        source: "codex",
        id: "extra",
        auxiliary: true,
        messages: [{ role: "user", text: "Small auxiliary trip" }],
      }),
    ),
  });
  await expect(
    page.getByRole("button", { name: "Export private archive", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("View recap")).toHaveCount(0);
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await expect(page.locator(".turn")).toContainText("Small auxiliary trip");
  await expect(
    page.getByRole("button", { name: "Recap", exact: true }),
  ).toHaveCount(0);
});
