/* THE OWNER'S SCREEN RULES, CHECKED ON THE REAL PAGE (CI's `rule-checks` job; rules.mjs is the table). The demo world - invented people, recorded
   agents, no model - in a headless Chrome (harness.mjs), at each of WIDTHS: every scene below drives the page as he does and hands what the
   sampler saw to the rows that judge it.   node browser/rule-checks.mjs [rule id ...] [--out results.json]
   Exit 1 when a rule is broken. A row that fails is a regression of something he ruled on: fix the product, never the row. */
import { readFile, writeFile } from "node:fs/promises";
import { RULES, SAMPLER, WIDTHS } from "./rules.mjs";

// ...the demo's one live scene: a thread whose agent works turn after turn, redraws its view and raises a card (demo._play_scene)
process.env.TASKUARY_DEMO_SCENE = "availability"; process.env.TASKUARY_DEMO_SCENE_PACE ||= "1.3";
const { startHarness } = await import("./harness.mjs");
const args = process.argv.slice(2), out = args.includes("--out") ? args.splice(args.indexOf("--out"), 2)[1] : "";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness(), page = await h.newPage(), errors = [], all = [], results = [];
await page.evaluateOnNewDocument(SAMPLER);
page.on("pageerror", (e) => errors.push(e.message));

const CHAT = (tid) => `[data-tq-task-page="${tid}"] .tq-aui-viewport [data-tq-item]`;
// ...until the page has drawn nothing new for `ms`
const quiet = async (ms = 600, cap = 15000) => { for (let n = -1, at = Date.now(), t0 = at; Date.now() - t0 < cap; await sleep(100)) {
  const now = await page.evaluate(() => window.__rc.frames.length); if (now !== n) { n = now; at = Date.now(); } else if (Date.now() - at >= ms) return; } };
