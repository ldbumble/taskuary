// AN ADVISOR IDEA: ITS PROMPT RIGHT, THE IDEA LEFT, BEFORE AND AFTER HIS SEND (the owner, 2026-12-23: "right side is input into advisor prompt and left
// side is result"; 2026-12-22: "the card from the advisor disappears") - pressed on the real page, every frame read. Nothing here runs in CI.
//   TASKUARY_FIXTURE_ITEMS=1 node browser/idea-sides.mjs <out>      W=390 for a phone
import path from "node:path";
import { mkdir } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("idea-sides-out"), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness(), bad = [], ok = (is, what) => { console.log(is ? "ok " : "BAD", what); if (!is) bad.push(what); };
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const NEXT = "Write the three checks Erin Blake signs off on.", WINDOW = "Look through the last week of mail for work that has no owner.", HIS = "Start with the export check.";
const sides = (next, his) => { const vis = (e) => e && e.getClientRects().length && e.getBoundingClientRect(), all = (c) => [...document.querySelectorAll(c)].filter(vis);
  const chat = all(".tq-conv")[0], c = vis(chat), line = all("[data-tq-auto-line] .tq-aui-user-bubble")[0], turn = all("[data-tq-turn-cards] .tq-turn-frame").find((e) => e.innerText.includes(next));
  const mine = all("[data-tq-chat-line]").find((e) => e.innerText.includes(his))?.querySelector(".tq-aui-user-bubble"), r = (e) => { const b = vis(e); return b && { l: Math.round(b.x - c.x), r: Math.round(c.right - b.right), w: Math.round(b.width), y: Math.round(b.y) }; };
  return { chat: c && Math.round(c.width), prompt: c && r(line), idea: c && r(turn), his: c && r(mine), arrived: all("[data-tq-chat-arrived]").length, head: line?.closest("[data-tq-auto-line]")?.innerText.slice(0, 60), by: turn?.closest(".tq-aui-message")?.querySelector(".tq-aui-role")?.innerText }; };
try {
  await mkdir(OUT, { recursive: true });
  await api("/api/fixture/idea", { key: "idea:lookout-pilot", kind: "money", text: "Give Finance an acceptance check for the ledger pilot",
    action: { type: "lookout", next_step: NEXT, pitch: "Finance signs off once, not three times.", why: "Erin asked twice this week.", window: WINDOW, whole: true } });
  const { key } = (await api("/api/funnel/pile?force=1")).items.find((i) => i.kind === "idea" && /ledger pilot/.test(i.title));
  const page = await h.newPage(), errors = []; page.on("pageerror", (e) => errors.push(e.message));
  await page.setViewport({ width: Number(process.env.W || 1440), height: 900 });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-rail] .tq-pile-row", { timeout: 40000 }); await sleep(1500);
  const css = `[data-tq-rail] .tq-pile-row[data-tq-key="${key}"]`;
  if (!(await page.$(css))) { await page.evaluate(() => [...document.querySelectorAll("[data-tq-rail] button, [data-tq-rail] [role=button]")].filter((b) => / more /.test(` ${b.innerText} `)).forEach((b) => b.click())); }
  const row = await page.waitForSelector(css, { timeout: 8000 });
  await row.evaluate((e) => (e.querySelector(".card") || e).click());
  await page.waitForSelector("[data-tq-made-page] .tq-aui-input", { visible: true, timeout: 10000 }); await sleep(1500);
  const before = await page.evaluate(sides, NEXT, HIS); console.log("before", JSON.stringify(before)); await page.screenshot({ path: path.join(OUT, "1-idea.png") });
  const placed = (s, when) => { ok(s.prompt && s.prompt.r < s.prompt.l, `${when}: the prompt is on the right`); ok(s.idea && (s.idea.l < s.idea.r || (s.chat < 421 && s.idea.l <= 3)), `${when}: the idea is on the left`);
    ok(s.idea && s.idea.w <= Math.max(s.chat * 0.71, Math.min(s.chat, 421)), `${when}: the idea is no wider than 70%`); ok(!s.arrived, `${when}: the idea is not drawn as a message`); };
  placed(before, "idea");
  await page.click("[data-tq-made-page] .tq-aui-input"); await page.keyboard.type(HIS); await sleep(200);
  await page.evaluate((src, next, his) => { const read = eval(src); window.__f = []; const t0 = performance.now();
    const go = () => { const s = read(next, his); window.__f.push({ t: Math.round(performance.now() - t0), idea: !!s.idea, arrived: s.arrived, his: !!s.his }); if (performance.now() - t0 < 8000) requestAnimationFrame(go); }; go(); }, `(${sides})`, NEXT, HIS);
  const rec = await record(page, path.join(OUT, "send"));
  await page.evaluate(() => [...document.querySelectorAll("[data-tq-made-page] .tq-aui-send")].find((b) => b.getClientRects().length).click()); await sleep(8200); await rec.stop({ sheet: 12 });
  const after = await page.evaluate(sides, NEXT, HIS), f = await page.evaluate(() => window.__f); console.log("after ", JSON.stringify(after)); await page.screenshot({ path: path.join(OUT, "2-task.png") });
  placed(after, "task"); ok(after.his && after.idea && after.his.y > after.idea.y && after.his.r < after.his.l, "his line is under it, on the right");
  const gone = f.filter((x) => !x.idea); ok(!gone.length || gone.at(-1).t - gone[0].t < 700, `the idea is away only while the task opens (${gone.length} of ${f.length} frames without it${gone.length ? `, ${gone[0].t}-${gone.at(-1).t} ms` : ""})`);
  ok(!f.some((x) => x.arrived), "never drawn as a message in between"); ok(!errors.length, `no page errors ${errors.join("; ").slice(0, 200)}`);
} finally { await h.close?.(); await h.stop?.(); }
console.log(bad.length ? `${bad.length} BAD` : "ALL OK"); process.exit(bad.length ? 1 : 0);
