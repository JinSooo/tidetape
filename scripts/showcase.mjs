// Generate public documentation only from the isolated, fictional archive.
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright";
import { launch } from "./harness.mjs";

const demo = await launch("demo");
const browser = await chromium.launch();
const root = "dist/showcase";
await mkdir(root, { recursive: true });
try {
  for (const locale of ["en", "zh"]) {
    const page = await browser.newPage({
      viewport: { width: 1600, height: 1000 },
      locale,
      reducedMotion: "reduce",
    });
    await page.goto(demo.url);
    await page.locator(".scene0").waitFor();
    if (!(await page.locator(".demoTag").isVisible()))
      throw Error("A fictional sample is required.");
    const snapshot = async (name) => {
      await page.evaluate(async () => {
        await document.fonts.ready;
        await Promise.all(Array.from(document.images, (img) => img.decode()));
      });
      await page.screenshot({ path: join(root, locale + "-" + name + ".png") });
    };
    await snapshot("cover");
    const dialog = page.locator("dialog");
    await page
      .locator(".deckControls button[title]")
      .filter({ has: page.locator("svg.lucide-download") })
      .click();
    const file = page.waitForEvent("download");
    await dialog.locator(".choice").nth(2).click();
    const book = await file;
    await book.saveAs(join(root, book.suggestedFilename()));
    for (const i of [2, 4, 7]) {
      await page.locator(".scrubber button").nth(i).click();
      await snapshot("chapter-" + (i + 1));
    }
    await page.locator("nav button").nth(1).click();
    await page.locator(".echoMain").waitFor();
    await snapshot("atlas");
    await page.locator("nav button").nth(2).click();
    await page.locator(".turn").first().waitFor();
    await page
      .locator(".queryRow input")
      .fill(locale === "zh" ? "鲸歌" : "light");
    await page.locator(".turn mark").first().waitFor();
    await snapshot("archive");
    await page.close();
  }
} finally {
  await browser.close();
  await demo.close();
}
