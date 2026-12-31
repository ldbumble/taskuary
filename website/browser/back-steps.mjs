// BACK, STEP BY STEP, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). A small rail of invented work, every server answer held
// SLOW ms; each way of getting somewhere, then Back: what the button said it would bring, what it drew, and how long after the press.
//   SLOW=2500 node browser/back-steps.mjs <out dir>
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const [OUT = path.resolve("back-steps-out")] = process.argv.slice(2), SLOW = Number(process.env.SLOW || 2500);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const h = await startHarness(), all = [];
try {
  const head = { "X-Taskuary-Token": h.token, "Content-Type": "application/json" };
  const world = await fetch(`${h.fixtureApi}/api/fixture/walk/big`, { method: "POST", headers: head, body: JSON.stringify({ tasks: 7, reports: 3, fyi: 6, ideas: 0, meetings: 0 }) }).then((r) => r.json());
  const page = await h.newPage(), guard = page.fixtureRequestGuard; let slow = 0;
  page.off("request", guard);
  page.on("request", (r) => (slow && r.url().includes("/api/") ? setTimeout(() => guard(r), slow) : guard(r)));
  await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector(".tq-rail-walk [data-tq-walk-back]", { timeout: 90000 }); await sleep(3000);
  // what is on screen: the item in the canvas, a page over it, or the walk's end - by the words on it
  await page.evaluate(() => {
    window.seen = () => { const vis = (e) => e.offsetParent && e.getBoundingClientRect().height > 40;
      const c = [...document.querySelectorAll("[data-tq-canvas-item]")].filter(vis).pop(), k = c?.getAttribute("data-tq-canvas-item") || "";
      const row = [...document.querySelectorAll(".tq-pile-row[data-tq-key]")].find((e) => e.dataset.tqKey === k);
      const b = document.querySelector(".tq-rail-walk [data-tq-walk-back]"), view = document.querySelector('[data-tq-view][aria-selected="true"]')?.dataset.tqView;
      return { view, key: k, on: k.startsWith("fyis:") ? `${k.split(",").length} fyi` : (row || c)?.innerText.replace(/\s+/g, " ").trim().slice(0, 60) || "", hash: location.hash, back: b ? { off: b.disabled, says: b.title || b.getAttribute("aria-label"), w: Math.round(b.getBoundingClientRect().width) } : null }; };
    window.timed = (press) => new Promise((done) => { const was = JSON.stringify([seen().key, seen().view]), t0 = performance.now(); press();
      const tick = () => { const s = seen(), ms = Math.round(performance.now() - t0); if (JSON.stringify([s.key, s.view]) !== was || ms > 9000) done({ ms: ms > 9000 ? null : ms, ...s }); else requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
  });
  const press = (sel) => page.evaluate((s) => timed(() => document.querySelector(s)?.click()), sel), BACK = ".tq-rail-walk [data-tq-walk-back]", NEXT = ".tq-rail-walk [data-tq-next]";
  const row = (n) => page.evaluate((k) => timed(() => { const r = [...document.querySelectorAll(".tq-pile-row[data-tq-key]")].find((e) => e.innerText.includes(k)); (r?.querySelector(".card") || r)?.click(); }), n);
  const go = (hash) => page.evaluate((x) => timed(() => { location.hash = x; }), hash);
  const say = (what, r) => { all.push({ what, ...r }); console.log(`${what.padEnd(34)} ${String(r.ms).padStart(5)} ms  ${r.view}|${r.on}|${r.hash}   Back: ${r.back?.off ? "(grey)" : r.back?.says}  w${r.back?.w}`); };
  const settle = () => sleep(slow * 2 + 600);
  const step = async (what, p) => { say(what, await p()); await settle(); };
  slow = SLOW;
  const rec = await record(page, path.join(OUT, "frames"), { fps: 4, secs: 240 });
  await step("open #1", () => row("#1")); await step("Next", () => press(NEXT)); await step("Next", () => press(NEXT));
  await step("BACK after Next", () => press(BACK)); await step("Next from there", () => press(NEXT));
  await step("click #6", () => row("#6")); await step("BACK after a click", () => press(BACK));
  await step("click report 2", () => row("report 2")); await step("click #7", () => row("#7"));
  say("BACK at once 1", await press(BACK)); say("BACK at once 2", await press(BACK)); say("BACK at once 3", await press(BACK));
  await page.screenshot({ path: path.join(OUT, "three.png") }); await settle(); say("...answers in", { ms: 0, ...await page.evaluate(() => seen()) });
  await step("click #5", () => row("#5")); await step("Settings", () => go("#settings=config")); await step("the page's own Back", () => press('[data-tq-nav="back"]'));
  say("click #3, answer out", await row("#3")); await step("BACK pressed at once", () => press(BACK));
  say("Next, answer out", await press(NEXT)); await step("BACK pressed at once", () => press(BACK));
  await step("click report 1", () => row("report 1"));
  await step("Next (reads report 1)", () => press(NEXT)); await step("BACK to a read report", () => press(BACK));
  await fetch(`${h.fixtureApi}/api/tasks/${world.tasks[3]}`, { method: "PATCH", headers: head, body: JSON.stringify({ Status: "done" }) });
  await step("a closed task by link", () => go(`#task=${world.tasks[3]}`)); await step("BACK from it", () => press(BACK));
  await step("click #2", () => row("#2"));
  await step("Mark done", () => page.evaluate(() => timed(() => [...document.querySelectorAll("button")].find((b) => /^Mark done/.test(b.innerText.trim()) && b.offsetParent)?.click())));
  await step("BACK after Mark done", () => press(BACK));
  await step("click #3", () => row("#3")); await step("MetaChat", () => go("#metachat"));
  await step("a task from MetaChat", () => go(`#task=${world.tasks[4]}`)); await step("BACK to MetaChat", () => press(BACK));
  await rec.stop({ sheet: 24 });
  slow = 0; await go(`#task=${world.tasks[4]}`); await sleep(1500);
  await page.reload({ waitUntil: "domcontentloaded" }); await page.waitForSelector(BACK, { timeout: 90000 }); await sleep(3000);
  console.log("after a reload", JSON.stringify(await page.evaluate(() => { const b = document.querySelector(".tq-rail-walk [data-tq-walk-back]"); return { off: b.disabled, says: b.title }; })));
  await writeFile(path.join(OUT, "steps.json"), JSON.stringify(all, null, 1));
} finally { await h.close(); }
