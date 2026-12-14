// THE ADVISOR'S QUIET LINE, OPENED FROM THE RAIL (the owner, 2026-12-14: "It should be on the left side as a report and [my] input prompt"):
// on the instance press-keep.mjs holds up with TASKUARY_FIXTURE_ITEMS=1, a quiet line is raised, its rail row pressed, the screen recorded and
// what stands where read: the title once at the page's head, the looks behind it as the turn on the left, the one box carrying it as a chip.
//   PRESS_OUT=<folder> node browser/advisor-quiet-shot.mjs   ->  <folder>/advisor-quiet/ (frames, sheet.png, shot.png, README.txt)
import path from "node:path";
import { api, connect, out, sleep } from "./press-lib.mjs";
import { note, record } from "./recorder.mjs";

const title = "My last 3 looks for ideas about your job raised none: 1 idea held back - \"Check weekend punches before payroll uses the time data\": its pitch was left empty. I looked closely at Payroll and time.";
const why = "2026-12-13 12:42: looked closely at Payroll and time (money) - raised nothing; held 'Check weekend punches before payroll uses the time data': its pitch was left empty";
const { browser, page } = await connect(), dir = path.join(out, "advisor-quiet");
const made = await api("/api/fixture/idea", { key: `advisor:lookout-quiet:${Date.now()}`, kind: "lookout_quiet", text: title,
  action: { type: "note", section: "ideas", whose: "nobody yet", why } });
await sleep(800);
const rec = await record(page, dir);
await page.reload({ waitUntil: "domcontentloaded" }); await sleep(2500);
// ...pressed where he finds it: its rail row, else its line under Advisor on the opening page
const row = await page.$(`[data-tq-rail] [data-tq-key*="lookout-quiet"]`) || (await page.evaluateHandle(() =>
  [...document.querySelectorAll("*")].filter((e) => e.children.length === 0 && /^My last 3 looks/.test(e.textContent.trim())).pop())).asElement();
if (row) { await row.click(); await sleep(3000); }
const seen = await page.evaluate((t) => {
  const vis = (e) => !!e && e.getBoundingClientRect().width > 0;
  const pageEl = [...document.querySelectorAll("[data-tq-made-page]")].find(vis), text = pageEl?.innerText || "";
  const turn = [...document.querySelectorAll("[data-tq-turn-cards]")].find(vis), box = [...document.querySelectorAll("[data-tq-send]")].find(vis);
  const chip = [...document.querySelectorAll("[data-tq-came-chip]")].find(vis), auto = [...document.querySelectorAll("[data-tq-auto-line]")].find(vis);
  const r = (e) => e && e.getBoundingClientRect(), mid = pageEl ? r(pageEl).x + r(pageEl).width / 2 : 0;
  return { page: pageEl?.getAttribute("data-tq-made-page") || null, titleTimes: text.split(t).length - 1,
    turnLeft: !!turn && r(turn).x < mid, turnText: (turn?.innerText || "").slice(0, 200), box: !!box, chip: chip?.innerText || null,
    autoRight: auto ? r(auto).x + r(auto).width / 2 > mid : null };
}, title);
await page.screenshot({ path: path.join(dir, "shot.png") });
await rec.stop();
console.log(JSON.stringify(seen, null, 1));
const ok = seen.page === "idea" && seen.titleTimes <= 1 && seen.turnLeft && seen.box && !!seen.chip;
await note(dir, { done: "A quiet line raised, its rail row pressed.", expect: "Its title once, the looks behind it as the turn on the left, the one box carrying it as a chip.",
  saw: JSON.stringify(seen), verdict: ok ? "PASS" : "FAIL" });
browser.disconnect();
