// THE PROMPT BOX GROWS TO SIX LINES, THEN SCROLLS - WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/prompt-box-rec.mjs <out>
// The owner, 2026-12-11: "the prompt box expands when you type in it ... after a while it looks ridiculous. it should just be a scroll no?". The
// demo world; a task's chat box: three lines typed, then forty pasted at once. Every painted frame samples the box (its height, its top, whether
// its newest line is in view) and the chat above it (its height): a jump at the cap, a box that grows past it, a chat that shrinks by more than
// the box's own growth, or a newest line out of view is a finding. The whole recorded (recorder.mjs).
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("prompt-box-rec-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const h = await startHarness();
const api = (p, body) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token },
  body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [];
try {
  await mkdir(OUT, { recursive: true });
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.setViewport({ width: 1440, height: 900 });
  const shot = (name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });
  const t = await api("/api/tasks", { Title: "Book the team lunch for Friday", Kind: "general" });
  await page.goto(`${h.ui}/#task=${t.taskId}`, { waitUntil: "domcontentloaded" });
  const BOX = "[data-tq-task-page] textarea.tq-aui-input";
  await page.waitForSelector(BOX, { visible: true, timeout: 90000 }); await sleep(2500);
  await page.focus(BOX); await shot("0-empty");
  // ...every painted frame: [ms, box height, box top, newest line in view, chat view height, box cap]
  await page.evaluate((sel) => { window.__look = []; const t0 = performance.now(); const tick = () => {
    const b = document.querySelector(sel), v = document.querySelector("[data-tq-task-page] .tq-aui-viewport"), r = b?.getBoundingClientRect();
    window.__look.push([Math.round(performance.now() - t0), Math.round(r?.height || 0), Math.round(r?.top || 0), !!b && b.scrollHeight - b.scrollTop - b.clientHeight < 2,
      Math.round(v?.clientHeight || 0), b ? getComputedStyle(b).maxHeight : ""]);
    if (window.__look.length < 6000) requestAnimationFrame(tick); }; requestAnimationFrame(tick); }, BOX);
  const rec = await record(page, path.join(OUT, "video"), { secs: 40, mb: 60 });
  for (const [i, line] of ["Book the team lunch for Friday, twelve people.", "Erin Blake is vegetarian, Ray Colton cannot do nuts.", "Somewhere near the office, under 30 a head."].entries()) {
    if (i) { await page.keyboard.down("Shift"); await page.keyboard.press("Enter"); await page.keyboard.up("Shift"); }
    await page.keyboard.type(line, { delay: 12 });
  }
  await sleep(800); await shot("1-three-lines");
  const forty = Array.from({ length: 40 }, (_, i) => `${i + 1}. a line of the pasted notes from Gail Moreno`).join("\n");
  await page.keyboard.down("Shift"); await page.keyboard.press("Enter"); await page.keyboard.up("Shift");
  await page.keyboard.sendCharacter(forty);   // ...a paste: forty lines land in one input
  await sleep(1200); await shot("2-forty-pasted");
  await page.keyboard.type(" and one more typed at the end", { delay: 12 });
  await sleep(800); await shot("3-typed-after");
  await rec.stop({ sheet: 12 });
  const look = await page.evaluate(() => window.__look || []);
  await writeFile(path.join(OUT, "look.json"), JSON.stringify(look));
  const hs = look.map((x) => x[1]), steps = look.filter((x, i) => i && x[1] !== look[i - 1][1]).map((x, i) => x[1] - look[look.indexOf(x) - 1][1]);
  const chatLoss = look.filter((x, i) => i && x[4] < look[i - 1][4] && look[i - 1][4] - x[4] > Math.max(0, x[1] - look[i - 1][1]) + 1).map((x) => `${x[0]} ms: chat ${x[4]}`);
  const lost = look.filter((x) => !x[3]).length;
  said.push(`${look.length} frames; box heights ${[...new Set(hs)].join(" -> ")}; cap (computed max-height) ${[...new Set(look.map((x) => x[5]))].join("/")}`,
    `height steps (px): ${steps.join(", ")}; largest ${Math.max(0, ...steps.map(Math.abs))}`,
    `frames where the chat above shrank by more than the box grew: ${chatLoss.length}${chatLoss.length ? ` (${chatLoss.slice(0, 4).join("; ")})` : ""}`,
    `frames with the newest line out of view: ${lost}`, `chat view heights: ${[...new Set(look.map((x) => x[4]))].join(" -> ")}`,
    `page errors: ${errors.length ? errors.join(" || ") : "none"}`);
} catch (e) { said.push(`STOPPED: ${e.message}`); } finally {
  await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n").catch(() => {});
  console.log(said.join("\n"));
  await h.close();
}
