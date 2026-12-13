// WHAT IS OWED, ON THE OPENING PAGE, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/owed-rec.mjs <out>
// The owner, 2026-12-12: "Morning line is the opening page on the canvas, no new task for this". The demo world opens with nothing selected
// (locked rule 14); the screen it opens on is recorded (recorder.mjs) - what is owed should stand there with the day, each row opening its task,
// and Not owed taking one off where it stands, nothing else moving. Run against a build without the ledger it records the page as it was.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("owed-rec-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const said = [];
const h = await startHarness();
try {
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.setViewport({ width: 1440, height: 1000 });
  const rec = await record(page, path.join(OUT, "video"), { secs: 40, mb: 60 });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector(".tq-welcome", { visible: true, timeout: 90000 });
  await sleep(5000);
  await page.screenshot({ path: path.join(OUT, "1-opening.png") });
  const rows = await page.evaluate(() => [...document.querySelectorAll("[data-tq-owed-row]")].map((r) => r.innerText.replace(/\s+/g, " ").trim()));
  const selected = await page.evaluate(() => document.querySelectorAll("[data-tq-rail] .card[aria-selected=true]").length);
  said.push(`owed rows on the opening page: ${rows.length}`, ...rows.map((r) => `  - ${r}`), `rail rows selected at start: ${selected}`);
  if (rows.length) {
    const before = await page.evaluate(() => document.querySelector("[data-tq-owed]")?.getBoundingClientRect().top);
    await page.evaluate(() => [...document.querySelectorAll("[data-tq-owed-row]")].at(-1)?.querySelector(".tq-owed-not")?.click());
    await sleep(1500);
    const after = await page.evaluate(() => ({ n: document.querySelectorAll("[data-tq-owed-row]").length, top: document.querySelector("[data-tq-owed]")?.getBoundingClientRect().top }));
    said.push(`Not owed on the last row: ${rows.length} -> ${after.n} rows; the card's top ${before} -> ${after.top}`);
    await page.screenshot({ path: path.join(OUT, "2-not-owed.png") });
    await page.evaluate(() => document.querySelector("[data-tq-owed-row] button.tq-owed-line")?.click());
    await sleep(3000);
    const title = await page.evaluate(() => (document.querySelector(".tq-canvas-live h1, [data-tq-task-page] h1, .tq-canvas-live [data-tq-title]")?.innerText
      || [...document.querySelectorAll(".tq-chat-body .tq-msg")].at(-1)?.innerText || "").replace(/\s+/g, " ").trim());
    said.push(`a row pressed opens: "${title.slice(0, 80)}"`);
    await page.screenshot({ path: path.join(OUT, "3-opened.png") });
  }
  await rec.stop({ sheet: 8 });
  said.push(`page errors: ${errors.length ? errors.join(" || ") : "none"}`);
} catch (e) { said.push(`STOPPED: ${e.message}`); } finally {
  await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n").catch(() => {});
  console.log(said.join("\n"));
  await h.close();
}
