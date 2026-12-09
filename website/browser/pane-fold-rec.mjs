// CLOSING THE BROWSER ONLY CLOSES THE BROWSER, WATCHED ON THE REAL PAGE (not a test: nothing here runs in CI). node browser/pane-fold-rec.mjs <out>
// The owner, 2026-12-02: "when you close browser the whole thing reloads instead of just closing side bar". A chat task's agent hands him a
// step on its page; the pane stands beside the chat. A: he folds the pane mid-step. B: the step again, and his line moves the chat past it -
// the step set aside, the pane leaves. Every painted frame samples the chat: rows drawn, the step's card on screen (its top in the view), a
// row put in above the chat, the view's scroll - a row gone, a blank beat, a row above, or a jump is a finding. The whole recorded (recorder.mjs).
import path from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = process.argv[2] || path.resolve("pane-fold-rec-out");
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
  const shot = (name) => page.screenshot({ path: path.join(OUT, `${name}.png`) });
  const open = async (taskId) => {
    await page.goto(`${h.ui}/#task=${taskId}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("[data-tq-task-page] [data-tq-turn-cards]", { visible: true, timeout: 90000 }); await sleep(3000);
  };
  // ...every painted frame: [ms, chat rows, the card's top in the view (null: not drawn), a row above the chat (the chip), the view's scroll, the
  // chat's width, the pane drawn]
  const watch = () => page.evaluate(() => { window.__look = []; const t0 = performance.now(); const tick = () => {
    const root = document.querySelector("[data-tq-task-page]"), v = root?.querySelector(".tq-aui-viewport"), c = root?.querySelector("[data-tq-turn-cards]");
    const chip = [...(root?.querySelectorAll("button") || [])].some((b) => /^browser ·/.test(b.innerText.trim()));
    window.__look.push([Math.round(performance.now() - t0), root?.querySelectorAll("[data-tq-item]").length || 0, c ? Math.round(c.getBoundingClientRect().top - (v?.getBoundingClientRect().top || 0)) : null,
      chip, Math.round(v?.scrollTop || 0), Math.round(v?.clientWidth || 0), !!root?.querySelector("[data-tq-browser-turn], [data-tq-browser-pane], .tq-browser-pane")]);
    if (window.__look.length < 6000) requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
  const sum = async (what) => {
    const look = await page.evaluate(() => window.__look || []);
    const rows = look.map((x) => x[1]), fewer = look.filter((x, i) => i && x[1] < look[i - 1][1]).map((x) => `${x[0]} ms: ${x[1]} rows`);
    const blank = look.filter((x) => x[1] === 0).length, gone = look.filter((x, i) => i && x[2] === null && look[i - 1][2] !== null).map((x) => `${x[0]} ms`);
    const chip = look.filter((x) => x[3]).length, jumps = look.filter((x, i) => i && x[2] !== null && look[i - 1][2] !== null && Math.abs(x[2] - look[i - 1][2]) > 40)
      .map((x, i) => `${x[0]} ms: card top ${x[2]}`);
    said.push(`${what}: ${look.length} frames; chat rows ${Math.min(...rows)}..${Math.max(...rows)}; frames with fewer rows than the one before: ${fewer.length}${fewer.length ? ` (${fewer.slice(0, 4).join("; ")})` : ""}; blank frames: ${blank}; ` +
      `the card went from screen: ${gone.length}${gone.length ? ` (${gone.join("; ")})` : ""}; frames with a row above the chat: ${chip}; card jumps over 40px: ${jumps.length}${jumps.length ? ` (${jumps.slice(0, 4).join("; ")})` : ""}; ` +
      `widths ${[...new Set(look.map((x) => x[5]))].join("/")}; pane drawn ${[...new Set(look.map((x) => x[6]))].join("/")}`);
    await writeFile(path.join(OUT, `${what.replace(/\W+/g, "-")}.json`), JSON.stringify(look));
  };
  const fold = () => page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((x) => /^hide the browser/.test(x.title || "")); b?.click(); return !!b; });

  // ── A. he folds the pane mid-step ──
  const a = await api("/api/fixture/page-step", { start: "Download the vendor invoice", line: "Get the November invoice from the vendor portal.", what: "sign in to the vendor portal" });
  said.push(`A: ${JSON.stringify(a)}`);
  await open(a.taskId); await shot("a0-step-with-the-pane");
  const rec = await record(page, path.join(OUT, "video-a"), { secs: 40, mb: 60 });
  await watch(); await sleep(800);
  said.push(`A fold the pane: ${await fold()}`); await sleep(3000); await shot("a1-pane-folded");
  await sum("A fold mid-step");
  // ...and the edge the side bar folded to brings it back (the owner, 2026-12-09: the pane has a Hide, kept for the task)
  await watch(); said.push(`A show it again: ${await page.evaluate(() => { const b = document.querySelector("[data-tq-browser-edge]"); b?.click(); return !!b; })}`);
  await sleep(3000); await shot("a2-pane-shown-again"); await sum("A shown again from its edge"); await rec.stop({ sheet: 12 });

  // ── B. the step again; his line sets it aside - the pane leaves ──
  const b = await api("/api/fixture/page-step", { start: "Download the vendor statement", line: "Get the November statement from the vendor portal.", what: "sign in to the vendor portal" });
  await open(b.taskId); await shot("b0-step-with-the-pane");
  const rec2 = await record(page, path.join(OUT, "video-b"), { secs: 40, mb: 60 });
  await watch(); await sleep(800);
  said.push(`B his line: ${JSON.stringify(await api("/api/fixture/page-step", { taskId: b.taskId, aside: "Skip the sign-in - I will get it myself." }))}`);
  await sleep(4000); await shot("b1-set-aside-pane-gone");
  await sum("B set aside by his line"); await rec2.stop({ sheet: 12 });
  said.push(`page errors: ${errors.length ? errors.join(" || ") : "none"}`);
} catch (e) { said.push(`STOPPED: ${e.message}`); } finally {
  await writeFile(path.join(OUT, "README.txt"), said.join("\n") + "\n").catch(() => {});
  console.log(said.join("\n"));
  await h.close();
}
