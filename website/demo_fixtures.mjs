// Freeze a running demo into a file the browser can serve on its own.
//
// taskuary.com/demo has no server behind it - it is the real React app with its API client
// swapped for a fixture (demoApi.js). The fixture is DUMPED from a real `taskuary --demo`
// instance rather than written by hand, so every shape is one the app actually produced: a
// hand-written fixture drifts the first time a field is renamed, and a demo that renders a
// blank page is worse than no demo.
//
//   TASKUARY_DEMO=1 TASKUARY_TOKEN=demo-record TASKUARY_HOME=$(mktemp -d) python -m uvicorn taskuary.server:app --port 7801
//   TASKUARY_TOKEN=demo-record node demo_fixtures.mjs http://127.0.0.1:7801 src/demoFixtures.json
import { writeFileSync } from "node:fs";

const BASE = process.argv[2] || "http://127.0.0.1:7801";
const OUT = process.argv[3] || new URL("./src/demoFixtures.json", import.meta.url).pathname.replace(/^\//, "");

// The local server seeds its owner token into the page it serves. Read that exactly as the real
// browser does, then authenticate every recorded API call; otherwise a secured demo records a
// plausible-looking file full of nulls.
const nativeFetch = globalThis.fetch;
const shell = await nativeFetch(BASE + "/").then((r) => r.text()).catch(() => "");
const tokenMatch = shell.match(/localStorage\.setItem\("taskuary_token",\s*("[^"]*")\)/);
let token = "";
try { token = tokenMatch ? JSON.parse(tokenMatch[1]) : ""; } catch { token = ""; }
// ...or, on a server that no longer seeds it into the page, the one it was started with (TASKUARY_TOKEN, as the browser tests start theirs)
token ||= process.env.TASKUARY_TOKEN || "";
const fetch = (input, init = {}) => nativeFetch(input, {
  ...init,
  headers: { ...Object.fromEntries(new Headers(init.headers || {})), ...(token ? { "X-Taskuary-Token": token } : {}) },
});

// Everything the app reads on a first look at each tab. Parameterised reads are recorded under
// the path the UI asks for, so the adapter can match on the same string.
const PATHS = [
  "/api/version", "/api/build", "/api/demo", "/api/owner", "/api/whoami", "/api/settings",
  "/api/setup", "/api/funnel", "/api/funnel/pile", "/api/concierge", "/api/concierge/chats",
  "/api/ingest/status", "/api/problems", "/api/runs/live",
  "/api/feed?limit=200", "/api/tasks?active=1", "/api/tasks",
  "/api/reviews", "/api/terminals", "/api/agents", "/api/ai/defaults", "/api/brains", "/api/cli/detect", "/api/cli/connections",
  "/api/connectors", "/api/sources", "/api/report-types", "/api/reports/last-runs",
  "/api/board/notes", "/api/hub", "/api/people", "/api/send-targets", "/api/memory", "/api/policies",
  "/api/calendar/today", "/api/audit/recent", "/api/semantic/metrics", "/api/soul/interview",
  "/api/voice/status", "/api/learned/graph", "/api/how-it-works",
];

const out = {};
for (const path of PATHS) {
  try {
    const r = await fetch(BASE + path);
    out[path.split("?")[0] === "/api/feed" ? "/api/feed" : path] = r.ok ? await r.json() : null;
  } catch (e) {
    out[path] = null;
    console.error(`skip ${path}: ${e.message}`);
  }
}

// the docs, and the per-task detail for everything on the board - the two things a visitor
// clicks into first
out["/api/doc"] = {};
const profileDocs = Object.entries(out["/api/agents"]?.config || {})
  .map(([name, config]) => config.rules_doc || name);
for (const name of new Set(["soul", "triage", "style", "counsel", "agent", "coding", "digest", "learned", ...profileDocs])) {
  const r = await fetch(`${BASE}/api/doc/${name}`).catch(() => null);
  out["/api/doc"][name] = r && r.ok ? await r.json() : { content: "" };
}
out["/api/tasks/detail"] = {};
for (const t of (out["/api/tasks"]?.data || [])) {
  const r = await fetch(`${BASE}/api/tasks/${t.TaskId}`).catch(() => null);
  if (r && r.ok) out["/api/tasks/detail"][t.TaskId] = await r.json();
  const a = await fetch(`${BASE}/api/tasks/${t.TaskId}/assistant`).catch(() => null);
  if (a && a.ok) out["/api/tasks/detail"][`${t.TaskId}:assistant`] = await a.json();
  // ...and its chat as the page draws it: the server's one list (conversation.items), a coding task's turns and every card's place in it
  const c = await fetch(`${BASE}/api/tasks/${t.TaskId}/conversation`).catch(() => null);
  if (c && c.ok) out["/api/tasks/detail"][`${t.TaskId}:conversation`] = await c.json();
  // ...and the pictures and PDFs its agent made, as data: addresses - the static demo has no server to fetch them from (taskOutputs.STATIC_OUTPUTS)
  const box = out["/api/tasks/detail"][`${t.TaskId}:assistant`];
  for (const o of (box?.outputs || []).filter((o) => /^(image\/|application\/pdf)/.test(o.content_type || "") && o.size < 400000)) {
    const f = await fetch(BASE + o.url).catch(() => null);
    if (!f || !f.ok) continue;
    o.url = `data:${o.content_type};base64,${Buffer.from(await f.arrayBuffer()).toString("base64")}`;
    (out["/api/task-outputs"] ||= {})[`${t.TaskId}/${o.path}`] = o.url;
  }
  const used = await fetch(`${BASE}/api/tasks/${t.TaskId}/ai-used`).catch(() => null);      // the task's "AI used" fold (aiusage.for_task)
  if (used && used.ok) out[`/api/tasks/${t.TaskId}/ai-used`] = await used.json();
  const diff = await fetch(`${BASE}/api/tasks/${t.TaskId}/diff`).catch(() => null);
  if (diff && diff.ok) out[`/api/tasks/${t.TaskId}/diff`] = await diff.json();
}
// Attachments, and the FILES themselves. The static demo has no server to serve
// /api/attachments/7 from, so every image rides in the recording as a data: URI - which is how
// a report's chart survives the trip. Non-images keep their url and simply do not resolve; a
// spreadsheet the visitor cannot download is a footnote, a chart that does not draw is a hole.
out["/api/messages/attachments"] = {};
out["/api/messages/one"] = {};
for (const row of (out["/api/feed"]?.data || [])) {
  // the panel reads the whole message for any row with no task behind it - a report, a filed
  // notice - and without this it got an empty object and drew a message with no id, which is
  // why a report's own chart never appeared next to it
  const one = await fetch(`${BASE}/api/messages/${row.MessageId}`).catch(() => null);
  if (one && one.ok) out["/api/messages/one"][row.MessageId] = await one.json();
  const r = await fetch(`${BASE}/api/messages/${row.MessageId}/attachments`).catch(() => null);
  if (!r || !r.ok) continue;
  const box = await r.json();
  if (!(box.data || []).length) continue;
  for (const a of box.data) {
    if (!a.is_image || !a.url) continue;
    const f = await fetch(BASE + a.url).catch(() => null);
    if (!f || !f.ok) continue;
    const type = f.headers.get("content-type") || a.content_type || "image/png";
    const b64 = Buffer.from(await f.arrayBuffer()).toString("base64");
    a.url = `data:${type.split(";")[0]};base64,${b64}`;
  }
  out["/api/messages/attachments"][row.MessageId] = box;
}

// every DASHBOARD as its card draws it (its spec and its last run's rows), and each report's newest run, which its Came from names -
// the built-in Taskuary at a glance every install has among them (store.SEEDED_REPORTS)
for (const s of (out["/api/sources"]?.data || []).filter((x) => x.Channel === "report")) {
  let cfg = {};
  try { cfg = JSON.parse(s.ConfigJson || "{}") || {}; } catch { cfg = {}; }
  if (cfg.type === "dashboard") {
    const r = await fetch(`${BASE}/api/dashboards/${s.SourceId}`).catch(() => null);
    if (r && r.ok) out[`/api/dashboards/${s.SourceId}`] = await r.json();
  }
  const runs = await fetch(`${BASE}/api/reports/${s.SourceId}/runs?limit=1`).catch(() => null);
  if (runs && runs.ok) out[`/api/reports/${s.SourceId}/runs?limit=1`] = await runs.json();
}

// what a replayed coding session had said by the time we looked
out["/api/terminals/scrollback"] = {};
for (const s of (out["/api/terminals"]?.data || out["/api/terminals"] || [])) {
  const r = await fetch(`${BASE}/api/terminals/${s.sid}?tail=400`).catch(() => null);
  if (r && r.ok) out["/api/terminals/scrollback"][s.sid] = await r.json();
}

// The recording is made on somebody's machine, and /api/cli/detect and the setup panel read that
// machine: its user folder, its CLI paths. The demo's owner is Dana Whitfield, so the paths are
// hers - a real user name on an invented page is the one thing the demo must never carry.
let text = JSON.stringify(out, null, 1);
if (!out["/api/version"]) {
  throw new Error("demo server API was unavailable or unauthenticated; refusing to overwrite the fixture");
}
// inside JSON every backslash is doubled - and doubled again in a JSON string held inside one (a dashboard's config, a file's row), so the
// Windows pattern takes any run of them: the plain escape alone left the recorder's own user name in three such paths
text = text.replace(/C:((?:\\\\)+)Users\1[^\\"]+\1/g, "C:$1Users$1dana$1");
text = text.replace(/\/home\/[^/"]+\//g, "/home/dana/").replace(/\/Users\/[^/"]+\//g, "/Users/dana/");
writeFileSync(OUT, text);
console.error(`wrote ${OUT}: ${Object.keys(out).length} recordings, ${(JSON.stringify(out).length / 1024).toFixed(0)}KB`);
