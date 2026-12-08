/* HIS REAL SCREEN, MEASURED (the owner, 2026-12-07: "can we build testing regiment that will actually capture agents saying weird things, displaying
   images/emails with white space or with weird scroll bars. run it on my actual messages"). Walks on invented tasks scored 97% while his own
   tasks were still broken: this opens HIS tasks - a frozen copy of his home (tools/frozen_copy.py; the app shut by taskuary/frozen.py, nothing
   polls, runs or leaves the computer) - at each width, as the page draws them, and writes what is drawn badly:
     probes/fit.js   a scrollbar inside the chat, words cut off, a picture in empty bands, a thing out past its card
     gaps.mjs        a box whose content ends far above its bottom (the recorder's own measure)
     frames          an email or page drawn in a frame: its blank tail, or a frame that scrolls inside the chat
     reload          a card whose size differs after the page is loaded again
     blank-chat      a chat the store holds items for, drawn empty
     console         what the page threw or logged as an error
   and the sampler's frames (probes/sampler.js) for the screen rules' table (evals/screenrules.py), judged by tools/real_audit.py.
     node browser/real-audit.mjs --home <frozen copy> --tasks tasks.json --out <dir> [--reports reports.json] [--widths 1400,1000]
   Nothing here is about one task: it is the shape of a page, on whatever data is in the copy. Its output stays in --out, never in git. */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { gaps } from "./gaps.mjs";

