// Throwaway: the Agent board with a card of every kind, and a task row picked and not. node browser/look-board.mjs <out> <old|new> <light|dark>
import { mkdir, writeFile } from "node:fs/promises"; import path from "node:path"; const { startHarness } = await import("./harness.mjs");
const OUT = path.resolve(process.argv[2]), NAME = process.argv[3], theme = process.argv[4], sleep = (ms) => new Promise((r) => setTimeout(r, ms)); await mkdir(OUT, { recursive: true });
const ago = (m) => new Date(Date.now() - m * 60000).toISOString().slice(0, 19).replace("T", " "), now = () => Date.now() / 1000, iso = (sec) => new Date(Date.now() - sec * 1000).toISOString();
const S = (key, word, column, role) => ({ key, word, column, mark: { queued: "⏳", working: "⚙️", blocked: "👋", saved: "💾", stopped: "⏹", held: "🔒", start_failed: "⚠️", approve: "🏁", agentdone: "✅", closed: "✅" }[key] || "", working: key === "working" });
let id = 200; const T = (Title, Kind, State, more = {}) => { id += 1; return { TaskId: id, ref: `TQ-${id}`, Title, Kind, Status: State.key === "closed" ? "done" : "open", Priority: "regular", Assignee: Kind === "coding" ? "agent:coding" : "agent:assistant", Source: "email", CreatedAt: ago(130), UpdatedAt: new Date().toISOString(), ClosedAt: null, State, HadAgent: true, OnWorkToday: true, Waiting: 0, ...more }; };
const tasks = [
  T("Reconcile the August ledger export", "general", S("queued", "waiting to start", "queued"), { Queued: { state: "queued", wait: "capacity", value: 0.9 }, CreatedAt: ago(4) }),
  T("Nightly import skips two sites", "coding", S("start_failed", "couldn't start", "queued"), { Source: "github", Queued: { state: "failed", lastError: "the checkout northwind/importers was not found", value: 0.6 }, CreatedAt: ago(26) }),
  T("Quote for the Harbor Street lease", "general", S("held", "trust required", "queued"), { Source: "gmail", CreatedAt: ago(51) }),
  T("Census sync fails when a site has no manager", "coding", S("working", "agent working", "working"), { Source: "github", RunStatus: "running", Session: {}, CreatedAt: ago(180) }),
  T("Compare three phone plans for the field team", "general", S("working", "agent working", "working"), { Source: "own", RunStatus: "running", Session: {}, CreatedAt: ago(9) }),
  T("Add a due date to the invoice list", "coding", S("working", "agent working", "working"), { Source: "teams", RunStatus: "running", Session: {}, Waiting: 2, CreatedAt: ago(65) }),
  T("Move the export to the new folder", "coding", S("blocked", "waiting for your input", "blocked"), { Source: "github", RunStatus: "running", Session: {}, CreatedAt: ago(95) }),
  T("Draft the welcome note for new starters", "general", S("blocked", "waiting for your input", "blocked"), { Source: "slack", RunStatus: "running", Session: {}, CreatedAt: ago(40) }),
  T("Tidy the shared price sheet", "coding", S("saved", "stopped and saved", "left"), { RunStatus: "stopped", HandoverNote: "HANDOVER NOTE\nfound: two price tabs\ndid: merged one\nnext: merge the other", CreatedAt: ago(1500) }),
  T("Rename the old report columns", "coding", S("stopped", "agent stopped", "left"), { Source: "github", RunStatus: "error", CreatedAt: ago(700) }),
  T("Reply to Dana about Thursday's visit", "general", S("approve", "ready to send", "agentdone"), { Source: "outlook", ReviewStatus: "pending", ReviewKind: "draft", CreatedAt: ago(75) }),
  T("Weekly spend by site", "general", S("agentdone", "agent finished", "agentdone"), { Source: "report", SearchSources: "Spend by site, weekly", CreatedAt: ago(300) }),
  T("Morning summary for the ops channel", "general", S("closed", "done", "agentdone"), { Source: "slack", Skill: { title: "Morning summary", uses: ["Slack"] }, CreatedAt: ago(420) }),
];
const by = (n) => tasks.find((t) => t.Title.startsWith(n)).TaskId, R = (n, more) => ({ RunId: null, TaskId: by(n), AgentName: "coding", kind: "session", StartedAt: ago(12), idle: 1, waiting: false, asking: false, request: null, state: null, line: null, files: [], tail: [], said: "", cli: "codex", work: null, ...more });
const runs = () => [
  R("Census", { work: { tool: { name: "Edit", target: "importers/census_sync.py", at: iso(8) }, todos: [{ text: "Find the failing row", status: "done" }, { text: "Skip a site with no manager", status: "now" }, { text: "Run the tests", status: "todo" }], n_done: 1, n_todos: 3, files: [{ path: "importers/census_sync.py", n: 3, last: iso(8) }, { path: "tests/test_census.py", n: 1, last: iso(900) }] } }),
  R("Compare", { cli: "claude", AgentName: "assistant", mode: "assistant", said: "Two of the three include roaming. I'm checking the price per line for 14 people.", StartedAt: ago(6) }),
  R("Add a due", { cli: "claude", tail: ["→ Read: InvoiceList.jsx", "The date is already in the row, so I only need a column."], StartedAt: ago(48) }),
  R("Move the", { waiting: true, state: "approval", idle: 300, request: { kind: "approval_needed", text: "git push origin export-folder" }, work: { n_done: 2, n_todos: 2, todos: [], files: [{ path: "export/paths.py", n: 2, last: iso(400) }] }, StartedAt: ago(31) }),
  R("Draft the", { cli: "claude", AgentName: "assistant", mode: "assistant", waiting: true, state: "asking", idle: 200, request: { kind: "input_needed", text: "?" }, said: "Should the note mention the parking pass?", StartedAt: ago(22) }),
];
const h = await startHarness(), log = [];
const cut = () => [...document.querySelectorAll("[data-tq-board-task]")].map((c) => { const small = [...c.querySelectorAll("*")].filter((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 10.9).map((e) => `${e.textContent.slice(0, 20)} ${getComputedStyle(e).fontSize}`);
  const w = c.querySelector("[data-tq-board-who]"), over = [...c.querySelectorAll("*")].filter((e) => e.getBoundingClientRect().right > c.getBoundingClientRect().right + 1).length; return `${c.offsetHeight}px ${JSON.stringify(c.innerText.replace(/\n+/g, " | ").slice(0, 200))}${small.length ? ` SMALL ${[...new Set(small)].join("; ")}` : ""}${w && w.scrollWidth > w.clientWidth + 1 ? " WHOCUT" : ""}${over ? ` OVER ${over}` : ""}`; });
try { for (const [w, H, d] of [[1440, 1000, 2], [1920, 1080, 1], [390, 3200, 2]]) {
  const page = await h.newPage(); page.on("pageerror", (e) => /localStorage/.test(e.message) || log.push(`pageerror ${e.message}`)); await page.setViewport({ width: w, height: H, deviceScaleFactor: d }); await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
  await page.evaluateOnNewDocument(() => { const J = JSON.parse; JSON.parse = (t, r) => { const v = J(t, r); if (v && typeof v === "object" && "developer_mode" in v) v.developer_mode = true; return v; };
    const P = XMLHttpRequest.prototype, open = P.open; P.open = function (m, u, ...a) { this.__u = String(u); return open.call(this, m, u, ...a); };
    for (const k of ["responseText", "response"]) { const d = Object.getOwnPropertyDescriptor(P, k); Object.defineProperty(P, k, { ...d, get() { const m = window.__mock, u = this.__u || ""; if (m && this.readyState === 4) { if (/\/api\/runs\/live/.test(u)) return m.runs; if (/\/api\/tasks\?(.*&)?active=/.test(u)) return m.tasks; } return d.get.call(this); } }); } });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-chat-body", { timeout: 60000 }); await sleep(2500);
  // ...the Tasks list first, with the app's own rows: every row's place with one picked, then with another
  if (false) { await page.evaluate(() => { location.hash = "#tasks"; }); await sleep(3000);
    const at = () => page.evaluate(() => [...document.querySelectorAll("[data-tq-task-row]")].map((r) => { const t = r.querySelector("p,span"), b = r.getBoundingClientRect(), x = t.getBoundingClientRect(); return [b.top, b.height, x.left].map((n) => +n.toFixed(2)); }));
    const rows = await page.$$("[data-tq-task-row]"); log.push(`## ${w} task rows ${rows.length}`);
    if (rows.length > 3) { await rows[1].click(); await sleep(1500); const a = await at(); await page.screenshot({ path: path.join(OUT, `b-tasks-${w}-${theme}-${NAME}.png`), captureBeyondViewport: false }); const again = await page.$$("[data-tq-task-row]"); await again[2].click(); await sleep(1500); const b = await at();
      a.slice(0, 5).forEach((r, i) => log.push(`row ${i}: ${JSON.stringify(r)} -> ${JSON.stringify(b[i])}${JSON.stringify(r) === JSON.stringify(b[i]) ? " same" : " MOVED"}`)); } }
  await page.evaluateOnNewDocument((m) => { window.__mock = m; }, { runs: JSON.stringify({ data: runs() }), tasks: JSON.stringify({ data: tasks }) });
  await page.goto(h.ui, { waitUntil: "domcontentloaded" }); await page.waitForSelector(".tq-chat-body", { timeout: 60000 }); await sleep(2500);
  await page.evaluate(() => { location.hash = "#board"; }); await page.waitForSelector("[data-tq-board-task]", { timeout: 20000 }); await sleep(9000);
  await page.screenshot({ path: path.join(OUT, `b-board-${w}-${theme}-${NAME}.png`), captureBeyondViewport: false }); log.push(`## ${w} board`, ...(await page.evaluate(cut)).filter((l) => NAME === "new")); await page.close(); } } catch (e) { log.push(`FAILED ${e.stack}`); } finally { await writeFile(path.join(OUT, `log-b-${NAME}-${theme}.txt`), log.join("\n") + "\n"); console.log(log.join("\n")); await h.close(); }
