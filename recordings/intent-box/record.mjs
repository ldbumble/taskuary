// The intent-box walk, recorded for the owner (demo world only). Run from website/ against `taskuary --demo --port 8742`:
//   node ../recordings/intent-box/record.mjs <base> <token> <out>
// One recording (recorder.mjs, Chrome's screencast) over three scenes, 1 s between them; a PNG at each key moment.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
const require = createRequire(path.resolve("package.json"));
const puppeteer = require("puppeteer-core");
const { record } = await import(path.resolve("browser/recorder.mjs"));

const [BASE = "http://127.0.0.1:8742", TOKEN = "", OUT = path.resolve("intent-rec")] = process.argv.slice(2);
const EXE = "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome";
const KEY = 120, sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const browser = await puppeteer.launch({ executablePath: EXE, headless: true, args: ["--no-sandbox"] });
const log = [], shots = [];
const step = async (name, more = {}) => { log.push({ t: rec ? rec.mark() : 0, name, ...more }); console.log((rec ? rec.mark() : 0), name, JSON.stringify(more)); };
let rec, page;
const shot = async (n, name) => { const f = path.join(OUT, `${n}-${name}.png`); await page.screenshot({ path: f }); shots.push(f); await step(`shot ${n}-${name}`); };
const chips = () => page.$$eval("[data-tq-suggest-chip]", (xs) => xs.map((x) => x.textContent));
const val = (sel) => page.$eval(sel, (e) => e.value ?? e.textContent);
const boxAt = (sel) => page.$eval(sel, (e) => { const r = (e.closest("[data-tq-one-box]") || e).getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height)]; });
try {
  page = await browser.newPage();
  page.on("pageerror", (e) => log.push({ pageerror: e.message }));
  await page.setViewport({ width: 1280, height: 800 });
  await page.evaluateOnNewDocument((t) => { if (t) localStorage.setItem("taskuary_token", t); }, TOKEN);
  await page.goto(`${BASE}/`, { waitUntil: "networkidle2", timeout: 90000 });
  await sleep(2000);
  rec = await record(page, path.join(OUT, "rec"), { fps: 30 });
  // ...every paint's chips, kept where they change: [ms since the recording began, how many, their words, the row's top, New's card bottom,
  // the engine picker's top in Settings]
  await page.evaluate((t0) => { const base = performance.now() - t0; window.__chips = []; let last = "";
    const tick = () => { const xs = [...document.querySelectorAll("[data-tq-suggest-chip]")], row = document.querySelector("[data-tq-suggest]"), card = document.querySelector("[data-tq-new]");
      const k = JSON.stringify([xs.length, xs.map((x) => x.textContent).join("|"), row ? Math.round(row.getBoundingClientRect().top) : null, card ? Math.round(card.getBoundingClientRect().bottom) : null, Math.round(document.querySelector("[data-tq-knob~=suggest_engine]")?.getBoundingClientRect().top ?? -1)]);
      if (k !== last) { window.__chips.push([Math.round(performance.now() - base), ...JSON.parse(k)]); last = k; } requestAnimationFrame(tick); };
    requestAnimationFrame(tick); }, rec.mark());
  // (a) NEW's box
  const box = "[data-tq-new-agent-box] textarea";
  await page.click("[data-tq-nav=new]"); await page.waitForSelector(box, { visible: true, timeout: 15000 }); await sleep(1000);
  const b0 = await boxAt(box);
  await page.click(box); await page.keyboard.type("reply to Erin", { delay: KEY }); await sleep(700);
  await step("a typed", { chips: await chips(), b0, now: await boxAt(box) });
  await shot(1, "new-box-chips");
  await sleep(500);
  await page.keyboard.press("Tab"); await sleep(400);
  await step("a Tab", { box: await val(box) });
  await shot(2, "tab-took-first");
  await sleep(900);
  await step("a chips after Tab", { chips: await chips() });
  const second = await page.$("[data-tq-suggest-chip='1']");
  if (second) { const bb = await second.boundingBox(); await page.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2, { steps: 12 }); await sleep(300); await second.click(); }
  await sleep(500);
  await step("a clicked second", { box: await val(box), had: !!second });
  await sleep(900);
  await page.keyboard.press("Escape"); await sleep(400);
  await step("a Esc", { chips: await chips(), now: await boxAt(box) });
  await shot(3, "esc-hid-chips");
  await sleep(500);
  await page.keyboard.type(" before lunch", { delay: KEY }); await sleep(250);
  const sent = new Promise((res) => page.on("request", (r) => { if (r.method() === "POST" && /\/api\/(start|tasks)(\?|$)/.test(r.url())) res(r.postData()); }));
  const before = await val(box);
  await page.keyboard.press("Enter");
  const body = await Promise.race([sent, sleep(8000).then(() => "")]);
  await step("a Enter", { box: before, sent: body });
  await sleep(2500);
  await shot(4, "enter-demo-refuses-start");
  await sleep(1000);
  // (b) a task's chat box: a task from the list, its own box at the foot
  await page.evaluate(() => { const el = [...document.querySelectorAll("*")].find((e) => e.children.length === 0 && /Half an hour on the audit list/.test(e.textContent)); el.click(); });
  const chat = "[data-tq-one-box] .tq-aui-input";
  await page.waitForSelector(chat, { visible: true, timeout: 15000 }); await sleep(1500);
  const c0 = await boxAt(chat);
  await page.click(chat); await page.keyboard.type("loop in Erin", { delay: KEY }); await sleep(700);
  await step("b typed", { chips: await chips(), c0, now: await boxAt(chat) });
  await shot(5, "task-chat-chips");
  await sleep(700);
  await page.keyboard.press("Tab"); await sleep(700);
  await step("b Tab", { box: await val(chat), chips: await chips() });
  await page.keyboard.press("Enter"); await sleep(2500);
  await step("b sent", { box: await val(chat), chips: await chips(), now: await boxAt(chat) });
  await sleep(1000);
  // (c) Settings > Assistant
  await page.evaluate(() => { location.hash = "settings=config&group=Assistant&key=suggest_on"; }); await sleep(2500);
  await step("c settings", {});
  await sleep(1200);
  const pickEngine = async (v) => {
    const sel = await page.$("[data-tq-knob~=suggest_engine] [role=combobox]");
    const bb = await sel.boundingBox(); await page.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2, { steps: 15 }); await sleep(300);
    await sel.click(); await sleep(800);
    const li = await page.$(`li[data-value=${v}]`); const lb = await li.boundingBox();
    await page.mouse.move(lb.x + lb.width / 2, lb.y + lb.height / 2, { steps: 10 }); await sleep(400); await li.click(); await sleep(1200);
  };
  const rowAt = () => page.$eval("[data-tq-knob~=suggest_engine]", (e) => { const r = e.getBoundingClientRect(), c = e.querySelector("[role=combobox]").parentElement.getBoundingClientRect();
    return { top: Math.round(r.top), h: Math.round(r.height), selectW: Math.round(c.width), next: e.nextElementSibling?.dataset.tqKnob || "" }; });
  const order = () => page.$$eval("[data-tq-knob]", (xs) => xs.map((x) => x.dataset.tqKnob).filter((k) => /suggest|intent1/.test(k)));
  await step("c before", { row: await rowAt(), order: await order() });
  await pickEngine("intent1");
  await step("c after intent1", { row: await rowAt(), order: await order() });
  await step("c picked intent1", { shown: await page.$eval("[data-tq-knob~=suggest_engine] [role=combobox]", (e) => e.textContent) });
  await page.$eval("[data-tq-knob~=intent1_key]", (e) => e.scrollIntoView({ behavior: "smooth", block: "center" })); await sleep(1500);
  await shot(6, "settings-intent1-key");
  await sleep(1200);
  await page.$eval("[data-tq-knob~=suggest_engine]", (e) => e.scrollIntoView({ behavior: "smooth", block: "center" })); await sleep(1500);
  await pickEngine("own");
  await step("c after own", { row: await rowAt(), order: await order() });
  await step("c back to own", { shown: await page.$eval("[data-tq-knob~=suggest_engine] [role=combobox]", (e) => e.textContent) });
  await sleep(1500);
  await rec.stop({ sheet: 12 });
} catch (e) { log.push({ error: String(e?.stack || e) }); console.error(e); try { await rec?.stop(); } catch {} }
finally { try { log.push({ chips: await page.evaluate(() => window.__chips) }); } catch {} await writeFile(path.join(OUT, "log.json"), JSON.stringify(log, null, 2)); await browser.close(); }
