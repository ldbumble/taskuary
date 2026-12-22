// THE WORKING SIGN AFTER HIS PRESS (not a test: nothing here runs in CI). node browser/press-sign.mjs <out folder>
// The owner, 2026-12-22, on a slow AI: "Once you hit button show the same thinking". A card waits at the foot of a working turn, is pressed on the
// page, and the agent is silent for a while: no sign while it waits, the sign from the press on, nothing moved by it, gone with the turn's end.
import path from "node:path";
import { mkdir } from "node:fs/promises";
import { startHarness } from "./harness.mjs";

const OUT = process.argv[2] || path.resolve("press-sign-out"), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
let bad = 0; const ok = (what, yes, more = "") => { if (!yes) bad += 1; console.log(`${yes ? "ok" : "!!"} ${what} ${more}`); };
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  await mkdir(OUT, { recursive: true });
  for (const [w, ht] of (process.env.SIZES || "1440x900,390x844").split(",").map((x) => x.split("x").map(Number))) {
    const { taskId } = await api("/api/fixture/chat-step", { start: `Post the update ${w}` }), op = (o, more = {}) => api("/api/fixture/chat-step", { taskId, op: o, ...more });
    await op("say", { text: "Which one should it name?" }); await op("ask", { held: true });
    const page = await h.newPage(); await page.setViewport({ width: w, height: ht });
    await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("[data-tq-review-card]", { visible: true, timeout: 60000 }); await sleep(2500);
    const look = () => page.evaluate(() => { const s = document.querySelector("[data-tq-dots-host] > .tq-aui-thinking"), v = s?.closest(".tq-aui-viewport"), c = document.querySelector("[data-tq-review-card]")?.getBoundingClientRect();
      const r = s?.getBoundingClientRect(), b = v?.getBoundingClientRect();
      return { sign: !!r && r.height > 0 && r.top >= b.top && r.bottom <= b.bottom + 1, top: Math.round(c?.top ?? -1), h: Math.round(c?.height ?? -1) }; });
    ok(`${w}: no sign while the card waits`, !(await look()).sign); await page.screenshot({ path: path.join(OUT, `${w}-1-waits.png`) });
    // ...a card taller than the view: he scrolls to its foot, where its buttons are, as he would to press them
    const tall = await page.evaluate(() => { const c = document.querySelector("[data-tq-review-card]"), v = c.closest(".tq-aui-viewport"); if (c.offsetHeight <= v.clientHeight) return false;
      v.dispatchEvent(new WheelEvent("wheel", { deltaY: 40, bubbles: true })); v.scrollTop += c.getBoundingClientRect().bottom + 8 - v.getBoundingClientRect().bottom; return true; }); await sleep(300);
    const pressed = await page.evaluate(() => { const c = document.querySelector("[data-tq-review-card]"), b = [...c.querySelectorAll("button, [role=radio], [role=button], label")]; const hit = (re) => { const x = b.find((e) => re.test(e.innerText || "") && !e.disabled); x?.click(); return x?.innerText; }; return hit(/The first/); });
    await sleep(120);
    const sent = await page.evaluate(() => { const b = [...document.querySelectorAll("[data-tq-review-card] button")].find((e) => /^(send|answer|submit|done|continue)/i.test((e.innerText || "").trim()) && !e.disabled); b?.click(); return b?.innerText || "the choice itself"; });
    const t0 = Date.now(); let at = 0; const seen = [];
    while (Date.now() - t0 < 6000) { const s = await look(); if (s.sign && !at) at = Date.now() - t0; seen.push(s); await sleep(60); }
    const on = seen.findIndex((s) => s.sign), gone = on >= 0 && seen.slice(on).some((s) => !s.sign), tops = [...new Set(seen.slice(Math.max(on, 0)).map((s) => s.top))];
    ok(`${w}: the sign shows after the press`, on >= 0, `(${pressed} / ${sent}) after ${at} ms`); ok(`${w}: it stays while the agent is silent`, on >= 0 && !gone); ok(`${w}: the card does not move under it`, tops.length <= 1, `${tops.join(",")}${tall ? " (taller than the view)" : ""}`);
    await page.screenshot({ path: path.join(OUT, `${w}-2-pressed.png`) });
    if (on < 0) console.log(await page.evaluate(() => JSON.stringify({ hosts: [...document.querySelectorAll("[data-tq-dots-host]")].map((e) => [Math.round(e.getBoundingClientRect().top), Math.round(e.getBoundingClientRect().width), e.innerHTML.length]),
      act: [...document.querySelectorAll("[data-tq-review-card]")].map((e) => e.getAttribute("data-tq-act-state")), turn: [...document.querySelectorAll("[data-tq-turn]")].map((e) => e.getAttribute("data-tq-turn")), think: document.querySelectorAll(".tq-aui-thinking").length })));
    await op("end"); await sleep(2500); ok(`${w}: gone when the turn ends`, !(await look()).sign); await page.close();
  }
} finally { await h.close(); }
console.log(bad ? `${bad} found` : "all ok"); process.exit(bad ? 1 : 0);
