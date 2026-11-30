// A ROUTINE'S CHAT STARTS OVER EACH RUN, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/routine-fresh.mjs <out folder>
// The owner, 2026-11-30: "it should clear the chat and start over every day no?" - and the second day's question card was drawn nowhere. A routine
// run on two days (fixture /api/fixture/routine-runs): the second day stands open with its own questions card, the first folded above it.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";

const OUT = process.argv[2] || path.resolve("routine-fresh-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  await mkdir(OUT, { recursive: true });
  const { taskId } = await api("/api/fixture/routine-runs", {});
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
  const conv = await api(`/api/tasks/${taskId}/conversation`);
  await writeFile(path.join(OUT, "conversation.json"), JSON.stringify(conv, null, 2));
  try { await page.waitForSelector("[data-tq-task-page] [data-tq-earlier-runs]", { visible: true, timeout: 60000 }); }
  catch (e) { await page.screenshot({ path: path.join(OUT, "0-no-fold.png") }); throw e; }
  await sleep(2500);
  // ...what stands open and what the fold holds: the questions cards, the rows, the order under the second day's turn
  const look = () => page.evaluate(() => {
    const fold = document.querySelector("[data-tq-earlier-runs]"), vis = (e) => e && e.getClientRects().length > 0;
    const asks = [...document.querySelectorAll("[data-tq-task-page] [data-tq-ask]")];
    return { fold: fold?.querySelector("summary")?.innerText, foldOpen: !!fold?.querySelector("details[open]"),
      asksShown: asks.filter(vis).length, asksInFold: asks.filter((a) => fold?.contains(a)).length,
      liveAsk: asks.filter((a) => vis(a) && !fold?.contains(a)).map((a) => a.innerText.replace(/\s+/g, " ").slice(0, 120)),
      rowsOpen: [...document.querySelectorAll("[data-tq-task-page] [data-tq-item]")].filter((x) => vis(x) && !fold?.contains(x)).map((x) => x.innerText.replace(/\s+/g, " ").slice(0, 110)),
      box: document.querySelector("[data-tq-task-page] textarea")?.getAttribute("placeholder") || "" };
  });
  const a = await look();
  await page.screenshot({ path: path.join(OUT, "1-second-day-open-earlier-folded.png") });
  await page.evaluate(() => document.querySelector("[data-tq-earlier-runs] .tq-aui-fold-btn")?.click()); await sleep(1200);
  await page.evaluate(() => document.querySelector("[data-tq-earlier-runs]")?.scrollIntoView({ block: "start" })); await sleep(500);
  const b = await look();
  await page.screenshot({ path: path.join(OUT, "2-earlier-run-opened.png") });
  const said = JSON.stringify({ folded: a, opened: b, errors }, null, 2);
  await writeFile(path.join(OUT, "look.json"), said); console.log(said);
} finally { await h.close(); }
