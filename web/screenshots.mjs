// Records the README pictures from the live page: node screenshots.mjs https://the.site
import { execFileSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright";

const [PAGE] = process.argv.slice(2);
const OUT = "../docs";
const browser = await chromium.launch();

async function open(options) {
  const page = await browser.newPage(options);
  await page.goto(PAGE);
  await page.waitForSelector("mark");
  await page.waitForTimeout(1800);
  return page;
}

async function ask(page, question) {
  await page.getByRole("button", { name: question }).click();
  await page.waitForFunction(() => document.querySelector("[data-waiting=true]") === null, null, {
    timeout: 40_000,
  });
}

const phone = await open({ viewport: { width: 390, height: 1130 }, deviceScaleFactor: 2 });
await phone.screenshot({ path: `${OUT}/phone.png` });

const desk = await open({ viewport: { width: 1360, height: 840 }, deviceScaleFactor: 1.5 });
await ask(desk, "How do I renew my passport?");
await desk.waitForTimeout(1500);
await desk.screenshot({ path: `${OUT}/no-answer.png` });

const size = { width: 1360, height: 840 };
const dir = mkdtempSync(join(tmpdir(), "docurag-"));
const filmed = await open({ viewport: size, recordVideo: { dir, size } });
const before = Date.now();
await ask(filmed, "Is it possible to work while receiving benefits?");
await filmed.waitForTimeout(4500);
const seconds = (Date.now() - before) / 1000 + 0.8;
await filmed.close();
const film = await filmed.video().path();
const look = "fps=12,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse=dither=none";
execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-sseof", `-${seconds}`, "-i", film, "-vf", look, `${OUT}/asking.gif`]);
await browser.close();