const take = async () => { const d = await page.evaluate(() => ({ frames: window.__rc.frames, marks: window.__rc.marks })); all.push(...d.frames); return d; };
// ...a click that lands: what React draws again between the look and the click is looked up again
const click = async (sel) => { for (let i = 0; i < 4; i++) { try { await page.click(sel); return true; } catch { await sleep(250); } } return false; };
const reset = () => page.evaluate(() => window.__rc.reset());
// the page loaded afresh; `home`: ...and where that brings back the task he was on, the Assistant's new chat - the home
const load = async () => { if (page.url().startsWith(h.ui)) { await page.evaluate(() => history.replaceState(null, "", "/")); await page.reload({ waitUntil: "domcontentloaded" }); } else await page.goto(h.ui, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-tid]", { timeout: 60000 }); await quiet(1000); };
const home = async () => { await load(); if (await page.$("[data-tq-task-page]")) { await page.click("[data-tq-new-chat], [data-tq-new-chat-head]"); await page.waitForSelector("[data-tq-task-page]", { hidden: true }); await quiet(); } };
const open = async (tid, wait = 8000) => { await page.evaluate((t) => { window.__rc.reset(); location.hash = `#task=${t}`; }, tid); await page.waitForSelector(CHAT(tid), { timeout: wait }); await quiet(); };
// ...a request held for `ms`, as a real server's answer takes: what the page draws meanwhile is what he would see
const hold = (path, ms) => { const on = (r) => (path.test(new URL(r.url()).pathname) && r.method() === "POST" ? setTimeout(() => page.fixtureRequestGuard(r), ms) : page.fixtureRequestGuard(r));
  page.removeAllListeners("request"); page.on("request", on); };

const SCENES = {
  // the app just started: what the page's first load selects (once: the demo's home is made afresh for a run, never relaunched)
  async home(ctx) {
    const first = !page.url().startsWith(h.ui);
    await load();
    ctx.tids = await page.evaluate(() => [...new Set([...document.querySelectorAll("[data-tq-tid]")].map((r) => +r.getAttribute("data-tq-tid")))]);
    return !first ? null : page.evaluate(() => { const rows = [...document.querySelectorAll("[data-tq-tid]")];
      return { rows: rows.length, current: rows.filter((r) => r.matches(".current, [aria-current], [aria-selected=true]")).length, stop: rows.findIndex((r) => r.querySelector('[tabindex="0"]')),
        task: document.querySelector("[data-tq-task-page]")?.getAttribute("data-tq-task-page") || (/task=(\d+)/.exec(location.hash) || [])[1] || "" }; });
  },
  // the live scene: opened, it plays by itself until its card waits
  async live(ctx) {
    if (ctx.played.done) return null; ctx.played.done = true;
    const tid = Math.max(...ctx.tids);
    await open(tid, 20000);
    const had = (await take()).frames.at(-1).boxes.filter((b) => b[1] === "item").length; await reset();
    await page.waitForSelector(`[data-tq-task-page="${tid}"] [data-tq-act-state="waiting"]`, { timeout: 120000 }).catch(() => {}); await quiet(3000);
    const d = await take();
    return { ...d, turns: new Set(d.frames.flatMap((f) => f.boxes.filter((b) => b[1] === "item").map((b) => b[0]))).size - had };
  },
  // every task on the rail that has a chat, as it stands once opened - and the links its chat offers
  async chats(ctx) {
    const got = [];
    for (const tid of ctx.tids) {
      try { await open(tid, 3000); } catch { continue; }
      got.push({ tid, frames: (await take()).frames.slice(-1), ...(await page.evaluate((tid) => { const p = document.querySelector(`[data-tq-task-page="${tid}"]`);
        return { links: [...p.querySelectorAll('.tq-aui-viewport a[href^="#task="], .tq-aui-viewport a[href^="#report="]')].map((a) => a.getAttribute("href")),
          sends: !!p.querySelector(':is([data-tq-review-kind="email"], [data-tq-review-kind="reply"])[data-tq-act-state="waiting"] [data-tq-press="approve"]'), box: !!p.querySelector("textarea") }; }, tid)) });
    }
    ctx.chats = got;
    return got;
  },
  // from the home, his click on a rail row: the time to its chat, and every read of it the page made
  async open(ctx) {
    const tid = ctx.chats[0].tid, reads = [], seen = (r) => { const p = new URL(r.url()).pathname; if (r.method() === "GET" && p.startsWith(`/api/tasks/${tid}`)) reads.push(p); };
    await home(); await reset(); page.on("request", seen);
    await page.click(`[data-tq-tid="${tid}"] .card`); await page.waitForSelector(CHAT(tid)); await quiet(1500);
    page.off("request", seen);
    const d = await take();
    return { ms: d.frames.find((f) => f.chat && f.boxes.length).t - d.marks.press, reads: reads.filter((p) => /\/(open|conversation)$/.test(p)), every: reads };
  },
  // his line typed into the longest chat with no card waiting, its answer held a beat
  async line(ctx) {
    const c = ctx.chats.filter((c) => c.box && !c.frames[0].boxes.some((b) => b[6] === "waiting")).sort((a, b) => b.frames[0].boxes.length - a.frames[0].boxes.length)[0];
    await open(c.tid);
    const before = (await take()).frames.at(-1).boxes.map((b) => b[0]);
    hold(/\/assistant\/messages$/, 1200); await reset();
    await page.type(`[data-tq-task-page="${c.tid}"] textarea`, "Thank you"); await page.keyboard.press("Enter");
    await page.waitForResponse((r) => /\/assistant\/messages$/.test(new URL(r.url()).pathname)); await quiet(2000);
    return { ...(await take()), before };
  },
  // Send on a letter's card, its answer held a beat; then the task opened again
  async press(ctx) {
    const c = ctx.chats.find((c) => c.sends && !ctx.pressed.has(c.tid)); ctx.pressed.add(c.tid);
    await open(c.tid); hold(/\/api\/reviews?\/\d+\/(send|decide)$/, 800); await reset();
    await page.click(`[data-tq-task-page="${c.tid}"] [data-tq-act-state="waiting"] [data-tq-press="approve"]`);
    await page.waitForResponse((r) => /\/(send|decide)$/.test(new URL(r.url()).pathname)); await quiet(2500);
    const d = await take();
    return { ...d, tid: c.tid };
  },
  // a link to a task (the Assistant's answer on the home, from the demo's recording) and one to a report (a chat's), each clicked
  async links(ctx) {
    const got = [], shown = (href) => page.waitForFunction((href) => { const [, kind, id] = /#(task|report)=(.+)/.exec(href);
      return kind === "task" ? !!document.querySelector(`[data-tq-task-page="${id}"] .tq-aui-viewport [data-tq-item]`) : location.hash === href && !!document.querySelector("[data-tq-browse-one]"); },
      { timeout: 8000 }, href).then(() => true, () => false);
    const ask = Object.keys(JSON.parse(await readFile(process.env.TASKUARY_DEMO_ANSWERS || new URL("demo_answers.json", import.meta.url), "utf8"))).find((k) => /^open TQ-\d+$/.test(k)), tid = +ask.slice(8);
    await home(); await page.type("textarea", ask); await page.keyboard.press("Enter");
    await page.waitForSelector(`a[href="#task=${tid}"]`, { timeout: 15000 }).then(() => quiet(), () => 0);
    if (await click(`a[href="#task=${tid}"]`)) { got.push({ href: `#task=${tid}`, from: "the Assistant's answer", opened: await shown(`#task=${tid}`), got: await page.evaluate(() => location.hash) }); }
    const c = ctx.chats.find((c) => c.links.some((l) => l.startsWith("#report=")));
    if (c) { const href = c.links.find((l) => l.startsWith("#report="));
      await open(c.tid); await click(`[data-tq-task-page="${c.tid}"] .tq-aui-viewport a[href="${href}"]`);
      got.push({ href, from: `task ${c.tid}'s chat`, opened: await shown(href), got: await page.evaluate(() => location.hash) }); }
    return got;
  },
  // a chat with a card, drawn in each theme: the page's brightness, and a card's words against the card
  async themes(ctx) {
    const tid = ctx.chats.find((c) => c.frames[0].boxes.some((b) => b[1] === "frame")).tid, got = {};
    for (const theme of ["light", "dark"]) {
      errors.length = 0;
      await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]); await home(); await open(tid);
      got[theme] = { errors: [...errors], ...(await page.evaluate((tid) => {
        const rgb = (c) => { const n = (c.match(/[\d.]+/g) || []).map(Number), unit = c.startsWith("color("); return n.length > 3 && n[3] === 0 ? null : n.slice(0, 3).map((v) => (unit ? v : v / 255)); };
        const lum = (c) => { const [r, g, b] = c.map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
        const behind = (e) => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c) return c; } return [1, 1, 1]; };
        const frame = document.querySelector(`[data-tq-task-page="${tid}"] .tq-turn-frame`), a = lum(rgb(getComputedStyle(frame).color)), b = lum(behind(frame));
        return { theme: document.documentElement.getAttribute("data-theme"), frames: document.querySelectorAll(`[data-tq-task-page="${tid}"] .tq-turn-frame`).length,
          page: lum(behind(document.body)), contrast: (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) }; }, tid)) };
    }
    await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "light" }]);
    return got;
  },
};