process.env.TASKUARY_SHOW_SCROLLBARS = "1";          // the scrollbars drawn as his window draws them, for the shots that judge them
const { startHarness } = await import("./harness.mjs");
const here = path.dirname(fileURLToPath(import.meta.url)), probe = (name, arg) => readFileSync(path.join(here, "probes", `${name}.js`), "utf8") + `(${JSON.stringify(arg ?? {})})`;
const args = process.argv.slice(2), opt = (k, d = "") => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const home = opt("--home"), out = path.resolve(opt("--out", "real-audit")), shots = path.join(out, "shots");
if (!home) throw new Error("--home <a frozen copy of a home> is required (tools/frozen_copy.py)");
const tasks = JSON.parse(await readFile(opt("--tasks"), "utf8")), reports = opt("--reports") ? JSON.parse(await readFile(opt("--reports"), "utf8")) : [];
const WIDTHS = opt("--widths", "1400,1000").split(",").map((w) => [+w, +w >= 1200 ? 900 : 800]), SHOTS = +opt("--shots", "4");
await mkdir(shots, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const h = await startHarness({ frozen: path.resolve(home) }), page = await h.newPage();
if (!h.log().includes("frozen: started")) throw new Error(`the app did not start frozen - stopped before opening anything\n${h.log().slice(-2000)}`);
await page.evaluateOnNewDocument(probe("sampler").replace(/\(\{\}\)$/, ""));
const api = (p) => fetch(`${h.fixtureApi}${p}`, { headers: { "X-Taskuary-Token": h.token } }).then((r) => (r.ok ? r.json() : null)).catch(() => null);

const found = [], refused = [], pages = [], at = { where: "home", width: 0 };
const add = (f) => found.push({ ...at, ...f });
page.on("console", (m) => { if (m.type() === "error" && !/403|frozen|blockedbyclient|ERR_BLOCKED/i.test(m.text())) add({ kind: "console", said: m.text().slice(0, 300) }); });
page.on("pageerror", (e) => add({ kind: "console", said: `threw: ${String(e.message || e).slice(0, 300)}` }));
page.on("response", async (r) => { if (r.status() === 403 && r.url().includes("/api/")) refused.push({ ...at, method: r.request().method(), path: new URL(r.url()).pathname }); });

// ...until the page has painted nothing new for `ms` - at most `cap`: a chat with a clock or a spinner in it never goes quiet
const quiet = async (ms = 600, cap = 4000) => { for (let n = -1, t = Date.now(), t0 = t; Date.now() - t0 < cap; await sleep(100)) {
  const now = await page.evaluate(() => window.__tqChanged || 0).catch(() => 0); if (now !== n) { n = now; t = Date.now(); } else if (Date.now() - t >= ms) return; } };
const load = async () => { await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector("[data-tq-tid], [data-tq-task-page], textarea", { timeout: 60000 }).catch(() => {}); await quiet(1000); };
const CHAT = (tid) => `[data-tq-task-page="${tid}"] .tq-aui-viewport [data-tq-item]`;
const open = async (tid) => { await page.evaluate((t) => { location.hash = `#task=${t}`; }, tid);
  try { await page.waitForSelector(CHAT(tid), { timeout: 8000 }); } catch { await sleep(3000); }
  await quiet(); return !!(await page.$(CHAT(tid))); };
// ...every card of the task as it is drawn: its key and box (top-level cards only, as the sampler keys them)
const cards = (tid) => page.evaluate((tid) => { const p = document.querySelector(`[data-tq-task-page="${tid}"]`); let i = 0;
  return p ? [...p.querySelectorAll("[data-tq-act-state]")].filter((c) => !c.parentElement.closest("[data-tq-act-state]")).map((c) => { const b = c.getBoundingClientRect(); i++;
    return { k: c.getAttribute("data-tq-review-card") || c.getAttribute("data-tq-passed") || `#${i}`, w: Math.round(b.width), h: Math.round(b.height) }; }).filter((c) => c.w) : []; }, tid);
const differ = (bs, as) => bs.flatMap((b) => { const a = as.find((x) => x.k === b.k); return a && (Math.abs(a.w - b.w) > 2 || Math.abs(a.h - b.h) > 2) ? [[b, a]] : []; });
let nshot = 0;
const shoot = async (sel, label) => { const e = await page.$(sel); if (!e) return "";
  const file = `${String(++nshot).padStart(4, "0")}-${label.replace(/[^\w-]+/g, "_").slice(0, 40)}.png`;
  // ...cut from the window as it stands: an element's own screenshot grows the window to the page's height for an instant, and what the page
  // lays out again at that size (a reply box's height) was then measured as if it were his screen
  try { await e.evaluate((x) => x.scrollIntoView({ block: "center" })); await sleep(150);
    const b = await e.boundingBox(), v = page.viewport(); if (!b) return "";
    const x = Math.max(0, b.x), y = Math.max(0, b.y), clip = { x, y, width: Math.min(v.width, b.x + b.width) - x, height: Math.min(v.height, b.y + b.height) - y };
    if (clip.width < 2 || clip.height < 2) return "";
    await page.screenshot({ path: path.join(shots, file), clip, captureBeyondViewport: false }); return file; } catch { return ""; } };

// an email or a page drawn in a frame inside the chat: how far its words reach against its box, and whether it scrolls inside the chat
async function frames(scope) {
  const got = [];
  for (const f of page.frames()) {
    if (f === page.mainFrame()) continue;
    const el = await f.frameElement().catch(() => null); if (!el) continue;
    const ok = await el.evaluate((e, s) => !!e.closest(s) && e.getBoundingClientRect().height > 1, scope).catch(() => false); if (!ok) continue;
    const box = await el.boundingBox(), m = await f.evaluate(() => {
      const d = document.documentElement, b = document.body; if (!b || document.contentType !== "text/html") return null;     // a PDF's viewer is no page of words
      const w = document.createTreeWalker(b, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT); let bottom = 0;
      for (let n = w.nextNode(); n; n = w.nextNode()) {
        if (n.nodeType === 3) { if (!n.textContent.trim()) continue; const r = document.createRange(); r.selectNodeContents(n); for (const x of r.getClientRects()) bottom = Math.max(bottom, x.bottom + scrollY); }
        else if (n.matches("img, svg, canvas, video, table, hr, input, button")) { const r = n.getBoundingClientRect(); if (r.height > 1) bottom = Math.max(bottom, r.bottom + scrollY); }
      }
      const cs = (e) => getComputedStyle(e).overflowY;
      return { sh: d.scrollHeight, ih: innerHeight, bottom: Math.round(bottom), scrolls: d.scrollHeight > innerHeight + 2 && cs(d) !== "hidden" && cs(b) !== "hidden" };
    }).catch(() => null);
    if (!m || !box) continue;
    const mark = await el.evaluate((e) => { e.setAttribute("data-audit-frame", "1"); return `${e.tagName.toLowerCase()}.${e.className}`; });
    const sel = "[data-audit-frame]", item = await el.evaluate((e) => e.closest("[data-tq-item]")?.getAttribute("data-tq-item") || "");
    if (m.scrolls) got.push({ kind: "inner-scroll", el: mark, item, said: `a frame scrolls inside the chat: ${m.sh} px of page in a ${m.ih} px frame`, shot: await shoot(sel, "frame-scroll") });
    else if (!m.bottom && box.height > 60) got.push({ kind: "frame-blank", el: mark, item, said: `a ${Math.round(box.height)} px frame with nothing drawn in it`, shot: await shoot(sel, "frame-empty") });
    else if (box.height - m.bottom > 120) got.push({ kind: "frame-blank", el: mark, item, said: `its words end at ${m.bottom} px of a ${Math.round(box.height)} px frame: ${Math.round(box.height - m.bottom)} px blank below`, shot: await shoot(sel, "frame-blank") });
    await el.evaluate((e) => e.removeAttribute("data-audit-frame"));
  }
  return got;
}

// one screen, measured: the fit probe, the recorder's empty-space measure, its frames - each finding with a shot (the first SHOTS of a screen)
async function measure(scope, label) {
  const fit = await page.evaluate(probe("fit", { root: scope })).catch((e) => [{ kind: "audit-error", said: e.message.slice(0, 200) }]);
  let n = 0;
  for (const f of fit) { if (f.flag && n++ < SHOTS) f.shot = await shoot(`[data-audit-flag="${f.flag}"]`, `${label}-${f.kind}`); add(f); }
  for (const g of await gaps(page)) if (g.height) add({ kind: "blank-space", el: g.box, said: `${g.gap} px empty at the bottom of a ${g.height} px box` });
  for (const f of await frames(scope)) add(f);
}

const runs = [];
try {
  for (const [w, hgt] of WIDTHS) {
    await page.setViewport({ width: w, height: hgt, deviceScaleFactor: 1 });
    Object.assign(at, { where: "home", width: w, task: null });
    await load(); await page.evaluate(() => { (window.__tqFrames || []).splice(0); });
    await measure("body", `w${w}-home`);
    for (const r of reports) {
      Object.assign(at, { where: `report ${r}`, task: null });
      await page.evaluate((r) => { location.hash = `#report=${r}`; }, r); await sleep(1500); await quiet();
      await measure("body", `w${w}-report`);
    }
    const frames_ = [];
    for (const t of tasks) {
      const tid = t.id ?? t, t0 = Date.now(); Object.assign(at, { where: "task", task: tid });
      const lap = {}, mark = (k) => { lap[k] = Date.now() - t0; };
      const drawn = await open(tid); mark("open");
      if (!drawn) {
        // ...what stands instead: another task's page (the link led elsewhere - a task folded into another), or words drawn without an item mark
        const shown = await page.evaluate(() => { const p = document.querySelector("[data-tq-task-page]"), v = p && p.querySelector(".tq-aui-viewport");
          return { tid: p ? p.getAttribute("data-tq-task-page") : "", chat: !!v, words: v ? v.innerText.trim().length : 0 }; });
        // ...a to-do no agent or chat has touched - what came in and his own presses on it, "You marked it done" - opens on what came in (the
        // owner, 2026-11-08 and 2026-11-22: taskLayout.soloTodo); only one with a turn, a line of his, a card or a note is owed its chat
        const c = await api(`/api/tasks/${tid}/conversation`), n = (c?.items || []).length, chat = (c?.items || []).filter((x) => !["arrival", "press"].includes(x.kind)).length;
        if (shown.tid && shown.tid !== String(tid)) add({ kind: "opened-other", said: `#task=${tid} opened task ${shown.tid}` });
        else if (!shown.chat && chat) add({ kind: "not-a-chat", said: `its transcript holds ${chat} item(s) of a chat; it opened in a view with no chat`, shot: await shoot("[data-tq-task-page], main", "not-a-chat") });
        else if (!shown.words && (shown.chat && n || c === null)) add({ kind: "blank-chat", said: c === null ? "its chat could not be read" : `the store holds ${n} item(s); nothing drawn after 11 s`, shot: await shoot("[data-tq-task-page], main", "blank") });
        continue; }
      await measure(`[data-tq-task-page="${tid}"] .tq-aui-viewport`, `w${w}-t${tid}`); mark("measure");
      // ...and the screen as he would see it opened, for the report beside its findings
      const view = `view-w${w}-t${tid}.png`; await page.screenshot({ path: path.join(shots, view), captureBeyondViewport: false }).catch(() => {}); pages.push({ task: tid, width: w, shot: view, ms: 0 }); mark("shot");
      // ...the same task after the page is loaded again: every card at the size it had
      if (w === WIDTHS[0][0]) {
        const before = await cards(tid); await load(); await open(tid);
        // ...a size that differs once is read again after a beat: only a card that stays changed is a finding, never one still drawing
        let moved = differ(before, await cards(tid)); if (moved.length) { await sleep(2000); moved = differ(before, await cards(tid)); }
        for (const [b, a] of moved) add({ kind: "reload-resize", el: `card ${b.k}`, said: `${b.w}x${b.h} before the reload, ${a.w}x${a.h} after`,
          shot: await shoot(`[data-tq-task-page="${tid}"] [data-tq-review-card="${b.k}"]`, `w${w}-t${tid}-reload`) });
      }
      pages.at(-1).ms = Date.now() - t0; pages.at(-1).lap = lap; process.stdout.write(`${w} ${tid} ${pages.at(-1).ms} ms ${JSON.stringify(lap)}\n`);
      frames_.push(...(await page.evaluate(() => (window.__tqFrames || []).splice(0))));
    }
    runs.push({ width: w, frames: frames_ });
  }
} finally {
  const log = h.log();
  await writeFile(path.join(out, "screen.json"), JSON.stringify({ tasks: tasks.length, widths: WIDTHS.map((w) => w[0]), findings: found, refused, pages, escapes: page.fixtureEscapes.length, runs }));
  await writeFile(path.join(out, "server.log"), log);
  await h.close();
}
console.log(`real-audit: ${found.length} finding(s) on ${tasks.length} task(s) at ${WIDTHS.map((w) => w[0]).join(", ")} px -> ${out}`);
