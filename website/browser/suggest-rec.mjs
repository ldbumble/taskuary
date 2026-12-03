// SUGGESTIONS UNDER THE BOX, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). Against a running `taskuary --demo`:
//   node browser/suggest-rec.mjs <base url> <token> <out folder>
// New's box and a task's chat box: his words typed at a person's pace, the chips that come over the box (and when, keystroke-pause to
// chips), Tab takes the first, Esc hides, a click takes another - and the box never moves for them. Then Enter on New: the words that
// went to the server are exactly the box's. Every painted frame recorded (recorder.mjs); a summary in summary.json.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import puppeteer from "puppeteer-core";
import { record } from "./recorder.mjs";

const [BASE = "http://127.0.0.1:8742", TOKEN = "", OUT = path.resolve("suggest-rec-out")] = process.argv.slice(2);
const EXE = process.env.TASKUARY_BROWSER_EXECUTABLE || "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PHRASES = ["reply to Erin", "draft the census report", "pay the Payworth bill", "ask Gail about the rota", "summarise the week",
  "reply to Paula", "check the invoice", "send Marcus the numbers", "book time with Ray", "what is open on the census"];

await mkdir(OUT, { recursive: true });
const browser = await puppeteer.launch({ executablePath: EXE, headless: true, args: ["--no-sandbox"] });
const out = { base: BASE, steps: [], errors: [] };
try {
  const page = await browser.newPage();
  page.on("pageerror", (e) => out.errors.push(e.message));
  await page.setViewport({ width: 1280, height: 860 });
  await page.evaluateOnNewDocument((t) => { if (t) localStorage.setItem("taskuary_token", t); }, TOKEN);
  await page.goto(`${BASE}/`, { waitUntil: "networkidle2", timeout: 90000 });
  await sleep(1500);
  const box = "[data-tq-new-agent-box] textarea";
  const rect = (sel) => page.$eval(sel, (e) => { const r = e.closest("[data-tq-one-box]").getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height)]; });
  const chips = () => page.$$eval("[data-tq-suggest-chip]", (xs) => xs.map((x) => x.textContent));
  const value = (sel) => page.$eval(sel, (e) => e.value ?? e.textContent);
  const step = (name, more = {}) => { out.steps.push({ name, ...more }); console.log(name, JSON.stringify(more)); };
  const rec = await record(page, path.join(OUT, "new-box"));
  await page.click("[data-tq-nav=new]"); await page.waitForSelector(box, { visible: true, timeout: 15000 }); await sleep(600);
  const at0 = await rect(box);
  await page.focus(box); await page.keyboard.type("reply to Erin", { delay: 90 }); await sleep(900);
  step("typed 'reply to Erin'", { chips: await chips(), boxBefore: at0, boxNow: await rect(box) });
  await page.keyboard.press("Tab"); await sleep(150);
  step("Tab", { box: await value(box), chips: await chips() });
  await sleep(900);
  step("pause after Tab", { chips: await chips() });
  await page.keyboard.press("Escape"); await sleep(200);
  step("Esc", { chips: await chips(), boxNow: await rect(box) });
  await page.keyboard.type(" today", { delay: 90 }); await sleep(900);
  const pick = await page.$("[data-tq-suggest-chip='1']");
  if (pick) { await pick.click(); await sleep(150); }
  step("clicked the second chip", { box: await value(box) });
  // ...Enter sends exactly the box: the words that went in the new task's POST are read off the wire
  const sent = new Promise((res) => page.on("request", (r) => { if (r.method() === "POST" && /\/api\/(start|tasks)(\?|$)/.test(r.url())) res(r.postData()); }));
  const before = await value(box);
  await page.keyboard.press("Enter");
  const body = await Promise.race([sent, sleep(8000).then(() => "")]);
  step("Enter", { box: before, sent: body, sentIsExactlyTheBox: !!body && JSON.parse(body).text === before });
  await sleep(2500);
  await rec.stop?.();
  // ...a task's chat box, the same component
  const tid = await page.evaluate(async () => { const r = await fetch("/api/tasks", { headers: { "X-Taskuary-Token": localStorage.getItem("taskuary_token") || "" } }); const j = await r.json(); return (j.data || j).find((t) => t.Kind === "general")?.TaskId; });
  await page.goto(`${BASE}/#task=${tid}`, { waitUntil: "networkidle2" }); await sleep(2500);
  const chat = "[data-tq-one-box] .tq-aui-input";
  const rec2 = await record(page, path.join(OUT, "task-box"));
  if (await page.$(chat)) {
    const c0 = await rect(chat);
    await page.focus(chat); await page.keyboard.type("ask Erin about", { delay: 90 }); await sleep(900);
    step("task chat typed", { task: tid, chips: await chips(), boxBefore: c0, boxNow: await rect(chat) });
    await page.keyboard.press("Tab"); await sleep(200);
    step("task chat Tab", { box: await value(chat) });
  } else step("task chat", { problem: "no chat box on this task" });
  await rec2.stop?.();
  // ...keystroke-pause to chips, over phrases typed at a person's pace: the page's own clock (suggest.js timings)
  await page.goto(`${BASE}/`, { waitUntil: "networkidle2" }); await sleep(1200);
  await page.click("[data-tq-nav=new]"); await page.waitForSelector(box, { visible: true }); await page.focus(box);
  for (let i = 0; i < 3; i++) for (const p of PHRASES) {
    await page.$eval(box, (e) => { const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set; set.call(e, ""); e.dispatchEvent(new Event("input", { bubbles: true })); });
    await page.keyboard.type(`${p}${" ".repeat(i)}`, { delay: 80 }); await sleep(700);
  }
  const t = await page.evaluate(() => window.__tqSuggest || []);
  const q = (xs, p) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.min(s.length - 1, Math.floor(p / 100 * s.length))] : null; };
  out.timing = { n: t.length, pageP50: q(t.map((x) => x.ms), 50), pageP95: q(t.map((x) => x.ms), 95), serverP50: q(t.map((x) => x.server), 50), serverP95: q(t.map((x) => x.server), 95),
    note: "page ms = last keystroke to chips drawn, the 120 ms pause included" };
  console.log("timing", JSON.stringify(out.timing));
} catch (e) { out.errors.push(String(e?.stack || e)); console.error(e); }
finally { await writeFile(path.join(OUT, "summary.json"), JSON.stringify(out, null, 2)); await browser.close(); }
