// EVERY BUTTON SNAPPY (the owner, 2026-12-14: "i need next/back and all buttons instant.."). From the release to the press's own result on
// screen, for the presses docs/plans/button-latency.md lists as drawing nothing until the server answered - on the instance press-keep.mjs
// holds up, each answer held SLOW ms (default 500) so what waits on the server shows as that wait, and what is drawn at the press does not.
//   PRESS_OUT=<folder> node browser/press-keep.mjs &      then      PRESS_OUT=<folder> SLOW=500 node browser/button-latency.mjs <label>
// Writes <folder>/<label>/latency.json and a frame folder per press (recorder.mjs). Invented people only.
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { connect, out, press, sleep, slow } from "./press-lib.mjs";
import { record } from "./recorder.mjs";

const [label = "run"] = process.argv.slice(2), SLOW = +(process.env.SLOW ?? 500);
const { browser, page } = await connect(), dir = path.join(out, label), rows = [];
await mkdir(dir, { recursive: true });
const fn = (src) => new Function(`return ${src}`)();

async function measure(name, find, done) {
  const rec = await record(page, path.join(dir, name.replace(/\W+/g, "-")));
  await sleep(300);
  const r = await press(page, fn(find), { watch: 4000, changed: fn(done) });
  await sleep(SLOW + 600);
  await rec.stop({ sheet: 6 });
  const row = { press: name, msReleaseToFirstChange: r.msUpToFirstChange ?? null, msReleaseToResult: r.msUpToDone ?? null, firstChange: r.firstChange || r.why || "" };
  rows.push(row);
  console.log(`${name.padEnd(44)} first change ${String(row.msReleaseToFirstChange).padStart(5)} ms, its result ${String(row.msReleaseToResult).padStart(5)} ms`);
}

await page.keyboard.press("Escape"); await sleep(400);
// a switch on Settings: it stands where he put it
await page.evaluate(() => { location.hash = "#settings=config"; }); await sleep(2500);
await page.evaluate(() => [...document.querySelectorAll("p, div")].find((e) => e.childElementCount === 0 && e.innerText.trim() === "Notifications")?.click());
await sleep(2000);
await slow(page, SLOW);
const sw = "() => [...document.querySelectorAll('.MuiSwitch-root input[type=checkbox]')].find((i) => i.getBoundingClientRect().width > 0 && !i.disabled)";
if (await page.evaluate(fn(`() => !!(${sw})()`))) {
  await page.evaluate(fn(`() => { window.__tqWas = (${sw})().checked; window.__tqSw = (${sw})(); }`));
  await measure("Settings switch", sw, "() => window.__tqSw.checked !== window.__tqWas");
  await sleep(SLOW + 1500);
  await measure("Settings switch, back", sw, "() => window.__tqSw.checked === window.__tqWas");
} else console.log("(no switch on Settings - skipped)");
// a section heading on the rail, pressed from Settings: the first row under it drawn on the table
const heading = await page.evaluate(() => [...document.querySelectorAll("[data-tq-section-head]")].map((h) => h.getAttribute("data-tq-section-head")).find(Boolean));
const first = await page.evaluate(() => (document.querySelector("[data-tq-rail] .tq-pile-row[data-tq-key]")?.innerText || "").split("\n").map((l) => l.trim()).filter((l) => l.length > 8)[0] || "");
if (heading && first) await measure(`Section heading (${heading})`, `() => document.querySelector('[data-tq-section-head="${heading}"]')`,
  `() => [...document.querySelectorAll("[data-tq-task-page], [data-tq-table]")].some((e) => e.innerText.includes(${JSON.stringify(first.slice(0, 24))}))`);
else console.log("(no section heading on the rail - skipped)");
// Dismiss on a reply card: it says Dismissing… itself, and the Send beside it never reads Sending… while it is out
await slow(page, 0);
const dismiss = `() => [...document.querySelectorAll("[data-tq-review] button")].find((b) => b.getBoundingClientRect().width > 0 && b.innerText.trim() === "Dismiss" && !b.disabled)`;
// ...the first row whose task holds a reply card with Dismiss lit (an earlier run may have sent the one it found)
let row = "";
for (let n = 0; n < 20 && !row; n++) {
  const words = await page.evaluate((i) => { const r = [...document.querySelectorAll("[data-tq-rail] .tq-pile-row[data-tq-key]")][i]; r?.click(); return r?.innerText.split("\n").find((l) => l.trim().length > 8) || ""; }, n);
  await sleep(1800);
  if (await page.evaluate(fn(`() => !!(${dismiss})()`))) row = words;
}
if (row) {
  await slow(page, SLOW);
  await page.evaluate(() => { window.__tqSaid = []; const t = setInterval(() => { const b = [...document.querySelectorAll("[data-tq-review] button")].map((x) => x.innerText.trim());
    window.__tqSaid.push(...b.filter((x) => /…$/.test(x))); }, 16); setTimeout(() => clearInterval(t), 3000); });
  await measure("Dismiss on a reply card", dismiss, `() => [...document.querySelectorAll("[data-tq-review] button")].some((b) => b.innerText.trim() === "Dismissing…") || !(${dismiss})()`);
  const said = [...new Set(await page.evaluate(() => window.__tqSaid))];
  console.log(`  busy words on the card while Dismiss was out: ${said.join(", ") || "none"}${said.includes("Sending…") ? "  <- SEND SAID SENDING" : ""}`);
  rows.at(-1).busyWords = said;
} else console.log("(no reply card with Dismiss lit on the first 20 rows - skipped)");
// the walk's start, on a new chat: its first row drawn at the press (funnelPile.pressOnto, how "start")
await slow(page, 0);
await page.keyboard.press("Escape"); await sleep(300);
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.getAttribute("aria-label") === "Close task" || b.title === "Close task")?.click());
await sleep(500);
await page.evaluate(() => document.querySelector("[data-tq-new-chat], [data-tq-new-chat-head]")?.click()); await sleep(2500);
await slow(page, SLOW);
const walkBtn = `() => [...document.querySelectorAll("button")].find((b) => b.getBoundingClientRect().width > 0 && b.innerText.trim() === "Walk me through my tasks")`;
if (await page.evaluate(fn(`() => !!(${walkBtn})()`)))
  await measure("Walk me through my tasks", walkBtn, "() => !!document.querySelector('[data-tq-task-page]') || /^#task=/.test(location.hash)");
else console.log("(no Walk me through my tasks on a new chat - skipped)");
await slow(page, 0);
await writeFile(path.join(dir, "latency.json"), JSON.stringify(rows, null, 1));
console.log(`\n${dir}`);
browser.disconnect();
