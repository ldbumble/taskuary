/* THE PRESS ROUND, RECORDED (tools/realloop/loop.py --record; off by default - it starts the app and a browser, heavy on his laptop). The presses
   tools/realloop/presses.py made through the routes (presses.json in a run's folder) are made again on the real page, each on a fresh copy of its
   moment, with the replay sink on (taskuary/sink.py: nothing leaves), and recorded (recorder.mjs). While each runs the card is sampled every
   100 ms: a card that leaves the chat (vanish), goes back to a state it left (flicker), changes size in one state (jump), a chat that goes blank
   (gap), or a settled card that still holds something to type in or press (focusable) is a finding - beside the press round's own.
     node browser/press-record.mjs --run <run dir> --python <exe>        (PRESS_ONLY=12-approve,13-fails: only those) */
import { copyFile, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { record } from "./recorder.mjs";

const args = process.argv.slice(2), opt = (k, d = "") => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const here = path.dirname(fileURLToPath(import.meta.url)), rd = path.resolve(opt("--run")), py = opt("--python", "python");
const presses = JSON.parse(await readFile(path.join(rd, "presses.json"), "utf8"));
const work = path.join(rd, "press-record"), home = path.join(work, "home"), agent = path.join(work, "agent");
await rm(work, { recursive: true, force: true }); await mkdir(path.join(home, "sink"), { recursive: true }); await mkdir(agent, { recursive: true });
await copyFile(path.join(rd, "home", "config.toml"), path.join(home, "config.toml")).catch(() => {});
Object.assign(process.env, { TASKUARY_SINK: "1", TASKUARY_SINK_DIR: path.join(home, "sink") });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), EDIT = " (edited in the replay)";
const NOT = /dismiss|reject|drop|discard|cancel|edit|later|skip|back|remove|copy|open|more|stop|undo|not|^no$|deny|decline|connect/i;
const put = (moment, answer) => async () => {
  for (const f of ["taskuary.db", "taskuary.db-wal", "taskuary.db-shm"]) await rm(path.join(home, f), { force: true });
  const r = spawnSync(py, [path.join(here, "..", "..", "tools", "realloop", "presses.py"), "snap", path.join(rd, "turns", moment), path.join(home, "taskuary.db")], { encoding: "utf8" });
  if (r.status) throw new Error(`the moment was not put in place: ${r.stderr.slice(-200)}`);
  await writeFile(path.join(home, "sink", "plan.json"), JSON.stringify({ outcome: answer === "fails" ? "fails" : "went" }));
};
const first = presses.moments.find((m) => m.presses.length);
if (!first) { console.log("press-record: nothing to press"); process.exit(0); }
await put(first.moment, "approve")();
const { startHarness } = await import("./harness.mjs");
const h = await startHarness({ capture: home, agentHome: agent });
const page = await h.newPage(); await page.setViewport({ width: 1400, height: 900, deviceScaleFactor: 1 });
page.on("dialog", (d) => d.accept().catch(() => {}));
// ── what the card is at one moment, read in the page ──
const sample = (tid, rid) => page.evaluate((tid, rid) => {
  const vp = document.querySelector(`[data-tq-task-page="${tid}"] .tq-aui-viewport`), c = vp?.querySelector(`[data-tq-review-card="${rid}"]`);
  if (!c) return { card: false, items: vp ? vp.querySelectorAll("[data-tq-item]").length : 0 };
  const b = c.getBoundingClientRect();
  const focus = [...c.querySelectorAll("textarea, input, button, [contenteditable=true], [tabindex]")].filter((x) => !x.disabled && x.tabIndex >= 0 && x.getBoundingClientRect().width > 0
    && !x.closest("[inert]") && !(x.matches("button") && /copy/i.test(x.getAttribute("data-tq-press") || x.innerText))).map((x) => x.tagName.toLowerCase() + (x.getAttribute("data-tq-press") ? `:${x.getAttribute("data-tq-press")}` : "") + (x.matches("button") ? ` "${x.innerText.trim().slice(0, 30)}"` : ""));
  return { card: true, state: c.getAttribute("data-tq-act-state"), w: Math.round(b.width), h: Math.round(b.height), focus, items: vp.querySelectorAll("[data-tq-item]").length };
}, tid, rid).catch(() => ({ card: false, items: 0, gone: true }));
const click = (tid, rid, pick) => page.evaluate((tid, rid, pick, NOTs) => {
  const c = document.querySelector(`[data-tq-task-page="${tid}"] [data-tq-review-card="${rid}"]`), NOT = new RegExp(NOTs, "i");
  const bs = [...(c?.querySelectorAll("[data-tq-press]") || [])].filter((b) => !b.disabled);
  const id = (b) => b.getAttribute("data-tq-press");
  const b = pick === "dismiss" ? bs.find((b) => /dismiss|reject|drop|^no$/i.test(id(b))) : bs.find((b) => id(b) === "approve") || bs.find((b) => !NOT.test(id(b)));
  if (!b) return false; b.scrollIntoView({ block: "center" }); b.click(); return b.getAttribute("data-tq-press");
}, tid, rid, pick, NOT.source);
const out = [];
try {
  const only = (process.env.PRESS_ONLY || "").split(",").filter(Boolean);
  for (const m of presses.moments) for (const p of m.presses.filter((x) => !x.skipped && (!only.length || only.includes(`${x.card}-${x.answer}`)))) {
    const name = `${p.card}-${p.answer}`, f = [], samples = [];
    await h.restart({ before: put(m.moment, p.answer) });
    // ...the cards kept ahead of it settled first, by the same press road (presses.py does the same): it is the one on his screen
    const api = (u, body) => fetch(`${h.fixtureApi}${u}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token }, body: body && JSON.stringify(body) }).then((r) => r.json()).catch(() => ({}));
    for (const r of ((await api("/api/reviews?status=pending")).data || []).filter((r) => r.TaskId === p.task && r.ReviewId < p.card)) await api(`/api/reviews/${r.ReviewId}/decide`, { verb: "reject" });
    await page.goto(`${h.ui}#task=${p.task}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector(`[data-tq-task-page="${p.task}"] [data-tq-review-card="${p.card}"]`, { timeout: 30000 }).catch(() => {});
    const rec = await record(page, path.join(work, name), { secs: 30, mb: 60 });
    const t0 = Date.now(); let pressed = null;
    while (Date.now() - t0 < 5000) {
      const at = Date.now() - t0;
      if (pressed === null && at > 500) {
        if (p.answer === "edit") await page.evaluate((tid, rid, e) => { const b = document.querySelector(`[data-tq-task-page="${tid}"] [data-tq-review-card="${rid}"] textarea`); if (b) { b.focus(); b.setSelectionRange(b.value.length, b.value.length); } }, p.task, p.card, EDIT).then(() => page.keyboard.type(EDIT));
        pressed = await click(p.task, p.card, p.answer === "dismiss" ? "dismiss" : "yes");
      }
      if (p.answer === "twice" && pressed && at > 2000 && !samples.some((s) => s.again)) samples.push({ at, again: await click(p.task, p.card, "yes") });
      samples.push({ at, ...await sample(p.task, p.card) }); await sleep(100);
    }
    await rec.stop({ sheet: 6 }).catch(() => {});
    const seen = samples.filter((s) => "card" in s);
    // ...a card whose press is not there on the page (a letter with no mailbox that sends: Connect first) is said, not scored
    const note = pressed ? "" : `no button for this answer on the page (it holds ${(seen.find((s) => s.card)?.focus || []).join(", ") || "nothing to press"})`;
    const firstAt = seen.findIndex((s) => s.card), goneAt = seen.findIndex((s, i) => i > firstAt && firstAt >= 0 && !s.card);
    if (goneAt > 0) f.push({ root: "press-record-vanish", said: `the card left the chat ${seen[goneAt].at} ms in` });
    const states = seen.filter((s) => s.card).map((s) => s.state).filter((s, i, a) => s !== a[i - 1]);
    if (states.some((s, i) => states.indexOf(s) < i)) f.push({ root: "press-record-flicker", said: `the card went ${states.join(" -> ")}` });
    const jumps = seen.filter((s, i) => s.card && seen[i - 1]?.card && s.state === seen[i - 1].state && (Math.abs(s.w - seen[i - 1].w) > 2 || Math.abs(s.h - seen[i - 1].h) > 2));
    if (jumps.length) f.push({ root: "press-record-jump", said: `the card changed size ${jumps.length} time(s) within one state` });
    if (seen.some((s, i) => i > 0 && seen[i - 1].items > 0 && s.items === 0)) f.push({ root: "press-record-gap", said: "the chat went blank for a beat" });
    const last = seen.at(-1);
    if (last?.card && last.state !== "waiting" && last.focus?.length) f.push({ root: "press-record-focus", said: `the settled card (${last.state}) still holds ${last.focus.join(", ")}` });
    out.push({ card: p.card, answer: p.answer, pressed, note, states, video: path.relative(rd, path.join(work, name)),
               findings: f.map((x) => ({ axis: "visuals", pillar: "ACTION CARDS", severity: "medium", source: "", by: "press-record", evidence: "", ...x, said: `${p.answer} on card ${p.card}: ${x.said}` })) });
    console.log(`press-record ${name}: ${pressed || "no press"} - ${states.join(" -> ")} - ${f.length} finding(s)`);
  }
} finally {
  await writeFile(path.join(rd, "press-record.json"), JSON.stringify({ presses: out, findings: out.flatMap((x) => x.findings) }, null, 1));
  await h.close();
}
