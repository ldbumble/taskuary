// HIS WORDS ON AN ITEM START ITS TASK - recorded per kind (the owner, 2026-11-30: "the whole view DISAPPEARED", "the selected task on the canvas
// went to next advisor idea", "it should have the advisor idea and then what i typed in"). On the instance press-keep.mjs holds up with
// TASKUARY_FIXTURE_ITEMS=1 (fixture_items.py: the demo's starts let through, a stand-in agent): for each kind - an Advisor idea, an FYI, a
// report, a dashboard, a routine's run - its rail row is pressed, a line typed in its box and sent, and the screen recorded with a probe that
// reads, every frame: is anything on the table, which row is selected, is his line drawn, is the working line under it, is the item above it.
//   PRESS_OUT=<folder> node browser/item-start.mjs <label> [kinds,...]      ->  <folder>/<label>/<kind>/ (frames, sheet.png, probe.json, README.txt)
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { api, connect, out, sleep } from "./press-lib.mjs";
import { note, record } from "./recorder.mjs";

const [label = "run", only = ""] = process.argv.slice(2);
const { browser, page } = await connect(), root = path.join(out, label);
await mkdir(root, { recursive: true });

const PROBE = () => {
  const vis = (e) => !!e && e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().height > 0;
  const all = (css) => [...document.querySelectorAll(css)].filter(vis);
  const w = window.__tqItem = { rows: [], words: "", t0: performance.now() };
  const read = () => {
    const page = all("[data-tq-task-page]")[0] || null, made = all("[data-tq-made-page], [data-tq-item-sections]")[0] || null, item = all("[data-tq-canvas-item]")[0] || null;
    const lines = all("[data-tq-chat-line]").map((e) => e.innerText.trim());
    const his = lines.findIndex((t) => w.words && t.includes(w.words));
    const arrived = all("[data-tq-chat-arrived]").length, working = all("[data-tq-working], [data-tq-working-line], [data-tq-starting]").length;
    const box = item || page || made;
    // ...AND WHERE THINGS STAND (round 36: the item's view was replaced ~1.2 s after Send by the task page's, laid out another way): which view is
    // drawn - the item's sections or the task page - and where his line and the chat's box are; a change after his line is drawn is a jump
    const at = (e) => { const r = e?.getBoundingClientRect(); return r ? `${Math.round(r.left)},${Math.round(r.top)},${Math.round(r.width)}` : ""; };
    const hisEl = all("[data-tq-chat-line]").find((e) => w.words && e.innerText.includes(w.words));
    return { t: Math.round(performance.now() - w.t0), hash: location.hash, task: page ? page.getAttribute("data-tq-task-page") : null, made: !!made,
      table: !!box && box.innerText.trim().length > 20, his: his >= 0, working: working > 0, arrivedAbove: his >= 0 && arrived > 0,
      selected: document.querySelector("[data-tq-rail] .tq-pile-row.current")?.getAttribute("data-tq-key") || null,
      view: all("[data-tq-item-sections]").length ? "item" : page ? (/^\d+$/.test(page.getAttribute("data-tq-task-page") || "") ? "task" : "made") : "", hisAt: at(hisEl), boxAt: at(all(".tq-aui-input")[0]) };
  };
  const tick = () => { const r = read(), last = w.rows.at(-1);
    if (!last || JSON.stringify({ ...last, t: 0 }) !== JSON.stringify({ ...r, t: 0 })) w.rows.push(r);
    if (w.on) requestAnimationFrame(tick); };
  // ...every time from his press: the pointer going down on Send is 0
  window.addEventListener("pointerdown", () => { if (w.on && !w.pressed) { w.pressed = true; const d = performance.now() - w.t0; w.t0 += d; w.rows.forEach((r) => { r.t -= Math.round(d); }); } }, true);
  w.start = (words) => { w.words = words; w.rows = []; w.t0 = performance.now(); w.pressed = false; w.on = true; tick(); };
  w.stop = () => { w.on = false; return w.rows; };
};