let failed = 0;
try {
  const shared = { pressed: new Set(), played: {} };
  for (const [w, hgt] of WIDTHS) {
    await page.setViewport({ width: w, height: hgt, deviceScaleFactor: 1 });
    const ctx = { ...shared }, data = {}; all.length = 0;
    for (const [name, scene] of Object.entries(SCENES)) {
      try { data[name] = await scene(ctx); } catch (e) { data[name] = { error: String(e.message || e).split("\n")[0] }; }
      page.removeAllListeners("request"); page.on("request", page.fixtureRequestGuard);
    }
    data.all = [...all];
    for (const r of RULES.filter((r) => !args.length || args.includes(r.id))) {
      const d = data[r.scene];
      let why; try { why = d === null ? null : d?.error ? [`the scene did not play: ${d.error}`] : r.check(d); } catch (e) { why = [`the check could not read its scene: ${e.message}`]; }
      results.push({ id: r.id, rule: r.rule, width: w, pass: why === null ? null : !why.length, why: why || [] });
      if (why?.length) failed += 1;
      console.log(`${why === null ? "  -   " : why.length ? "FAIL  " : "pass  "}${String(w).padEnd(6)}${r.id.padEnd(16)}${r.rule}${(why || []).map((x) => `\n        ${x}`).join("")}`);
    }
    if (process.env.RULE_CHECKS_DEBUG) await writeFile(`${process.env.RULE_CHECKS_DEBUG}-${w}.json`, JSON.stringify(data));
  }
} finally {
  if (out) await writeFile(out, JSON.stringify(results, null, 1));
  await h.close();
}
console.log(failed ? `\n${failed} rule check(s) failed` : "\nevery rule holds");
process.exit(failed ? 1 : 0);
