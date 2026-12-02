// EVERY CARD QUEUES, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/queue-rec.mjs <out folder>
// The owner, 2026-12-02: "Only one action card waits on screen. The second is kept (never lost) and appears at the bottom the moment the
// first is pressed or dismissed." A: two posts, a call each - one drawn; Dismiss the first, the second comes at the foot. B: the same two,
// and his line moves the chat past them - the one he saw greys where it stood, the one kept is never drawn: his line is the last thing.
// C (the owner, 2026-12-02: "if it can't be solved on card it should move on always"): three posts on one card, Bluesky not connected -
// Post via the browser on its tab settles the card, the agent works below it, and the tabs left come back as a new card under that.
// Every painted frame sampled (cards drawn, waiting, where each stands, cards under his last line); the whole recorded (recorder.mjs).
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("queue-rec-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const row = (type, text) => ({ Kind: "action", Reason: "the post you asked for", DraftText: { action: "run_tool", type, text, why: "he asked" } });
const h = await startHarness({ fresh: true });
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [];
try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.setViewport({ width: 1440, height: 1000 });
  const open = async (taskId) => {
    await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("[data-tq-task-page] [data-tq-review-card]", { visible: true, timeout: 90000 }); await sleep(2500);
  };
  // ...every painted frame, read once it is painted: [ms, cards drawn, cards waiting, each card's top in the chat, chat rows, cards under his line, row heights]
  const watch = () => page.evaluate(() => { window.__look = []; const t0 = performance.now(); const tick = () => {
    const items = [...document.querySelectorAll("[data-tq-task-page] [data-tq-item]")], top0 = items[0]?.getBoundingClientRect().top || 0;
    const cs = [...document.querySelectorAll("[data-tq-task-page] [data-tq-review-card]")];
    const waits = cs.filter((c) => c.querySelector('[data-tq-act-state="waiting"]') || c.matches('[data-tq-act-state="waiting"]'));
    const mine = [...document.querySelectorAll("[data-tq-task-page] .tq-aui-user")].pop()?.getBoundingClientRect().top ?? Infinity;
    window.__look.push([Math.round(performance.now() - t0), cs.length, waits.length, cs.map((c) => Math.round(c.getBoundingClientRect().top - top0)).join(","), items.length,
      cs.filter((c) => c.getBoundingClientRect().top > mine).length, items.map((x) => Math.round(x.getBoundingClientRect().height)).join(",")]);
    if (window.__look.length < 6000) requestAnimationFrame(() => setTimeout(tick, 0)); }; requestAnimationFrame(() => setTimeout(tick, 0)); });
  const sum = async (what) => {
    const look = await page.evaluate(() => window.__look || []);
    const two = look.filter((x) => x[2] > 1).length, shapes = [...new Set(look.map((x) => `${x[1]} drawn/${x[2]} waiting @${x[3]}`))];
    const rows = look.map((x) => x[4]), fewer = rows.some((x, i) => i && x < rows[i - 1]);
    const under = look.filter((x) => x[5] > 0).length;
    said.push(`${what}: ${look.length} frames; frames with two cards waiting: ${two}; frames with a card under his last line: ${under}; chat rows ${Math.min(...rows)}..${Math.max(...rows)}${fewer ? " - A ROW WENT AWAY" : ""}; shapes in order: ${shapes.join(" -> ")}`);
    await writeFile(path.join(OUT, `${what.replace(/\W+/g, "-")}.json`), JSON.stringify(look));
  };
  const shot = (name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });
  const press = (re) => page.evaluate((src) => {
    const c = [...document.querySelectorAll("[data-tq-task-page] [data-tq-review-card]")].find((x) => x.querySelector('[data-tq-act-state="waiting"]') || x.matches('[data-tq-act-state="waiting"]'));
    const b = [...(c?.querySelectorAll("button") || [])].find((x) => new RegExp(src).test(x.innerText.trim()) && !x.disabled);
    if (!b) return `no button (${[...(c?.querySelectorAll("button") || [])].map((x) => x.innerText.trim()).join(" | ")})`; b.click(); return b.innerText.trim(); }, re.source);
  const two = () => [row("x_post", "We shipped the ledger export - totals now round to cents."), row("linkedin_post", "The ledger export now rounds totals to cents.")];

  // ── A. two cards, a call each: one waits; his Dismiss brings the second at the foot ──
  const a = await api("/api/fixture/review-rows", { title: "Announce the export fix", connect: ["x", "linkedin"], ask: "Post the export fix on X and LinkedIn.",
    answer: "The X post is set up; LinkedIn comes after it.", rows: two() });
  await api(`/api/tasks/${a.taskId}/trust`, {});
  await open(a.taskId); await shot("a0-one-card-waits");
  const rec = await record(page, path.join(OUT, "video-a"), { secs: 40, mb: 60 });
  await watch(); await sleep(800);
  said.push(`A dismiss the first: ${await press(/^Dismiss/)}`); await sleep(4000); await shot("a1-second-at-the-foot");
  await sum("A press brings the second"); await rec.stop({ sheet: 12 });

  // ── B. the same two; his line moves the chat past both ──
  const b = await api("/api/fixture/review-rows", { title: "Announce the export fix again", connect: ["x", "linkedin"], ask: "Post the export fix on X and LinkedIn.",
    answer: "The X post is set up; LinkedIn comes after it.", rows: two() });
  await api(`/api/tasks/${b.taskId}/trust`, {});
  await open(b.taskId); await shot("b0-one-card-waits");
  const rec2 = await record(page, path.join(OUT, "video-b"), { secs: 40, mb: 60 });
  await watch(); await sleep(800);
  const box = await page.$("[placeholder^=\"Message the agent\"]");
  if (box) { await box.click(); await page.keyboard.type("Hold both - the numbers changed."); await page.keyboard.press("Enter"); said.push("B typed his line"); }
  else said.push("B: no box found");
  await sleep(5000); await shot("b1-moved-past-greyed");
  await sum("B his line moves past both"); await rec2.stop({ sheet: 12 });

  // ── C. one card, three tabs; Bluesky is not connected: his press on its tab moves on to the agent, the tabs left come back below ──
  const three = [row("x_post", "We shipped the ledger export - totals now round to cents."), row("bluesky_post", "The ledger export now rounds totals to cents."),
    { ...row("reddit_post", "Totals in the ledger export now round to cents."), DraftText: { ...row("reddit_post", "").DraftText, text: "Totals in the ledger export now round to cents.",
      title: "Ledger export: totals round to cents", subreddit: "accounting" } }].map((r) => ({ ...r, Batch: "c1" }));
  const cc = await api("/api/fixture/review-rows", { title: "Announce the export fix on three networks", connect: ["x", "reddit"], ask: "Post the export fix on X, Bluesky and Reddit.",
    answer: "Three posts are set up below, one for each network.", rows: three });
  await api(`/api/tasks/${cc.taskId}/trust`, {});
  await open(cc.taskId); await shot("c0-three-tabs");
  const rec3 = await record(page, path.join(OUT, "video-c"), { secs: 50, mb: 70 });
  await watch(); await sleep(800);
  said.push(`C Bluesky tab: ${await page.evaluate(() => { const t = [...document.querySelectorAll("[data-tq-line-tab]")].find((x) => /Bluesky/.test(x.innerText)); t?.click(); return t ? "shown" : "no tab"; })}`);
  await sleep(1200);
  said.push(`C press: ${await page.evaluate(() => { const b = document.querySelector('[data-tq-line-pane]:not([inert]) [data-tq-act-browser]'); if (!b) return "no Post via the browser"; b.click(); return b.innerText.trim(); })}`);
  await sleep(4000); await shot("c1-handed-below");
  said.push(`C card says: ${await page.evaluate(() => [...document.querySelectorAll("[data-tq-after]")].map((x) => x.innerText.trim()).join(" | "))}`);
  await api("/api/fixture/agent-says", { taskId: cc.taskId, text: "Posted on Bluesky: https://social.example/alex/posts/2", end: true });
  await sleep(5000); await shot("c2-tabs-left-below");
  said.push(`C tabs: ${await page.evaluate(() => [...document.querySelectorAll("[data-tq-card-line]")].map((l) => [...l.querySelectorAll("[data-tq-line-tab]")].map((t) => `${t.innerText}:${t.getAttribute("data-tq-tab-state")}`).join(",")).join(" || "))}`);
  await sum("C a tab that cannot finish on its card"); await rec3.stop({ sheet: 12 });
  said.push(`page errors: ${errors.length ? errors.join(" || ") : "none"}`);
} catch (e) { said.push(`STOPPED: ${e.message}`); } finally {
  await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n").catch(() => {});
  console.log(said.join("\n"));
  await h.close();
}