const pile = async () => (await api("/api/funnel/pile?force=1")).items || [];
const sources = async () => (await api("/api/sources")).data || [];
async function pick(kind) {
  const items = await pile();
  if (kind === "idea") { await api("/api/fixture/idea", { key: `idea:pilot-check-${Date.now()}` }); await sleep(400); return (await pile()).find((i) => i.kind === "idea"); }
  if (kind === "fyi") return items.find((i) => i.kind === "fyi" && i.mid && !i.tid);
  if (kind === "handful") return { key: "", kind: "fyis" };          // ...walked to: the FYI handful the walk puts up (Next)
  const srcs = await sources(), cfg = (i) => { const s = srcs.find((x) => x.SourceId === i.source_id); try { return JSON.parse(s?.ConfigJson || "{}"); } catch { return {}; } };
  if (kind === "report") return items.find((i) => i.kind === "report" && !i.dashboard && i.mid && cfg(i).type !== "agent");
  if (kind === "dashboard") return items.find((i) => i.kind === "report" && i.dashboard && i.mid);
  if (kind === "routine") {
    if (!items.some((i) => i.kind === "report" && i.mid && cfg(i).type === "agent")) { await api("/api/fixture/routine-run", {}); await sleep(400); }
    const [now, s2] = [await pile(), await sources()], c2 = (i) => { try { return JSON.parse(s2.find((x) => x.SourceId === i.source_id)?.ConfigJson || "{}"); } catch { return {}; } };
    return now.find((i) => i.kind === "report" && i.mid && c2(i).type === "agent");
  }
  return null;
}

