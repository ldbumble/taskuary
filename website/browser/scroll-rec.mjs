// HIS LINE UNDER A WAITING CARD, RECORDED (not a test: nothing here runs in CI). node browser/scroll-rec.mjs <out folder>
// The owner's live app, 2026-12-03 ("bad design there"): he typed a line while an email reply card waited - the chat scrolled UP, the card greyed,
// then it scrolled DOWN. A chat taller than the view with a reply waiting at its foot, in a disposable home; his line typed and sent; every
// painted frame read: [ms, scrollTop, the gap to the chat's end, cards waiting, the chat's height, chat rows]. Held at its end, the gap stays 0
// from the frame his line is drawn to the last one, and scrollTop never goes down. THEN HIS SEND ON THE SAME CARD OF ANOTHER TASK ("All cards
// never change size from when they're rendered ever regardless of what you press, move on etc."): the card's height in every frame, one value.
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("scroll-rec-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const email = (to, subject) => ({ channel: "email", to: [to], subject });
const para = (n, s) => Array.from({ length: n }, (_, i) => `${s} (${i + 1})`).join("\n\n");
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [];
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true }); await api("/api/fixture/outbox", {});
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.setViewport({ width: 1440, height: 900 });
  const seed = () => api("/api/fixture/review-rows", { title: "Vendor plans for Erin", mail: para(6, "Hi Alex, could you send me the plans for the three vendors we compared last week?"),
    ask: "Draft the reply to Erin with the plans.", answer: para(8, "The plans are compared below; the reply to Erin is set up for your Send."),
    rows: [{ Kind: "draft_reply", Channel: "email", answers: true, DraftText: `Hi Erin,\n\n${para(4, "The plans are attached, with the totals for each vendor.")}\n\nAlex`,
             Deliver: email("erin@northwind.example", "Re: Vendor plans") }] });
  // ...every painted frame: [ms, scrollTop, the gap to the end, cards waiting, the chat's height, rows, the view's height, each card's height]
  const watch = () => page.evaluate(() => { window.__look = []; const t0 = performance.now(); const tick = () => {
    const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); if (!v) return;
    const cs = [...v.querySelectorAll("[data-tq-review-card]")];
    const waits = cs.filter((c) => c.querySelector('[data-tq-act-state="waiting"]') || c.matches('[data-tq-act-state="waiting"]')).length;
    window.__look.push([Math.round(performance.now() - t0), Math.round(v.scrollTop), Math.round(v.scrollHeight - v.scrollTop - v.clientHeight), waits, v.scrollHeight,
      v.querySelectorAll("[data-tq-item]").length, v.clientHeight, cs.map((c) => Math.round(c.getBoundingClientRect().height)).join(",")]);
    if (window.__look.length < 6000) requestAnimationFrame(() => setTimeout(tick, 0)); }; requestAnimationFrame(() => setTimeout(tick, 0)); });
  const sum = async (what) => {
    const look = await page.evaluate(() => window.__look || []);
    await writeFile(path.join(OUT, `${what}.json`), JSON.stringify(look));
    // ...each change, with its time: the moves, in order
    const moves = look.filter((x, i) => !i || x.slice(1).join() !== look[i - 1].slice(1).join());
    const ups = moves.filter((x, i) => i && x[1] < moves[i - 1][1] - 1).length, off = look.filter((x) => x[2] > 2).length, hs = [...new Set(look.map((x) => x[7]))];
    said.push(`${what}: ${look.length} frames, ${moves.length} changes; frames away from the end: ${off}; moves UP: ${ups}; card heights seen: ${hs.join(" | ")}`);
    said.push(...moves.map((x) => `  ${String(x[0]).padStart(5)} ms  top ${x[1]}  gap ${x[2]}  waiting ${x[3]}  height ${x[4]}  rows ${x[5]}  view ${x[6]}  cards ${x[7]}`));
  };
  const open = async (tid) => { await api(`/api/tasks/${tid}/trust`, {});
    await page.goto(`${h.ui}/#task=${tid}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("[data-tq-task-page] [data-tq-review-card]", { visible: true, timeout: 90000 }); await sleep(3000);
    await page.evaluate(() => { const v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"); v.scrollTop = v.scrollHeight; }); await sleep(800); };
  // ── A. his line under the waiting card: held at the foot through the whole change ──
  const t = await seed(); await open(t.taskId);
  await page.screenshot({ path: path.join(OUT, "0-card-waits.png") });
  const rec = await record(page, path.join(OUT, "video"), { secs: 40, mb: 60 });
  await watch(); await sleep(600);
  const box = await page.$("[placeholder^=\"Message the agent\"]");
  if (box) { await box.click(); await page.keyboard.type("Hold it - the totals changed, I will send new ones."); await page.keyboard.press("Enter"); } else said.push("no box found");
  await sleep(7000);
  await page.screenshot({ path: path.join(OUT, "1-after-his-line.png") });
  await sum("A-his-line-under-the-card");
  await rec.stop({ sheet: 12 });
  // ── B. his Send on the card: the same card, the same box ──
  const t2 = await seed(); await open(t2.taskId); await page.screenshot({ path: path.join(OUT, "2-before-send.png") });
  const rec2 = await record(page, path.join(OUT, "video-send"), { secs: 40, mb: 60 });
  await watch(); await sleep(600);
  said.push(`B pressed: ${await page.evaluate(() => { const b = [...document.querySelectorAll("[data-tq-task-page] [data-tq-review-card] button")].find((x) => /^Send/.test(x.innerText.trim()) && !x.disabled);
    if (!b) return "no Send"; b.click(); return b.innerText.trim(); })}`);
  await sleep(7000); await page.screenshot({ path: path.join(OUT, "3-after-send.png") });
  await sum("B-his-Send"); await rec2.stop({ sheet: 12 });
  said.push(`page errors: ${errors.length ? errors.join(" || ") : "none"}`);
} catch (e) { said.push(`STOPPED: ${e.message}`); } finally {
  await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n").catch(() => {});
  console.log(said.join("\n"));
  await h.close();
}
