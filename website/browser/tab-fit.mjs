// A CARD WITH TABS IS AS TALL AS THE TAB IT SHOWS, AND WHAT HE USED STAYS PUT - EVERY CASE, DRAWN AND MEASURED (not in CI). node browser/tab-fit.mjs <out folder>
// The owner, 2026-12-22: "i hate extra space"; "yes but test that is good in all cases". Real cards in the real chat, each move sampled every frame:
//  - no room under the shown tab, before, during and after;
//  - the row he used (his press's row as the card moves on, the tab row as he picks one) in one place, in every frame - or, where the view has nowhere
//    to scroll, at its end; or, where the tab is taller than the view, the card's top at the view's;
//  - no size change but at a tab's change; a second click as the next one comes in posts nothing; his edit is kept.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("tab-fit-out"), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const LINE = "The ledger export now rounds each line before it adds them up.", words = (n) => Array.from({ length: n }, (_, i) => `${i + 1}. ${LINE}`).join("\n\n");
const S = LINE, T = words(7), XT = words(36);
const SIZES = process.env.TIMES ? Array.from({ length: +process.env.TIMES }, () => [1440, 1000]) : [[1440, 1000], [1024, 700], [390, 844]], NETS = ["linkedin", "reddit", "bluesky"];
const mail = (text) => ({ Kind: "slot", Reason: "the letter you asked for", DraftText: text, Deliver: { channel: "email", to: ["gail@northwind.example"], subject: "Ledger export" } });
const post = (net, text) => ({ Kind: "action", Reason: "the post you asked for", DraftText: { action: "run_tool", type: `${net}_post`, text, why: "he asked",
  ...(net === "reddit" ? { title: "Ledger export", subreddit: "accounting" } : {}) } });
