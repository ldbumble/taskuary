// THE FOLD WALK, ON THE REAL PAGE (the owner, 2026-12-02: "check that walking through agent like the same script as the post thing and make sure
// it all works and status is okay, card says the same thing, no cards on top of each other, no typing above cards or below cards while waiting
// on you"). Not a test: nothing here runs in CI.   cd website && ROAD=cli|acp node browser/fold-walk.mjs <out folder>
// A scratch app with the stand-in CLI as `claude` on ROAD (fixture_walk.py); his lines typed in the page start and steer its agent; each turn
// is answered here (fake_director.py), and while it is at work the walk makes the agent's own calls through the real doors (/api/mcp, the
// CLI's hook). Each scene recorded (recorder.mjs) and shot at every step, and every painted frame read (queue-rec.mjs's watch):
//   a  an email card: the rail row and the header say the same, a hand not a ring; nothing of the agent's after it; Send -> the card's words
//      are what the call was told; the status moves on
//   b  two cards raised at once: one waits, never two; the second comes at the foot once the first is settled
//   c  a post on three networks: one posted, one dismissed, the last fails -> one answer to the call, no wake
//   d  a held shell command while the turn is at work -> the hand, not the ring
//   e  his line while a card waits -> the card greys for good, nothing ran, the call is told no once; nothing drawn above his line
//   f  a question answered by typing -> the call gets his answer once
//   g  Stop mid-turn -> one "You stopped the agent", not working
import path from "node:path";
import { mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync, existsSync } from "node:fs";
import { startHarness } from "./harness.mjs";
import { record } from "./recorder.mjs";

const OUT = path.resolve(process.argv[2] || "fold-walk-out"), ROAD = process.env.ROAD || "cli", ONLY = process.env.ONLY || "abcdefg";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const bin = path.join(OUT, "bin"), dir = path.join(OUT, `director-${ROAD}`);
for (const d of [OUT, bin, dir]) mkdirSync(d, { recursive: true });
for (const f of readdirSync(dir)) rmSync(path.join(dir, f), { force: true });
writeFileSync(path.join(bin, "claude.cmd"), "@echo off\r\nrem stand-in: fixture_walk.py runs tests/fake_claude.py for this name\r\n");
Object.assign(process.env, { TASKUARY_FIXTURE_WALK: "1", FAKE_DIRECTOR_WAIT: "900", FAKE_CLAUDE_SPAWN: "0.3", FAKE_CLAUDE_THINK: "0.1", FAKE_CLAUDE_TPS: "3000",
  FAKE_ACP_STEER: "1" });

const h = await startHarness({ fresh: true, bin });
writeFileSync(path.join(h.home, ".fake-director"), dir);
const api = (p, body, hdr = {}) => fetch(`${h.fixtureApi}${p}`, { method: body ? "POST" : "GET",
  headers: { "Content-Type": "application/json", "X-Taskuary-Token": h.token, ...hdr }, body: body && JSON.stringify(body) }).then((r) => r.json());
const said = [], verdicts = {};
const log = (s) => { said.push(s); console.log(s); };
const check = (scene, ok, what) => { (verdicts[scene] ||= []).push(`${ok ? "ok  " : "FAIL"} ${what}`); log(`  ${scene} ${ok ? "ok  " : "FAIL"} ${what}`); return ok; };