const rows = [];
for (const kind of (only || "idea,fyi,handful,report,dashboard,routine").split(",")) {
  const it = await pick(kind);
  if (!it) { console.log(`${kind.padEnd(10)} no such item on the rail - skipped`); rows.push({ kind, skipped: true }); continue; }
  await page.evaluate(PROBE);
  await page.goto(page.url().split("#")[0], { waitUntil: "domcontentloaded" }); await sleep(2500);
  await page.evaluate(PROBE);
  const sendToAgent = (scope) => page.evaluate((sc) => [...document.querySelectorAll(`${sc} button`)].find((b) => b.getBoundingClientRect().width && b.innerText.trim() === "Send to agent")?.click(), scope);
  if (it.kind === "fyis") {
    // ...the walk's Next until the handful is on the table, then one of its lines' Send to agent: the box takes it with the others as chips
    await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.getBoundingClientRect().width && b.innerText.trim() === "Walk me through my tasks")?.click()); await sleep(1500);
    for (let n = 0; n < 25 && !(await page.$("[data-tq-item-sections=fyis]")); n++) {
      await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.getBoundingClientRect().width && /^Next/.test(b.innerText.trim()) && !b.disabled)?.click()); await sleep(900);
    }
    if (!(await page.$("[data-tq-item-sections=fyis]"))) { console.log(`${kind.padEnd(10)} the walk put up no FYI handful - skipped`); rows.push({ kind, skipped: true }); continue; }
    await sendToAgent("[data-tq-item-sections=fyis]"); await sleep(900);
  } else {
    const sel = `[data-tq-rail] .tq-pile-row[data-tq-key="${it.key}"]`;
    let row = await page.waitForSelector(sel, { timeout: 8000 }).catch(() => null);
    // ...a row under its band's "N more" opens it first
    if (!row) { await page.evaluate(() => [...document.querySelectorAll("[data-tq-rail] button, [data-tq-rail] [role=button]")].filter((b) => / more /.test(` ${b.innerText} `)).forEach((b) => b.click()));
      await sleep(800); row = await page.waitForSelector(sel, { timeout: 5000 }).catch(() => null); }
    if (!row) { console.log(`${kind.padEnd(10)} its row is not on the rail - skipped`); rows.push({ kind, skipped: true, key: it.key }); continue; }
    await row.click(); await sleep(1800);
  }
  let input = await page.waitForSelector(".tq-aui-input", { visible: true, timeout: 4000 }).catch(() => null);
  // ...an FYI's box is its Send to agent's: the press puts the item on it as a chip
  if (!input) { await sendToAgent("body"); input = await page.waitForSelector(".tq-aui-input", { visible: true, timeout: 4000 }).catch(() => null); }
  if (!input) { console.log(`${kind.padEnd(10)} no box on its view - skipped`); rows.push({ kind, skipped: true, key: it.key }); continue; }
  const words = `What does this mean for Erin Blake's close (${kind})?`;
  await input.click(); await page.keyboard.type(words, { delay: 8 }); await sleep(300);
  const dir = path.join(root, kind), rec = await record(page, dir);
  await sleep(400);
  await page.evaluate((w) => window.__tqItem.start(w), words);
  const send = await page.$("[data-tq-task-page] .tq-aui-send, .tq-aui-send");
  await send.click();
  await sleep(7000);
  const probe = await page.evaluate(() => window.__tqItem.stop());
  const frames = await rec.stop({ sheet: 12 });
  await writeFile(path.join(dir, "probe.json"), JSON.stringify(probe, null, 1));
  // what the probe saw, from the press on
  const blank = probe.filter((r) => !r.table).map((r) => r.t), firstHis = probe.find((r) => r.his)?.t ?? null, firstWorking = probe.find((r) => r.his && r.working)?.t ?? null;
  const gaps = []; let from = null;
  probe.forEach((r, i) => { if (!r.table && from == null) from = r.t; if (r.table && from != null) { gaps.push([from, r.t]); from = null; } if (i === probe.length - 1 && from != null) gaps.push([from, r.t]); });
  const keys = [...new Set(probe.map((r) => r.selected))], task = probe.findLast((r) => r.task)?.task || null, last = probe.at(-1) || {};
  // ...his line gone again once drawn (a swap that dropped it), and the selection off every row for a beat
  const lost = probe.filter((r, i) => firstHis != null && r.t > firstHis && !r.his && probe.slice(i).some((x) => x.his)).map((r) => r.t);
  const unselected = probe.filter((r) => r.t >= 0 && !r.selected).map((r) => r.t);
  // ...every move of his line or the box once his line stands, and every change of the view drawn after the press: a relayout
  const after = probe.filter((r) => firstHis != null && r.t >= firstHis);
  const moved = after.filter((r, i) => i && ((r.hisAt && after[i - 1].hisAt && r.hisAt !== after[i - 1].hisAt) || (r.boxAt && after[i - 1].boxAt && r.boxAt !== after[i - 1].boxAt)))
    .map((r) => `${r.t}ms his ${r.hisAt} box ${r.boxAt}`);
  const views = probe.filter((r, i) => r.t >= 0 && r.view && r.view !== probe[i - 1]?.view).map((r) => `${r.view}@${r.t}`);
  const sum = { kind, key: it.key, words, blankMs: gaps.reduce((a, [x, y]) => a + (y - x), 0), gaps, firstHisMs: firstHis, firstHisWithWorkingMs: firstWorking, hisLineLostAt: lost, unselectedAt: unselected,
    itemAboveHisLine: !!last.arrivedAbove, selectionPath: keys, endsOnTask: task, endHash: last.hash, frames: frames.length, moved, views };
  rows.push(sum);
  await note(dir, { done: `${kind}: its rail row pressed, "${words}" typed in its box, Send pressed.`,
    expect: "At the press his line is drawn with the working line under it, the item above it, on the same view - no blank beat, no jump, the selection on his item as it becomes its task.",
    saw: `blank ${sum.blankMs} ms ${JSON.stringify(gaps)}; his line at ${firstHis} ms, with working at ${firstWorking} ms; item above his line at the end: ${sum.itemAboveHisLine}; `
      + `selected rows over time: ${keys.join(" -> ")}; ended on task ${task} (${last.hash}). ${frames.length} frames. `
      + `Views after the press: ${views.join(" -> ") || "none"}; his line or the box moved: ${moved.length ? moved.join("; ") : "never"}.`,
    verdict: !sum.blankMs && firstWorking != null && firstWorking < 300 && sum.itemAboveHisLine && !lost.length && !unselected.length && !moved.length && views.length <= 1 ? "ok" : "FINDING" });
  console.log(`${kind.padEnd(10)} blank ${String(sum.blankMs).padStart(5)} ms  his line ${String(firstHis).padStart(5)} ms  +working ${String(firstWorking).padStart(5)} ms  line lost ${lost.length ? `${lost[0]}..${lost.at(-1)} ms` : "never"}`
    + `  item above ${sum.itemAboveHisLine}  unselected ${unselected.length ? `${unselected[0]}..${unselected.at(-1)} ms` : "never"}  ends on task ${task}`
    + `  views ${views.join(">") || "-"}  moved ${moved.length ? moved.map((m) => m.split("ms")[0]).join(",") + " ms" : "never"}`);
}
await writeFile(path.join(root, "summary.json"), JSON.stringify(rows, null, 1));
console.log(`\n${root}`);
browser.disconnect();