// name, the three texts, chat above it short or long, what he does
const CASES = [
  ["press short to tall", [S, T, S], "long", ["post"]], ["press tall to short", [T, S, S], "long", ["post"]],
  ["press short to taller than the view", [S, XT, S], "long", ["post"]], ["press at the foot of a very tall one", [XT, S, S], "long", ["post"]],
  ["nothing above to scroll", [T, S, S], "short", ["post"]], ["dismiss, tall to short", [T, S, S], "long", ["dismiss"]],
  ["a post that fails", [T, S, S], "long", ["post"], { refuses: "linkedin_post" }],
  ["pick tabs, there and back", [S, T, S], "long", ["tab:1", "tab:0", "tab:2", "tab:1"]], ["pick from the row over a very tall one", [XT, S, T], "long", ["foot", "tab:1", "tab:0", "tab:2"]],
  ["letters and a post", [{ mail: T }, S, { mail: S }], "long", ["tab:1", "tab:2", "tab:0"]], ["a post, a letter next", [S, { mail: T }, S], "long", ["post"]],
  ["arrow keys", [T, S, T], "long", ["key", "key", "key"]], ["all three posted", [S, T, S], "long", ["post", "post", "post"]],
  ["he scrolls away as it moves on", [T, S, S], "long", ["away"]], ["a second click as the next comes in", [T, S, S], "long", ["double"]], ["his edit is kept", [S, T, S], "long", ["edit", "tab:1", "tab:0"]],
];
let nth = 0, this_ = { x: 0, y: 0 };
const h = await startHarness({ fresh: true }), said = [], bad = [];
for (const l of [said, bad]) { const add = l.push.bind(l); l.push = (x) => { console.log(`${l === bad ? "!! " : ""}${x}`); return add(x); }; }
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: body && JSON.stringify(body) }).then((r) => r.json());
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true }); await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), only = process.env.ONLY && new RegExp(process.env.ONLY); page.on("pageerror", (e) => /localStorage/.test(e.message) || bad.push(`page error: ${e.message}`));
  for (const [w, hh] of SIZES) {
    await page.setViewport({ width: w, height: hh });
    for (const [i, [name, texts, above, acts, more = {}]] of CASES.entries()) {
      const at = `${w}px, ${name}`; if (only && !only.test(at)) continue;
      nth += 1;
      const { taskId } = await api("/api/fixture/review-rows", { title: `Tabs ${i}`, connect: NETS, ask: "Post it on all three.", answer: above === "long" ? words(14) : "Three posts are below.",
        rows: texts.map((t, k) => ({ ...(t.mail ? mail(t.mail) : post(NETS[k], t)), Batch: `b${w}-${i}-${nth}`, Form: "tabs" })), ...more });
      await api(`/api/tasks/${taskId}/trust`, {});
      await page.goto("about:blank"); await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
      try { await page.waitForSelector("[data-tq-card-line] .tq-tk-bar", { visible: true, timeout: 15000 }); } catch { await page.screenshot({ path: path.join(OUT, `none-${w}-${i}.png`) }).catch(() => {}); throw new Error(`${at}: no card drawn`); }
      await sleep(900);
      const rec = i < 4 || acts[0] === "tab:1" ? await record(page, path.join(OUT, `${w}-${i}`), { secs: 30, mb: 30 }) : null;
      await page.evaluate(() => {
        const box = (e) => e?.getBoundingClientRect(), l = () => document.querySelector("[data-tq-card-line]");
        const view = (() => { for (let p = l().parentElement; p; p = p.parentElement) if (/auto|scroll/.test(getComputedStyle(p).overflowY)) return p; })();
        window.__v = view; window.__s = []; const run = window.__run = Symbol();
        const tick = () => { if (window.__run !== run) return; const c = l(), p = c.querySelector("[data-tq-line-pane]:not([inert])"), v = box(view);
          window.__s.push({ at: c.getAttribute("data-tq-line-at"), bar: box(p.querySelector(".tq-tk-bar")).top, row: box(c.querySelector("[data-tq-line-head]")).top, card: box(c).top, h: box(c).height,
            gap: box(c).bottom - box(p.firstElementChild).bottom, view: v.top, foot: v.bottom, y: view.scrollTop, end: view.scrollHeight - view.clientHeight }); requestAnimationFrame(tick); };
        requestAnimationFrame(tick); });
      const pane = "[data-tq-line-pane]:not([inert])", button = (re) => page.evaluateHandle((p, s) => [...document.querySelectorAll(`${p} button`)].find((b) => new RegExp(s).test(b.innerText.trim()) && !b.disabled) || null, pane, re);
      const press = async (re) => { const b = (await button(re)).asElement(); if (!b) { bad.push(`${at}: no button ${re}`); return null; } await b.scrollIntoView(); await sleep(250); const q = await b.boundingBox(); this_ = { x: q.x + q.width / 2, y: q.y + q.height / 2 }; await b.click(); return b.boundingBox(); };
      const shown = () => page.$eval("[data-tq-card-line]", (e) => e.getAttribute("data-tq-line-at"));
      const moved = async (from) => { for (let t = 0; t < 80 && await shown() === from; t += 1) await sleep(50); };
      for (const [k, act] of acts.entries()) {
        const last = act === "post" && k === 2;       // ...the last one settled stays shown
        const from = await shown(), n = await page.evaluate(() => window.__s.length), kept = /^(tab|key)/.test(act) ? "row" : "bar", moves = !/^(foot|edit)/.test(act);
        if (act === "foot") await page.evaluate(() => { const b = document.querySelector("[data-tq-line-pane]:not([inert]) .tq-tk-bar"); b.scrollIntoView({ block: "end" }); });
        else if (act === "edit") { await page.click(`${pane} [data-tq-draft-box] textarea, ${pane} textarea`); await page.keyboard.press("End"); await page.keyboard.type(" Mine."); }
        else if (act.startsWith("tab:")) await (await page.$$("[data-tq-line-tab]"))[+act.slice(4)].click();
        else if (act === "key") { await page.focus('[data-tq-line-tab][aria-selected="true"]'); await page.keyboard.press("ArrowRight"); }
        else {
          const was = await press(act === "dismiss" ? "^Dismiss" : "^Post");
          if (act === "away") { await sleep(300); await page.evaluate(() => window.__v.dispatchEvent(new WheelEvent("wheel", { deltaY: -900, bubbles: true }))); await page.evaluate(() => { window.__v.scrollTop = 0; }); }
          await moved(from);
          if (act === "double" && was) { await page.mouse.click(was.x + was.width / 2, was.y + was.height / 2); await sleep(120); await page.mouse.click(was.x + was.width / 2, was.y + was.height / 2); }
        }
        await sleep(moves ? 1400 : 400);
        const s = (await page.evaluate((k) => window.__s.slice(Math.max(0, k - 1)), n)), c = s.findIndex((x) => x.at !== from), no = (why) => bad.push(`${at}, ${act}: ${why}`);
        const gap = Math.max(...s.map((x) => x.gap)); if (gap > 2) no(`${Math.round(gap)}px of room under the tab shown`);
        if (!moves) continue;
        if (last) { if (c >= 0) no("it left the last one posted"); else said.push(`${at}, ${act}: the last one stays shown`); continue; }
        if (c < 1) { no(`the tab never changed (${c}) - ${await page.$eval(`${pane} .tq-tk-bar`, (e) => e.innerText.replace(/\s+/g, " "))} | under the press: ${await page.evaluate((x, y) => document.elementFromPoint(x, y)?.outerHTML.slice(0, 160), this_.x, this_.y)}`); await page.screenshot({ path: path.join(OUT, `lost-${w}-${i}-${k}.png`) }); continue; }
        const b = s[c - 1], after = s.slice(c), e = after.at(-1), near = (x, y) => Math.abs(x - y) <= 2;
        if (act !== "away" && Math.max(...after.map((x) => x.h)) - Math.min(...after.map((x) => x.h)) > 2) no("its size went on changing after the tab came in");
        if (act !== "away" && Math.max(...after.map((x) => x[kept])) - Math.min(...after.map((x) => x[kept])) > 2) no(`its ${kept} moved again after the tab came in: ${[...new Set(after.map((x) => Math.round(x[kept])))].join("/")}`);
        const how = act === "away" ? (near(e.y, b.y) ? "his place kept" : "") : near(e[kept], b[kept]) ? "held" : near(e.card, e.view) ? "from its top" : near(e.y, 0) || near(e.y, e.end) ? "nowhere to scroll" : "";
        said.push(`${at}, ${act}: ${how || "MOVED"} (${kept} ${Math.round(b[kept])} -> ${Math.round(e[kept])}, card ${Math.round(b.h)} -> ${Math.round(e.h)}px, scroll ${Math.round(e.y)}/${Math.round(e.end)})`);
        if (!how) no(`its ${kept} went ${Math.round(b[kept])} -> ${Math.round(e[kept])}`);
        if (act === "double") { const st = await page.$$eval("[data-tq-line-tab]", (t) => t.map((x) => x.getAttribute("data-tq-tab-state"))); if (st.join() !== "done,waiting,waiting") no(`the second click pressed the next: ${st}`); }
      }
      if (acts.includes("edit") && !(await page.$eval(pane, (p) => [...p.querySelectorAll("textarea")].map((t) => t.value).join() + p.innerText)).includes("Mine.")) bad.push(`${at}: his edit is gone`);
      await page.screenshot({ path: path.join(OUT, `${w}-${i}.png`) }); await rec?.stop({ sheet: 12 });
    }
  }
} catch (e) { bad.push(`stopped: ${e.stack}`); } finally {
  console.log(`${said.length} moves, ${bad.length} found`); const out = [...said, "", bad.length ? `FOUND ${bad.length}:` : "nothing found", ...bad].join("\n"); await mkdir(OUT, { recursive: true }); await writeFile(path.join(OUT, "README.txt"), out + "\n"); await Promise.race([h.close(), sleep(20000)]); process.exit(bad.length ? 1 : 0);
}
