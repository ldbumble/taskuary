// WHAT A FINISHING CALL SAYS IS SAID, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/done-rec.mjs <out folder>
// The owner's live app, 2026-12-11 (Codex): its last act was `taskuary --done "<summary>"` and no words after - the chat drew the call as a
// command row cut off mid-sentence and never told him the result. Here: a command, the finishing call, the turn's end; the summary must stand
// in the chat as the agent's words, whole, and the turn must read done - never stopped. The whole recorded (recorder.mjs).
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("done-rec-out");
const SUMMARY = "Run 12 had a transient connection drop; runs 13 and 14 succeeded and the database confirmed 16 rows landed. No backfill needed.";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [];
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.setViewport({ width: 1440, height: 1000 });
  const { taskId } = await api("/api/fixture/chat-step", { start: "Why did the nightly export fail?", line: "Why did the nightly export fail last night?" });
  const step = (op, more = {}) => api("/api/fixture/chat-step", { taskId, op, ...more });
  await step("work", { detail: "psql -c 'select count(*) from export_rows where run in (13, 14)'" });
  await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-task-page]", { visible: true, timeout: 90000 }); await sleep(2000);
  const rec = await record(page, path.join(OUT, "video"), { secs: 40, mb: 60 });
  const shot = (name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });
  await step("work", { detail: `taskuary --done "${SUMMARY}"` });
  said.push(`done: ${JSON.stringify(await step("done", { summary: SUMMARY })).slice(0, 160)}`); await sleep(2500);
  await step("end"); await sleep(3000); await shot("1-after-done");
  const text = await page.evaluate(() => document.querySelector("[data-tq-task-page]")?.innerText || "");
  said.push(`the summary stands whole as words: ${text.includes(SUMMARY)}`);
  said.push(`"stopped" anywhere on the page: ${/stopped and saved|agent stopped/i.test(text)}`);
  await rec.stop({ sheet: 8 });
  said.push(`page errors: ${errors.length ? errors.join(" || ") : "none"}`);
} catch (e) { said.push(`STOPPED: ${e.message}`); } finally {
  await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n").catch(() => {});
  console.log(said.join("\n"));
  await h.close();
}
