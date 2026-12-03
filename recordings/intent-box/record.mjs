// The intent-box walk, recorded for the owner (demo world only): things picked inline as tokens. Run from website/ against `taskuary --demo
// --port 8742` (with a stand-in ranker - NOTES.md):
//   node ../recordings/intent-box/record.mjs <base> <token> <out>
// One recording (recorder.mjs, Chrome's screencast) over three scenes; a PNG at each key moment; every paint sampled into log.json.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
const require = createRequire(path.resolve("package.json"));
const puppeteer = require("puppeteer-core");
const { record } = await import(path.resolve("browser/recorder.mjs"));

const [BASE = "http://127.0.0.1:8742", TOKEN = "", OUT = path.resolve("intent-rec")] = process.argv.slice(2);
const EXE = "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome";
const KEY = 130, sleep = (ms) => new Promise((r) => setTimeout(r, ms));
await mkdir(OUT, { recursive: true });
const browser = await puppeteer.launch({ executablePath: EXE, headless: true, args: ["--no-sandbox"] });
const log = [], shots = [];
let rec, page;
const step = async (name, more = {}) => { log.push({ t: rec ? rec.mark() : 0, name, ...more }); console.log((rec ? rec.mark() : 0), name, JSON.stringify(more)); };
const shot = async (n, name) => { const f = path.join(OUT, `${n}-${name}.png`); await page.screenshot({ path: f }); shots.push(f); await step(`shot ${n}-${name}`); };
const rows = () => page.$$eval("[data-tq-suggest-chip]", (xs) => xs.map((x) => `${x.dataset.tqKind}:${x.querySelector(".tq-suggest-label")?.textContent}`));
const toks = () => page.$$eval("[data-tq-token]", (xs) => xs.map((x) => x.textContent));
const val = (sel) => page.$eval(sel, (e) => e.value ?? e.textContent);
// ...and the row the mouse goes to, moved to as a hand would
const hover = async (sel) => { const el = await page.$(sel); const bb = await el.boundingBox(); await page.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2, { steps: 12 }); await sleep(250); return el; };
try {
  page = await browser.newPage();
  page.on("pageerror", (e) => log.push({ pageerror: e.message }));
  await page.setViewport({ width: 1280, height: 800 });
  await page.evaluateOnNewDocument((t) => { if (t) localStorage.setItem("taskuary_token", t); }, TOKEN);
  await page.goto(`${BASE}/`, { waitUntil: "networkidle2", timeout: 90000 });
  await sleep(2000);
  rec = await record(page, path.join(OUT, "rec"), { fps: 30 });
  // EVERY PAINT, kept where it changes: [ms, the list's rows, its top and left, the tokens, how far the token layer stands from the box
  // (it must be 0), the box's words]
  await page.evaluate((t0) => { const base = performance.now() - t0; window.__paints = []; let last = "";
    const tick = () => {
      const list = document.querySelector("[data-tq-suggest]"), xs = [...document.querySelectorAll("[data-tq-suggest-chip]")];
      const layer = document.querySelector("[data-tq-tok-layer]"), box = layer && layer.parentElement?.parentElement?.querySelector("textarea");
      const off = layer && box ? Math.round(Math.max(Math.abs(layer.getBoundingClientRect().top - box.getBoundingClientRect().top), Math.abs(layer.getBoundingClientRect().left - box.getBoundingClientRect().left))) : null;
      const k = JSON.stringify([xs.map((x) => x.querySelector(".tq-suggest-label")?.textContent).join("|"), list ? Math.round(list.getBoundingClientRect().top) : null,
        list ? Math.round(list.getBoundingClientRect().left) : null, [...document.querySelectorAll("[data-tq-token]")].map((x) => x.textContent).join("|"), off,
        document.activeElement?.tagName === "TEXTAREA" ? document.activeElement.value : null]);
      if (k !== last) { window.__paints.push([Math.round(performance.now() - base), ...JSON.parse(k)]); last = k; } requestAnimationFrame(tick); };
    requestAnimationFrame(tick); }, rec.mark());
  const sent = [];
  page.on("request", (r) => { if (r.method() === "POST" && /\/api\/(start|tasks\/\d+\/assistant\/messages)$/.test(new URL(r.url()).pathname)) sent.push(r.postData()); });

  // (a) NEW's box: '/' lists acts, '@' people; a token is one unit
  const box = "[data-tq-new-agent-box] textarea";
  await page.click("[data-tq-nav=new]"); await page.waitForSelector(box, { visible: true, timeout: 15000 }); await sleep(1000);
  await page.click(box); await page.keyboard.type("/", { delay: KEY }); await sleep(900);
  await step("a slash", { rows: await rows() });
  await shot(1, "slash-lists-acts");
  await page.keyboard.type("po", { delay: KEY }); await sleep(800);
  await step("a /po", { rows: await rows() });
  await page.keyboard.press("Enter"); await sleep(600);              // ...picking with '/', Enter takes the lit row
  await step("a Enter took", { box: await val(box), toks: await toks() });
  await page.keyboard.type("@", { delay: KEY }); await sleep(900);
  await step("a at", { rows: await rows() });
  await shot(2, "at-lists-people");
  await page.keyboard.type("ma", { delay: KEY }); await sleep(800);
  await step("a @ma", { rows: await rows() });
  await page.keyboard.press("Tab"); await sleep(600);
  await step("a Tab took", { box: await val(box), toks: await toks() });
  await shot(3, "two-tokens-in-new");
  await sleep(600);
  await page.keyboard.press("Backspace"); await sleep(400);        // ...the space after the token
  await page.keyboard.press("Backspace"); await sleep(700);        // ...and the token, whole
  await step("a Backspace", { box: await val(box), toks: await toks() });
  await shot(4, "backspace-took-token-whole");
  await sleep(600);
  await page.keyboard.down("Control"); await page.keyboard.press("a"); await page.keyboard.up("Control"); await page.keyboard.press("Backspace"); await sleep(600);
  await step("a cleared", { box: await val(box), toks: await toks() });

  // (b) a task's chat: 'email er' -> [Email] [Erin Blake], Enter sends the line with them
  await page.evaluate(() => { const el = [...document.querySelectorAll("*")].find((e) => e.children.length === 0 && /Half an hour on the audit list/.test(e.textContent)); el.click(); });
  const chat = "[data-tq-one-box] .tq-aui-input";
  await page.waitForSelector(chat, { visible: true, timeout: 15000 }); await sleep(1500);
  await page.click(chat); await page.keyboard.type("email er", { delay: KEY }); await sleep(250);
  await step("b typed, at once", { rows: await rows() });
  await sleep(600);
  await step("b after the pause (Jev)", { rows: await rows() });
  await shot(5, "email-er-ranked");
  await sleep(500);
  await hover("[data-tq-suggest-chip='0']"); await page.click("[data-tq-suggest-chip='0']"); await sleep(700);
  await step("b picked Email", { box: await val(chat), toks: await toks(), rows: await rows() });
  await hover("[data-tq-suggest-chip='0']"); await page.click("[data-tq-suggest-chip='0']"); await sleep(700);
  await step("b picked Erin", { box: await val(chat), toks: await toks(), rows: await rows() });
  await page.keyboard.type("the signed audit list", { delay: KEY }); await sleep(700);
  await shot(6, "tokens-in-the-chat-box");
  await page.keyboard.press("Enter"); await sleep(2800);
  await step("b Enter", { sent: sent.at(-1) || "", box: await val(chat), rows: await rows() });
  await shot(7, "line-sent-his-words");
  await sleep(800);

  // (c) Settings > Assistant: Suggestions, Ranked by, Next words from
  await page.evaluate(() => { location.hash = "settings=config&group=Assistant&key=suggest_on"; }); await sleep(2500);
  await sleep(1200);
  await step("c settings", { order: await page.$$eval("[data-tq-knob]", (xs) => xs.map((x) => x.dataset.tqKnob).filter((k) => /suggest|intent1/.test(k))) });
  await shot(8, "settings-ranked-by");
  await sleep(1500);
  await rec.stop({ sheet: 12 });
} catch (e) { log.push({ error: String(e?.stack || e) }); console.error(e); try { await rec?.stop(); } catch {} }
finally { try { log.push({ paints: await page.evaluate(() => window.__paints) }); } catch {} await writeFile(path.join(OUT, "log.json"), JSON.stringify(log, null, 2)); await browser.close(); }