// ── the director: a turn's prompt, found by the marker his line carries; its answer written when the scene says ──
const answered = new Set();
const turnOf = async (mark, secs = 90) => {
  for (const end = Date.now() + secs * 1000; Date.now() < end; await sleep(150))
    for (const f of readdirSync(dir)) { const m = f.match(/^(\d+)\.in$/); if (!m || answered.has(m[1])) continue;
      const p = readFileSync(path.join(dir, f), "utf8"); if (!mark || p.includes(mark)) return { k: m[1], prompt: p }; }
  return null;
};
const answer = (t, text) => { if (!t) return; answered.add(t.k); writeFileSync(path.join(dir, `${t.k}.out`), text); };
const turnsSince = (n) => readdirSync(dir).filter((f) => /^\d+\.in$/.test(f) && +f.split(".")[0] >= n);
const nIn = () => readdirSync(dir).filter((f) => /^\d+\.in$/.test(f)).length;
// ...the agent's own tool call, through the door its session reaches: a promise of what the call was told (a card's call waits for his press)
let rpc = 0;
const tool = (tid, hdr, name, args) => api(`/api/mcp?task=${tid}`, { jsonrpc: "2.0", id: ++rpc, method: "tools/call", params: { name, arguments: args } }, hdr)
  .then((r) => r.error ? `ERROR ${r.error.message}` : `${r.result?.isError ? "ERROR " : ""}${r.result?.content?.[0]?.text || ""}`);

