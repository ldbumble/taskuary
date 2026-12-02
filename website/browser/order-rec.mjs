// THE CHAT ONLY GROWS AT ITS FOOT, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/order-rec.mjs <out folder>
// The owner's live app, 2026-12-02 (Codex): a page shown, then a question raised - drawn ABOVE the page already on screen - then a video made
// while it waited, drawn between them. Here: a page shown, his question, work done and a second picture shown while it waits, his answer, more
// work. Every painted frame samples what the chat draws in order (files by name, cards by id); each frame must be the frame before it with only
// something new at its foot. The whole recorded (recorder.mjs).
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("order-rec-out");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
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
  const { taskId } = await api("/api/fixture/chat-step", { start: "Make the portal clip", line: "Make a short clip of the portal for the post." });
  const step = (op, more = {}) => api("/api/fixture/chat-step", { taskId, op, ...more });
  said.push(`show the page: ${JSON.stringify(await step("show", { name: "portal-page.png" })).slice(0, 90)}`);
  await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-tq-task-page] [data-tq-turn-file]", { visible: true, timeout: 90000 }); await sleep(2000);
  // ...every painted frame: what the chat draws, in its order on screen - a file by its name, a card by its id
  await page.evaluate(() => { window.__look = []; const t0 = performance.now(); const tick = () => {
    const xs = [...document.querySelectorAll("[data-tq-task-page] [data-tq-turn-file], [data-tq-task-page] [data-tq-turn-cards]")]
      .sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
    const seq = xs.map((x) => x.hasAttribute("data-tq-turn-cards") ? "card" : `file:${x.getAttribute("data-tq-turn-file").split(/[\\/]/).pop()}`);
    const top = document.querySelector("[data-tq-task-page] [data-tq-item]")?.getBoundingClientRect().top || 0;
    const c = xs.find((x) => x.hasAttribute("data-tq-turn-cards"));
    window.__look.push([Math.round(performance.now() - t0), [...new Set(seq)].join(" > "), c ? Math.round(c.getBoundingClientRect().top - top) : null]);
    if (window.__look.length < 6000) requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
  const rec = await record(page, path.join(OUT, "video"), { secs: 60, mb: 80 });
  const shot = (name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });
  await shot("0-page-shown");
  const { reviewId, shown } = await step("ask", { question: "Should the clip open on the sign-in page or the dashboard?" }); await sleep(3500); await shot("1-question-under-the-page");
  await sleep(1100); await step("work", { detail: "ffmpeg -framerate 2 -i frame%02d.png portal.mp4" }); await sleep(2500);
  said.push(`show while it waits: ${JSON.stringify(await step("show", { name: "portal-clip.png" })).slice(0, 160)}`); await sleep(3500); await shot("2-work-while-it-waits");
  said.push(`his answer: ${JSON.stringify(await api(`/api/reviews/${reviewId}/decide`, { verb: "approve", shown, fields: { answers: ["The second"] } })).slice(0, 120)}`); await sleep(3500);
  await step("work", { detail: "ffmpeg -i portal.mp4 -vf scale=1280:-2 portal-small.mp4" }); await sleep(3000); await shot("3-after-his-answer");
  const look = await page.evaluate(() => window.__look || []);
  const seqs = look.map((x) => x[1]), moved = [];
  for (let i = 1; i < seqs.length; i++) if (seqs[i] !== seqs[i - 1] && !seqs[i].startsWith(seqs[i - 1])) moved.push(`${look[i][0]} ms: ${seqs[i - 1]}  ->  ${seqs[i]}`);
  said.push(`${look.length} frames; what the chat drew, in order: ${[...new Set(seqs)].join("  |  ")}`);
  const jumps = look.filter((x, i) => i && x[2] !== null && look[i - 1][2] !== null && x[2] !== look[i - 1][2]).map((x) => `${x[0]} ms: card top ${x[2]}`);
  said.push(`frames where the card's top moved: ${jumps.length}${jumps.length ? ` (${jumps.slice(0, 8).join("; ")})` : ""}`);
  said.push(`frames where something already drawn moved or went: ${moved.length}${moved.length ? `\n  ${moved.slice(0, 8).join("\n  ")}` : ""}`);
  await writeFile(path.join(OUT, "frames.json"), JSON.stringify(look));
  await rec.stop({ sheet: 12 });
  said.push(`page errors: ${errors.length ? errors.join(" || ") : "none"}`);
} catch (e) { said.push(`STOPPED: ${e.message}`); } finally {
  await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n").catch(() => {});
  console.log(said.join("\n"));
  await h.close();
}