try {
  await api("/api/setup/first-run/ai", { name: "claude" }); await api("/api/setup/dismiss", { dismissed: true });
  await api("/api/fixture/outbox", {}); log(`road: ${JSON.stringify(await api("/api/fixture/walk/road", { road: ROAD }))}`);
  const page = await h.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.setViewport({ width: 1440, height: 1000 });

  // ── what the page shows: the task's rail row and header, its cards, what stands after a waiting card, his last line ──
  const look = (tid) => page.evaluate((tid) => {
    const P = document.querySelector("[data-tq-task-page]") || document;
    const rail = document.querySelector(`[data-tq-rail] .tq-pile-row[data-tq-tid="${tid}"] [data-tq-status]`);
    const pill = P.querySelector("[data-tq-status-pill]");
    // ...a card with tabs is one card: its tabs not shown (inert) and a row inside another card are not cards of their own (chatStream.comeForward)
    const cards = [...P.querySelectorAll("[data-tq-review-card], [data-tq-held-steps], [data-tq-passed], [data-tq-past-card]")]
      .filter((c) => !c.closest("[inert]") && !c.parentElement?.closest("[data-tq-review-card], [data-tq-held-steps], [data-tq-passed], [data-tq-past-card]"));
    const waits = cards.filter((c) => c.matches('[data-tq-act-state="waiting"]') || c.querySelector('[data-tq-act-state="waiting"]'));
    const w = waits.at(-1), after = [];
    if (w) for (const x of P.querySelectorAll(".tq-aui-agent, [data-tq-working], .tq-aui-thinking")) {
      if (x.contains(w) || w.contains(x)) continue;
      if (w.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING && x.innerText.trim() + x.className) after.push((x.innerText.trim() || x.className).slice(0, 80));
    }
    const mine = [...P.querySelectorAll(".tq-aui-user")].pop();
    return { rail: rail ? { key: rail.dataset.tqStatus, label: rail.getAttribute("aria-label"), spins: rail.hasAttribute("data-tq-working"), badge: rail.querySelector(".badge")?.innerText || "" } : null,
      head: pill ? { key: pill.dataset.tqStatusPill, word: pill.querySelector(".word")?.innerText || "", mark: pill.querySelector(".mark")?.innerText || "", spins: !!pill.querySelector("[data-tq-working]") } : null,
      cards: cards.length, waiting: waits.length, cardText: cards.at(-1)?.innerText || "", after, afterTexts: [...P.querySelectorAll("[data-tq-after]")].map((x) => x.innerText.trim()),
      states: cards.map((c) => c.dataset.tqActState || c.dataset.tqPastCard || c.querySelector("[data-tq-act-state]")?.dataset.tqActState || "?"),
      stopped: (P.innerText.match(/You stopped the agent/g) || []).length, mineLast: mine ? mine.innerText.trim().slice(0, 80) : "",
      rowsAboveMine: mine ? [...P.querySelectorAll("[data-tq-item]")].filter((x) => mine.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_PRECEDING).length : 0 };
  }, String(tid));
  // ...every painted frame: two waiting at once, an agent element after a waiting card, the row count going down
  // ...one watcher at a time: each scene's bumps the generation, and an older loop stops at its next frame
  const watch = () => page.evaluate(() => { window.__f = []; const t0 = performance.now(), gen = (window.__g = (window.__g || 0) + 1); const tick = () => {
    if (gen !== window.__g) return;
    const P = document.querySelector("[data-tq-task-page]"); if (!P) return requestAnimationFrame(tick);
    const waits = [...P.querySelectorAll('[data-tq-act-state="waiting"]')].filter((x) => !x.closest("[inert]") && !x.parentElement.closest('[data-tq-review-card]'));
    const w = waits.at(-1); let after = 0;
    if (w) for (const x of P.querySelectorAll(".tq-aui-agent, .tq-aui-thinking")) if (!x.contains(w) && w.compareDocumentPosition(x) & 4 && (x.innerText.trim() || x.matches(".tq-aui-thinking"))) after++;
    window.__f.push([Math.round(performance.now() - t0), waits.length, after, P.querySelectorAll("[data-tq-item]").length, Math.round(P.scrollHeight)]);
    if (window.__f.length < 8000) requestAnimationFrame(() => setTimeout(tick, 0)); }; requestAnimationFrame(tick); });
  const frames = async (scene) => {
    const f = await page.evaluate(() => window.__f || []); writeFileSync(path.join(OUT, `${ROAD}-${scene}-frames.json`), JSON.stringify(f));
    const two = f.filter((x) => x[1] > 1).length, after = f.filter((x) => x[2] > 0).length, rows = f.map((x) => x[3]), down = rows.filter((x, i) => i && x < rows[i - 1]).length;
    check(scene, two === 0, `frames: ${f.length}; with two cards waiting: ${two}`);
    check(scene, after === 0, `frames with an agent element after a waiting card: ${after}`);
    log(`  ${scene}    frames where the chat lost a row: ${down}`);
  };
  const shot = (scene, n, what) => page.screenshot({ path: path.join(OUT, `${ROAD}-${scene}${n}-${what}.png`) });
  const status = async (scene, tid, want, what) => {
    let L; for (let i = 0; i < 30; i++) { L = await look(tid); if (L.rail && L.head && L.rail.key === L.head.key && want(L)) break; await sleep(300); }
    check(scene, !!L.rail && !!L.head && L.rail.key === L.head.key, `rail ${L.rail?.key}${L.rail?.badge ? ` ${L.rail.badge}` : ""}${L.rail?.spins ? " (ring)" : ""} == header ${L.head?.key} ${L.head?.mark || ""} "${L.head?.word}"`);
    check(scene, want(L), `${what} (rail ${L.rail?.key}/${L.rail?.label}, header ${L.head?.key}/${L.head?.word})`);
    return L;
  };
  const needsYou = (L) => !L.rail?.spins && !L.head?.spins && L.rail?.badge === "👋" && L.head?.mark === "👋";
  const notWorking = (L) => !L.rail?.spins && !L.head?.spins && L.rail?.key !== "working";
  const type = async (text) => { const box = await page.waitForSelector('[placeholder^="Message the agent"], [placeholder^="Answer"], textarea.tq-aui-input', { visible: true, timeout: 30000 });
    await box.click(); await page.keyboard.type(text); await page.keyboard.press("Enter"); };
  const press = (re) => page.evaluate((src) => {
    const c = [...document.querySelectorAll('[data-tq-task-page] [data-tq-act-state="waiting"]')].pop();
    const pane = c?.querySelector("[data-tq-line-pane]:not([inert])") || c;
    const b = [...(pane?.querySelectorAll("button") || [])].find((x) => new RegExp(src).test(x.innerText.trim()) && !x.disabled);
    if (!b) return `no button (${[...(pane?.querySelectorAll("button") || [])].map((x) => x.innerText.trim()).join(" | ")})`; b.click(); return b.innerText.trim(); }, re.source);
  // ...a scene: its task, the page on it, his first line typed, the recording; `run` does the rest and answers its turns
  const scene = async (id, title, line, run) => {
    if (!ONLY.includes(id)) return;
    log(`\n── ${id}: ${title}`);
    const { taskId: tid, headers } = await api("/api/fixture/walk/task", { title });
    await page.goto(`${h.ui}/#task=${tid}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("[data-tq-task-page]", { visible: true, timeout: 90000 }); await sleep(1500);
    const rec = await record(page, path.join(OUT, `${ROAD}-video-${id}`), { secs: 120, mb: 120 });
    await watch();
    try {
      await type(line);
      const t = await turnOf(`[${id.toUpperCase()}]`);
      if (!check(id, !!t, "his line started a turn")) return;
      await run({ tid, call: (n, a) => tool(tid, headers, n, a), t });
    } catch (e) { check(id, false, `stopped: ${e.message}`); }
    finally { await frames(id); await rec.stop({ sheet: 12 }); }
  };
  const until = async (f, secs = 20) => { for (const end = Date.now() + secs * 1000; Date.now() < end; await sleep(200)) { const v = await f(); if (v) return v; } return null; };
  const email = (n) => ({ kind: "email", to: ["erin@northwind.example"], subject: `Vendor plans ${n}`, text: `Hi Erin, the vendor plans are attached (${n}). Alex` });

  await scene("a", "Email Erin the vendor plans", "Email Erin the vendor plans [A]", async ({ tid, call, t }) => {
    const told = call("propose", email("one"));
    await until(async () => (await look(tid)).waiting === 1, 30); await sleep(1200); await shot("a", 1, "card-waits");
    await status("a", tid, needsYou, "needs you: a hand, not a ring");
    const L = await look(tid); check("a", L.after.length === 0, `nothing of the agent's after the card (${L.after.join(" | ") || "none"})`);
    log(`  a    press: ${await press(/^Send/)}`);
    const got = await Promise.race([told, sleep(30000).then(() => "(no answer in 30 s)")]); await sleep(1500); await shot("a", 2, "sent");
    const L2 = await look(tid);
    log(`  a    the call was told: ${got.slice(0, 300)}`); log(`  a    the card says: ${L2.afterTexts.join(" | ")}`);
    // ...the same fact both ways: what went and to whom (the card draws its mark and the address; the call is told it in a sentence)
    const said = L2.afterTexts.join(" "), to = "erin@northwind.example";
    check("a", /Sent/.test(said) && /Sent the email/.test(got) && got.includes(to) && (L2.cardText || "").includes(to), `the card and the call say the same: sent, to ${to || "?"}`);
    answer(t, "Sent it to Erin."); await sleep(4000); await shot("a", 3, "turn-ended");
    await status("a", tid, (L) => !L.rail?.spins && !["blocked", "asked"].includes(L.rail?.key), "moved on from needs-you");
  });

  await scene("b", "Two letters, one after the other", "Write Erin and then Gail about the plans [B]", async ({ tid, call, t }) => {
    // ...two calls a beat apart, the first raised first (calls at the same instant land in either order - the queue holds whichever is second)
    const one = call("propose", email("for Erin")); await sleep(1500);
    const two = call("propose", { ...email("for Gail"), to: ["gail@northwind.example"] });
    await sleep(4000); await shot("b", 1, "first-waits");
    const L = await look(tid);
    check("b", L.waiting === 1, `one card waits, never two (${L.waiting} waiting, ${L.cards} drawn)`);
    log(`  b    press: ${await press(/^Dismiss|^Don.t send/)}`); await sleep(4000); await shot("b", 2, "second-at-foot");
    const L2 = await look(tid);
    check("b", L2.waiting === 1 && L2.cards === 2, `after the first is settled the second waits at the foot (${L2.waiting} waiting, ${L2.cards} drawn, states ${L2.states})`);
    log(`  b    first call told: ${(await Promise.race([one, sleep(5000).then(() => "(none)")])).slice(0, 200)}`);
    log(`  b    press: ${await press(/^Send/)}`); log(`  b    second call told: ${(await Promise.race([two, sleep(20000).then(() => "(none)")])).slice(0, 200)}`);
    answer(t, "Both are settled."); await sleep(3000); await shot("b", 3, "done");
  });

  await scene("c", "Announce the export fix", "Post the export fix on X, LinkedIn and Reddit [C]", async ({ tid, call, t }) => {
    await api("/api/fixture/walk/networks", { connect: ["x", "linkedin", "reddit"], refuses: "reddit_post" });
    const before = nIn();
    const told = call("propose", { kind: "post", networks: [{ network: "x", text: "We shipped the ledger export - totals now round to cents." },
      { network: "linkedin", text: "The ledger export now rounds totals to cents." },
      { network: "reddit", text: "Totals in the ledger export now round to cents.", title: "Ledger export: totals round to cents", subreddit: "accounting" }] });
    await until(async () => (await look(tid)).waiting === 1, 30); await sleep(1200); await shot("c", 1, "three-tabs");
    const tabs = () => page.evaluate(() => [...document.querySelectorAll("[data-tq-task-page] [data-tq-line-tab]")].map((x) => `${x.innerText.trim()}:${x.dataset.tqTabState}`).join(", "));
    log(`  c    tabs: ${await tabs()}`);
    log(`  c    press: ${await press(/^Post/)}`); await sleep(3000); await shot("c", 2, "one-posted");
    let L = await look(tid); log(`  c    tabs: ${await tabs()}`);
    check("c", L.after.length === 0, `no agent line under the waiting card (${L.after.join(" | ") || "none"})`);
    log(`  c    press: ${await press(/^Dismiss|^Don.t post|^Skip/)}`); await sleep(3000); await shot("c", 3, "one-dismissed"); log(`  c    tabs: ${await tabs()}`);
    log(`  c    press: ${await press(/^Post/)}`); await sleep(4000); await shot("c", 4, "last-failed"); log(`  c    tabs: ${await tabs()}`);
    const got = await Promise.race([told, sleep(20000).then(() => "(no answer)")]);
    log(`  c    the call was told: ${got.slice(0, 400)}`);
    check("c", !/^\(no answer/.test(got), "the call got one answer once every tab settled");
    await sleep(3000); check("c", turnsSince(+t.k + 1).length === 0 && nIn() === before, `no wake beside the call's answer (${nIn() - before} new turns)`);
    answer(t, "X is posted; LinkedIn was dismissed; Reddit refused - its card says why."); await sleep(3000); await shot("c", 5, "turn-ended");
  });

  await scene("d", "Push the ledger fix", "Force-push the ledger fix to master [D]", async ({ tid, t }) => {
    const st = await api("/api/fixture/walk/state", { taskId: tid });
    const held = api(`/api/hooks/claude/browser?sid=${encodeURIComponent(st.sid || "")}&task=${tid}`, { hook_event_name: "PreToolUse", session_id: st.sid || "",
      tool_name: "Bash", tool_input: { command: "git push --force origin master", description: "Push the fix" }, cwd: st.cwd || "" }, st.headers);
    await until(async () => (await look(tid)).waiting === 1, 30); await sleep(1200); await shot("d", 1, "held-command");
    await status("d", tid, needsYou, "a held command while the turn works: a hand, not a ring");
    const L = await look(tid); check("d", L.after.length === 0, `nothing of the agent's after the card (${L.after.join(" | ") || "none"})`);
    log(`  d    press: ${await press(/^Dismiss|^Don.t/)}`);
    log(`  d    the hook answered: ${JSON.stringify(await Promise.race([held, sleep(20000).then(() => "(none)")])).slice(0, 300)}`);
    await sleep(1500); await shot("d", 2, "dismissed");
    answer(t, "Left the push for you."); await sleep(3000); await shot("d", 3, "turn-ended");
  });

  await scene("e", "Email Erin the totals", "Email Erin the October totals [E]", async ({ tid, call, t }) => {
    const told = call("propose", email("October totals"));
    await until(async () => (await look(tid)).waiting === 1, 30); await sleep(1200); await shot("e", 1, "card-waits");
    const sent0 = await api("/api/fixture/walk/sent", {});
    await type("Hold that - the numbers changed [E2]"); await sleep(3000); await shot("e", 2, "his-line");
    const L = await look(tid);
    check("e", L.waiting === 0, `the card greyed: none waits (states ${L.states})`);
    check("e", /numbers changed/.test(L.mineLast), `his line is his last line (${L.mineLast})`);
    const got = await Promise.race([told, sleep(15000).then(() => "(no answer)")]);
    log(`  e    the call was told: ${got.slice(0, 300)}`);
    check("e", !/^\(no answer/.test(got), "the call was told no once");
    const sent1 = await api("/api/fixture/walk/sent", {}); check("e", sent1.n === sent0.n, `no press ran (${sent1.n - sent0.n} sent)`);
    const rows0 = L.rowsAboveMine; answer(t, "Held - tell me the new numbers."); await sleep(4000);
    const L2 = await look(tid); check("e", L2.rowsAboveMine === rows0, `nothing drawn above his line (${rows0} -> ${L2.rowsAboveMine} rows above it)`);
    const t2 = await turnOf("[E2]", 5); if (t2) { log("  e    his line began its own turn"); answer(t2, "Holding it."); }
    await sleep(2000); await shot("e", 3, "after");
  });

  await scene("f", "Which plan to send", "Send Gail the plan she picked [F]", async ({ tid, call, t }) => {
    const told = call("ask_owner", { questions: [{ question: "Which plan did Gail pick?", choices: ["Basic", "Plus"] }] });
    await until(async () => (await look(tid)).waiting === 1, 30); await sleep(1200); await shot("f", 1, "question");
    await status("f", tid, needsYou, "a question: needs you");
    const before = nIn();
    await type("Plus, the yearly one [F2]");
    const got = await Promise.race([told, sleep(20000).then(() => "(no answer)")]); await sleep(3000); await shot("f", 2, "answered");
    log(`  f    the call was told: ${got.slice(0, 300)}`);
    check("f", /Plus, the yearly one/.test(got), "his typed answer is the call's answer");
    const extra = turnsSince(0).map((f) => readFileSync(path.join(dir, f), "utf8")).filter((p, i) => i >= before && p.includes("[F2]"));
    check("f", extra.length === 0, `his answer reached the agent once (${extra.length} more turns carried it)`);
    answer(t, "Sending Gail the Plus plan."); await sleep(3000); await shot("f", 3, "turn-ended");
  });

  await scene("g", "Pull the October export", "Pull the October export [G]", async ({ tid, t }) => {
    await sleep(1500); await shot("g", 1, "working");
    const b = await page.$("[data-tq-stop-run]"); check("g", !!b, "a Stop is drawn on the turn at work");
    if (b) await b.click();
    await sleep(4000); await shot("g", 2, "stopped");
    const L = await look(tid);
    check("g", L.stopped === 1, `one "You stopped the agent" (${L.stopped})`);
    await status("g", tid, notWorking, "not working");
    answer(t, "(stopped)"); await sleep(3000); const L2 = await look(tid);
    check("g", L2.stopped === 1, `still one after its turn let go (${L2.stopped})`); await shot("g", 3, "after");
  });
  log(`\npage errors: ${errors.length ? errors.slice(0, 10).join(" || ") : "none"}`);
} catch (e) { log(`STOPPED: ${e.stack || e.message}`); } finally {
  for (const f of readdirSync(dir)) { const m = f.match(/^(\d+)\.in$/); if (m && !existsSync(path.join(dir, `${m[1]}.out`))) writeFileSync(path.join(dir, `${m[1]}.out`), "Ok."); }
  const sum = Object.entries(verdicts).map(([k, v]) => `${k}: ${v.some((x) => x.startsWith("FAIL")) ? "FAIL" : "pass"}\n  ${v.join("\n  ")}`).join("\n");
  writeFileSync(path.join(OUT, `${ROAD}-README.txt`), `${said.join("\n")}\n\nVERDICTS (${ROAD})\n${sum}\n`);
  console.log(`\nVERDICTS (${ROAD})\n${sum}`);
  await h.close();
}
