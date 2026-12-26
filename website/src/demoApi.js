// taskuary.com/demo: the real app, with nothing behind it.
//
// Not a mock-up and not a video - the same React application, the same components, the same
// screens, served as static files with its API client swapped for this. Every response comes
// from a recording of a real `taskuary --demo` instance (demoFixtures.json, dumped by
// demo_fixtures.mjs), so the shapes are ones the app actually produced rather than ones
// somebody hand-wrote and let rot.
//
// It has to be USABLE, not just visible: a demo where every click fails is a screenshot with
// extra steps. So writes are applied to the recording in memory - file a message and it moves,
// make a task and it appears, ask the assistant and it answers - and none of it survives a
// reload, which is exactly what a visitor expects of a demo.
import FIXTURES from "./demoFixtures.json";
import schema from "../../taskuary/settings_schema.json";
import { hint, label } from "./buttons.js";
import { track } from "./demoTrack";
import { demoTerminalRecording } from "./demoTerminal.js";
import { BAKERY, DEMO_ASSISTANT_TIMELINE, createDemoAssistantState, installDemoAssistantTimeline } from "./demoAssistantData.js";
import { fmtStamp, rebase, shiftDays } from "./demoClock.js";
import { demoSearch, demoWords } from "./demoSearch.js";
import { STATIC_OUTPUTS } from "./taskOutputs.js";
import { demoRepair, demoSaveSource, demoStepTest, installDemoWorkflows } from "./demoWorkflows.js";
import { installNumbersWorkflow, finishNumbersWorkflow, isGuidedDemo, NUMBERS_TASK, NUMBERS_MESSAGE, NUMBERS_REVIEW, NUMBERS_REQUEST, NUMBERS_RESULT } from "./demoNumbers.js";

const demoRecord = (detail) => {
  const sessions = (detail?.comments || []).filter((c) => /^(?:AGENT|CODER) REPORT/.test(String(c.Body || ""))).map((c, i) => {
    const [rep, last = ""] = String(c.Body).replace(/^(?:AGENT|CODER) REPORT\n?/, "").split(/\n\nLAST MESSAGE\n/);
    const part = (k) => (new RegExp(`^${k}:[ \\t]*(.*)$`, "m").exec(rep) || [])[1] || "";
    const report = { decided: part("Determination"), changed: part("Actions"), summary: part("Summary"), last: last.trim() };
    return { sid: `demo-${i}`, by: c.Actor, cli: detail.transcript?.brain || c.Actor, at: String(c.CreatedAt || "").replace("T", " ").slice(0, 19),
      source: "", report, result: report.last || report.summary || rep.trim(), steps: [], files: [], plan: [], counts: {} };
  });
  return { sessions: sessions.reverse() };
};

export const DEMO = import.meta.env?.VITE_DEMO === "1";
// the demo's two no's, in the words taskuary/demo.py uses for the same doors
const SENDS = "This is the demo - nothing is sent. In your own Taskuary this is where you approve it and it goes.";
export const DEMO_PRESS = "This is the demo - nothing reaches a calendar or anyone's chat. In your own Taskuary this press sends it.";
const STARTS ="This is the demo - the agents here are recordings, so nothing new starts.";

const clone = (x) => JSON.parse(JSON.stringify(x ?? null));
// Two clocks, each moved to the visitor's now (demoClock.js): the recording's (when it was dumped) and the
// scripted morning's. A literal written below is on the scripted clock; the moment of a click is now().
const SCRIPTED_NOW = "2026-09-03 10:23:00";
const now = () => fmtStamp(Date.now());
const scripted = (x) => rebase(x, SCRIPTED_NOW);
const state = rebase(clone(FIXTURES), FIXTURES?.["/api/version"]?.started);   // the recording, as this visitor has changed it
Object.assign(STATIC_OUTPUTS, FIXTURES?.["/api/task-outputs"] || {});     // the files the recorded agents made, as data: addresses
// a dashboard's rows carry the days they happened on, which its range reads against today: moved to the visitor's today too
for (const k of Object.keys(state)) if (/^\/api\/dashboards\/\d+$/.test(k)) shiftDays(state[k]?.data?.sources, FIXTURES?.["/api/version"]?.started);
installDemoAssistantTimeline(state, scripted(clone(DEMO_ASSISTANT_TIMELINE)));
installDemoWorkflows(state);          // two workflows built as steps: one ran clean, one failed at its first step
// Two tasks that are the owner's own ("your task": nothing works them) - the recording has none, and
// they stand in the game's line like everybody else. Invented, like everything in the demo world.
// Numbered past the recording's own tasks, which grow whenever the seed does (the tour made them 30).
const ownTop = Math.max(0, ...(state["/api/tasks"]?.data || []).map((t) => t.TaskId));
for (const [id, title, boxes] of [[ownTop + 1, "Renew the building access badges", [["Collect the expiring list", true], ["Order new badges", false], ["Book the handover", false]]],
  [ownTop + 2, "Quarterly vendor spend review", [["Pull the spend export", true], ["Flag the three biggest changes", true], ["Send the summary to finance", false], ["File the export", false]]]]) {
  const row = { TaskId: id, Title: title, Summary: null, Kind: "task", Status: "open", Priority: "normal", Source: "owner", CreatedBy: "owner",
    CreatedAt: "2026-09-02 09:00:00", ref: `TQ-${String(id).padStart(4, "0")}`, Session: null, Waiting: 0, HadAgent: false,
    Checklist: JSON.stringify(boxes.map(([text, done], n) => ({ id: `c${id}-${n}`, text, done }))) };
  for (const k of ["/api/tasks", "/api/tasks?active=1"]) (state[k] ||= { data: [] }).data.push(scripted(clone(row)));
}
const scriptedAssistant = scripted(createDemoAssistantState(state));
const numbersWorkflow = isGuidedDemo(typeof location !== "undefined" ? location.search : "");
export const DEMO_GUIDED = DEMO && numbersWorkflow;
if (numbersWorkflow) installNumbersWorkflow(state, scriptedAssistant);
else {
  // Fill in the work between the recorded arrivals and the decisions shown in the rail.
  const replies = {
    "Month-end close is short by 4,180": "I matched the bank feed against the August export. Four transfers total $4,180. They appear in the bank feed but have no outside party, so the export skipped them. The reconciliation task has the matching rows.",
    "Inventory the fields the old export": "I compared both export headers. Site, service date and amount map directly. The old manager field can be blank. I flagged that case for the import test.",
    "northwind/importers#214": "I reproduced the failure with an empty manager field. The importer expects every site to have a manager. Should a missing manager skip only that site, or fail the entire sync?",
    "New starter on Monday": "I checked the onboarding list. The laptop is reserved for Monday. Email and calendar access are ready. Finance folder access still needs the team lead's approval.",
    "Year-end audit": "I sorted the requests into bank statements, vendor invoices and payroll. The first two are ready. Payroll needs a separate access review before it can be shared.",
  };
  for (const task of state["/api/tasks"].data) {
    const key = Object.keys(replies).find((prefix) => task.Title.startsWith(prefix));
    const chat = state["/api/tasks/detail"][`${task.TaskId}:conversation`];
    if (!key || !chat || chat.items.some((x) => x.kind === "turn")) continue;
    if (!chat.items.length) chat.items.push({ id: `q:${task.TaskId}`, kind: "line", text: task.Title, at: task.CreatedAt });
    chat.items.push({ id: `t:demo:${task.TaskId}`, kind: "turn", state: "done", at: task.UpdatedAt || task.CreatedAt,
      steps: [{ k: "said", id: `s:demo:${task.TaskId}`, text: replies[key] }], cards: [] });
  }
  const first = scriptedAssistant.pile.items[0];
  if (first?.title === BAKERY && first.tid) {
    state["/api/demo"].opens = { tid: first.tid };
    const detail = state["/api/tasks/detail"][first.tid], conversation = state["/api/tasks/detail"][`${first.tid}:conversation`];
    const rid = 89001, mid = 89002, at = now();
    Object.assign(first, { rid, mid, key: `review:${rid}`, channel: "email", who: "Alex Baker" });
    const mail = { TaskId: first.tid, MessageId: mid, FromName: "Alex Baker", FromEmail: "alex@creamery.example",
      Channel: "email", Subject: "Winter butter pricing", SentAt: at, Direction: "in",
      BodyText: "Our December price list includes a 9% increase for butter. Would you like a quote for a three-month order?" };
    const view = { id: `rv${rid}`, state: "pending", words: "Review the reply to Alex Baker", presses: ["approve"], waits: true, lit: true };
    const draft = { ...mail, ReviewId: rid, Kind: "draft", Status: "pending", CreatedAt: at, CanSend: true, view,
      DraftText: "Hi Alex, could you quote a fixed price for December through February at our current weekly volume? Please include delivery and any minimum order. Thanks!" };
    detail.messages.push(mail);
    state["/api/messages/one"][mid] = mail;
    detail.reviews.push(draft);
    state["/api/reviews"].data.push(draft);
    const plot = { title: "Butter costs at current volume", spec: {
      height: 95, data: { values: [
        { month: "Sep", cost: 2000 }, { month: "Oct", cost: 2000 }, { month: "Nov", cost: 2000 },
        { month: "Dec", cost: 2180 }, { month: "Jan", cost: 2180 }, { month: "Feb", cost: 2180 },
      ] },
      mark: { type: "bar", cornerRadiusEnd: 4 },
      encoding: {
        x: { field: "month", type: "ordinal", sort: null, title: null, axis: { labelAngle: 0 } },
        y: { field: "cost", type: "quantitative", title: null, axis: { format: "$,.0f", tickCount: 3 } },
        color: { field: "cost", type: "nominal", scale: { range: ["#39786b", "#ca763e"] }, legend: null },
        tooltip: [{ field: "month" }, { field: "cost", format: "$,.0f" }],
      },
    } };
    const chart = { root: "a", elements: { a: { type: "plot", props: plot } } };
    conversation.items.push({ kind: "arrival", id: `m:${mid}`, mid, at, channel: mail.Channel, who: mail.FromName, subject: mail.Subject, words: mail.BodyText },
      { kind: "turn", id: "t:butter", state: "done", at, cards: [], steps: [
        { k: "tool", id: "s:butter", name: "show", status: "completed", output: `TASKUARY-VIEW ${JSON.stringify(chart)}` },
        { k: "said", id: "s:quote", text: "The increase adds $180 a month, or $540 over the winter. I drafted a request for a fixed price." },
      ] },
      { kind: "card", id: `r:${rid}`, review: rid, rids: [rid], what: "draft", at, status: "pending", state: "pending", stands: true, view });
    conversation.needsOwner = true;
    detail.State = { ...detail.State, key: "approve", word: "ready to send", mark: "\u{1F3C1}", hint: first.why };
  }
}
let numbersStarted = false;
scriptedAssistant.transcripts[scriptedAssistant.activeTaskId] = scriptedAssistant.messages;
// More people for the list and the game's line, invented like everything in the demo world: some who wrote on
// chat, a meeting coming up and a thread gone quiet. Each is a real pile item with a message behind it, so every button answers.
if (!numbersWorkflow) {
  const soon = new Date(Date.now() + 70 * 60000);
  const at = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}:00`;
  // numbered past the recording's own messages (it has ~45), so none of these lands on a real one
  const said = {
    941: ["teams", "Gail Moreno", "gmoreno@northwind.example", "Can you sign off the new rota before 3?", "Hi - the weekend rota is in the shared folder. Can you sign it off before 3 so I can post it? Two swaps from last week are already in."],
    942: ["whatsapp", "Omar Keller", "+1 555 0142", "Driver is at the loading dock - which door?", "The furniture delivery is here early. Door B is blocked by the recycling pickup - OK to use door D?"],
    943: ["slack", "Erin Blake", "@erin", "Heads up: the payroll portal moved to single sign-on", "From Monday the payroll portal signs in through the company login. Nothing to do unless your bookmark breaks."],
    944: ["email", "Paula Vance", "pvance@vendor.example", "Badge printer quote", "Following up on the badge printer quote from last week - it is valid until Friday. Want me to hold it?"],
  };
  const one = (state["/api/messages/one"] ||= {});
  for (const [mid, [channel, who, from, subject, body]] of Object.entries(said))
    one[mid] = { MessageId: Number(mid), TaskId: null, Channel: channel, Subject: subject, FromName: who, FromEmail: from, SentAt: at(new Date(Date.now() - 50 * 60000)),
      BodyText: body, ReadText: body, SourceLink: null, Status: "feed", Direction: "in" };
  scriptedAssistant.pile.items.push(
    { key: "msg:941", kind: "asked", lane: "asked", title: said[941][3], who: said[941][1], when: at(new Date()), why: "asked you to sign something off today", mid: 941, channel: "teams", preview: said[941][4] },
    { key: "msg:942", kind: "asked", lane: "asked", title: said[942][3], who: said[942][1], when: at(new Date()), why: "a one-line answer settles it", mid: 942, channel: "whatsapp", preview: said[942][4] },
    { key: "meeting:ops", kind: "meeting", lane: "time", title: "Operations review", who: "Calendar", when: at(soon), why: "starts in about an hour", channel: "meeting",
      event: { subject: "Operations review", start: at(soon), who: ["Gail Moreno", "Ray Colton", "Marcus Reed"], where: "Room 2", about: "Weekly numbers, the AP cutover, and the census sync." } },
    { key: "msg:943", kind: "fyi", lane: "fyi", title: said[943][3], who: said[943][1], when: at(new Date()), why: "an announcement - nothing to do", mid: 943, channel: "slack", preview: said[943][4] },
    { key: "idea:badges", kind: "idea", lane: "forgotten", title: "The badge printer quote has gone quiet", who: "Paula Vance", when: scripted(["2026-09-01 14:00:00"])[0],
      why: "no reply since Monday; the quote runs out Friday", idea_kind: "cold", channel: "assistant", action: { type: "followup", mid: 944 }, mid: 944 },
  );
}
let nextId = 9000, settledItem = null;   // whose reply just went: the game's card may still close their task
const demoBuilds = {};   // the demo's Set up with AI answers (it has no AI to build with)

const journeyListeners = new Set();
export const demoJourneySnapshot = () => {
  const detail = state["/api/tasks/detail"]?.[NUMBERS_TASK];
  const box = state["/api/tasks/detail"]?.[`${NUMBERS_TASK}:assistant`];
  const review = state["/api/reviews"]?.data?.find((r) => r.ReviewId === NUMBERS_REVIEW);
  return clone({ phase: review?.Status === "sent" ? "complete" : review?.Status === "pending" ? "review"
    : numbersStarted ? "working" : "request", task: detail?.task, review,
    result: box?.messages?.findLast((m) => m.role === "assistant")?.content?.find((p) => p.type === "text")?.text || "" });
};
export const onDemoJourney = (listener) => { journeyListeners.add(listener); return () => journeyListeners.delete(listener); };
const journeyChanged = () => { for (const listener of journeyListeners) listener(demoJourneySnapshot()); };

const path = (url) => String(url || "").split("?")[0];
const query = (url) => String(url || "").includes("?") ? String(url).split("?").slice(1).join("?") : "";

// a read: the exact url, then the path alone, then a shape that will not crash a caller
const read = (url) => {
  if (url === "/api/since?live=true") return { reading: false, mail: 47, closed: 8, reports: 3,
    spend: { Tasks: 0.12, Triage: 0.48, Assistant: 0.25 }, plan_equivalent: { Tasks: 1.50 }, estimated: true, unknown: 0, plan_unknown: 0 };
  const p = path(url);
  if (p === "/api/assistant/previous-work") {
    const reviews = state["/api/reviews"]?.data || [];
    return { data: taskRows().filter((task) => ["open", "waiting", "in_progress"].includes(task.Status)
      && !["assistant:dock", "assistant:concierge"].includes(task.SourceRef)).flatMap((task) => {
      const detail = state["/api/tasks/detail"]?.[task.TaskId];
      const last = [...(detail?.comments || [])].reverse().find((c) => c.ActorType === "assistant_agent" || /^((?:AGENT|CODER) REPORT|HANDOVER NOTE)/.test(c.Body || ""));
      if (!last && !detail?.transcript) return [];
      const review = reviews.find((r) => r.TaskId === task.TaskId && r.Status === "pending");
      return [{ taskId: task.TaskId, title: task.Title, recap: (last?.Body || task.Summary || "Saved work is available.").slice(0, 600),
        lastWorkedAt: last?.CreatedAt || task.UpdatedAt || task.CreatedAt, action: review ? "review" : "resume", reviewId: review?.ReviewId }];
    }).slice(0, 5) };
  }
  if (p === "/api/skills/examples") {
    const params = new URLSearchParams(query(url)), q = (params.get("q") || "").toLowerCase();
    const before = Number(params.get("before") || 0);
    const rows = feedRows().filter((row) => row.Channel === "email" && row.Direction !== "out"
      && (!before || row.MessageId < before)
      && (!q || `${row.Subject} ${row.FromName} ${row.FromEmail} ${row.BodyText || row.Preview || ""}`.toLowerCase().includes(q)))
      .sort((a, b) => b.MessageId - a.MessageId).map((row) => ({ ...row, BodyText: row.BodyText || row.Preview || "" }));
    return clone({ data: rows.slice(0, 20), next: rows.length > 20 ? rows[19].MessageId : null });
  }
  if (p === "/api/concierge") return clone({
    task: scriptedAssistant.task, ref: `TQ-${String(scriptedAssistant.activeTaskId).padStart(4, "0")}`,
    messages: scriptedAssistant.messages, providers: [{ pick: "demo:scripted", type: "demo", label: "Scripted demo" }],
    pick: "demo:scripted", provider: "Scripted demo", model: "", scripted: true,
  });
  if (p === "/api/funnel/pile") return clone(scriptedAssistant.pile);
  // the words a card offers (concierge.chips_for) - the demo names a few per kind; nothing behind them runs here
  if (p === "/api/concierge/chips") {
    const key = new URLSearchParams(query(url)).get("key");
    const item = scriptedAssistant.pile.items.find((i) => i.key === key);
    // real verbs only, each in its buttons.json words - the demo offered Tomorrow, Draft a follow-up and Handled, none of them a button
    const verbs = { review: ["close", "defer", "not_ours"], agent: ["defer"], asked: ["reply", "mine", "regular_agent", "defer", "not_ours", "not_ours_sender"], todo: ["reply", "close", "regular_agent", "defer", "not_ours"],
      wrapup: ["close"], fyi: ["reply", "mine", "regular_agent"], idea: ["mine", "not_ours", "not_ours_kind"], report: ["rerun"] }[item?.kind] || [];
    return { key, chips: verbs.filter((v) => v !== "reply" || item.mid).map((verb) => ({ verb, label: label(verb), hint: hint(verb) })) };
  }
  if (p === "/api/concierge/chats") return clone({ data: scriptedAssistant.chats });
  if (p === "/api/reviews") {
    const status = new URLSearchParams(query(url)).get("status");
    const box = clone(state[p] || { data: [] });
    if (status) box.data = box.data.filter((review) => review.Status === status);
    return box;
  }
  let conciergeChat = p.match(/^\/api\/concierge\/chats\/(\d+)$/);
  if (conciergeChat) {
    const taskId = Number(conciergeChat[1]);
    const chat = scriptedAssistant.chats.find((c) => c.taskId === taskId);
    return clone({ task: chat || null, messages: scriptedAssistant.transcripts[taskId] || [] });
  }
  if (state[url] !== undefined && state[url] !== null) return clone(state[url]);
  if (state[p] !== undefined && state[p] !== null) return clone(state[p]);
  if (/^\/api\/tasks\/\d+\/diff$/.test(p)) return {
    files: [], added: 0, removed: 0, scope: "task",
    why: "This demo has no checkout to inspect. In your own Taskuary, this shows the agent's changes.",
  };
  // a task's "AI used" (aiusage.for_task) from a recording made before it existed: nothing to list, never a failure
  if (/^\/api\/tasks\/\d+\/ai-used$/.test(p)) return { rows: [], total: { calls: 0 } };
  // the Agent work card's record (sessionrecord.py): the demo keeps no CLI logs, so each filed report is a session
  const m0 = p.match(/^\/api\/tasks\/(\d+)\/record$/);
  if (m0) return demoRecord(state["/api/tasks/detail"]?.[m0[1]]);
  // the chat's one list (conversation.py), read off the same recorded conversation: the demo keeps turns already written, never a ledger
  const mc = p.match(/^\/api\/tasks\/(\d+)\/conversation$/);
  if (mc) return demoConversation(state["/api/tasks/detail"]?.[`${mc[1]}:assistant`], state["/api/tasks/detail"]?.[`${mc[1]}:conversation`]);
  // ...and opening a task is the one read of all three (server task_open)
  const mo = p.match(/^\/api\/tasks\/(\d+)\/open$/);
  if (mo) { const d = state["/api/tasks/detail"]?.[mo[1]];
    return { task: clone(d) || null, conversation: demoConversation(state["/api/tasks/detail"]?.[`${mo[1]}:assistant`], state["/api/tasks/detail"]?.[`${mo[1]}:conversation`]) }; }
  let m = p.match(/^\/api\/tasks\/(\d+)\/assistant$/);
  if (m) return clone(state["/api/tasks/detail"]?.[`${m[1]}:assistant`]) || { messages: [], providers: [], session: null };
  m = p.match(/^\/api\/tasks\/(\d+)$/);
  if (m) return clone(state["/api/tasks/detail"]?.[m[1]]) || null;
  m = p.match(/^\/api\/messages\/(\d+)$/);
  if (m) return clone(state["/api/messages/one"]?.[m[1]]) || null;
  m = p.match(/^\/api\/messages\/(\d+)\/attachments$/);
  if (m) return clone(state["/api/messages/attachments"]?.[m[1]]) || { data: [] };
  m = p.match(/^\/api\/doc\/([a-z]+)$/);
  if (m) return clone(state["/api/doc"]?.[m[1]]) || { content: "" };
  m = p.match(/^\/api\/terminals\/([a-z0-9]+)\/screen$/);
  if (m) return clone(demoTerminalRecording(m[1], state));
  m = p.match(/^\/api\/terminals\/([a-z0-9]+)$/);
  if (m) return clone(state["/api/terminals/scrollback"]?.[m[1]]) || clone(demoTerminalRecording(m[1], state));
  if (p.startsWith("/api/feed")) return clone(state["/api/feed"]);
  if (p === "/api/search") return demoSearch(state, new URLSearchParams(query(url)).get("q") || "", schema.knobs);
  if (p === "/api/search/words") return demoWords(state);
  // Hub: canonical route backed by the legacy fixture key so old recordings still load.
  if (p === "/api/hub" || p === "/api/handbook") {
    const qs = Object.fromEntries(new URLSearchParams(query(url)));
    const all = hubRows(qs.status === "removed");
    let rows = all.filter((r) => (!qs.topic || r.Topic === qs.topic) && (!qs.kind || r.Kind === qs.kind)
      && (!qs.q || `${r.Title} ${r.Body}`.toLowerCase().includes(qs.q.toLowerCase())));
    if (qs.sort === "top") rows = [...rows].sort((a, b) =>
      (b.Score || 0) - (a.Score || 0) || (b.Comments || 0) - (a.Comments || 0));
    return clone({ ...hubBox(), data: rows });
  }
  // the company and its people above the systems (handbook.about): the demo world's own, since its recording has no JOB.md
  if (p === "/api/hub/about") return clone(state["/api/hub/about"] || DEMO_ABOUT);
  m = p.match(/^\/api\/(?:hub|handbook)\/(\d+)$/);
  if (m) { const r = [...hubRows(false), ...hubRows(true)].find((x) => String(x.LoreId) === m[1]); return clone(r ? { ...r, comments: r.comments || [], votes: [] } : null); }
  if (p.startsWith("/api/tasks")) return clone(state["/api/tasks"]);
  // New → Meeting: the recorded demo has no calendar behind it - said in its one line, not drawn as a full week
  if (p === "/api/meetings/slots") return { ok: false, say: "This is the demo - no calendar is behind it. In your own Taskuary, Find times reads yours and theirs.", fix: null };
  return { data: [] };                 // an unrecorded list reads as empty, never as a crash
};

const DEMO_ABOUT = {
  company: "### The job\n\n- **My role:** Head of engineering at Northwind\n- **My organisation:** Northwind - billing and payroll software for mid-size firms\n\n"
    + "#### What I am responsible for\n- Keeping the ledger and the customer portal up, and their releases safe\n"
    + "- Integrations with Payworth (payroll) and Spendly (expenses)\n- Reviewing my team's changes before anything reaches production",
  people: ["Erin Blake owns the month-end close; finance questions go to her first",
    "Gail Moreno runs payroll and signs off on anything touching Payworth",
    "Ray Colton reports to you and owns northwind/portal",
    "Marcus Reed is the customer contact at Payworth for API changes"],
};

// Hub's two shelves: what is live, and what the vote (or the visitor) took off.
const hubBox = () => (state["/api/hub"] ||= state["/api/handbook"] || { topics: [], data: [], count: { posts: 0, topics: 0, comments: 0 } });
const hubRows = (removed) => { const box = hubBox(); return removed ? (box.removed ||= []) : (box.data ||= []); };

// ── the writes a visitor is invited to make ──────────────────────────────────────────────
const REPLIES = [
  "In your own Taskuary this is the AI you connected answering. Here it is a script - " +
  "but everything else on this page is the real application.",
  "I would read the thread, pull the numbers it names, and come back with the two lines that " +
  "decide it. Then you press Send on the reply and it goes.",
];

const feedRows = () => (state["/api/feed"]?.data) || [];
const taskRows = () => (state["/api/tasks"]?.data) || [];

const assistantBox = (taskId) => {
  const key = `${taskId}:assistant`;
  const box = state["/api/tasks/detail"][key] ||= { messages: [], providers: [], session: null };
  box.session ||= { sid: `demo${taskId}`, alive: true, provider: "Claude Code",
    label: "Agent", mode: "assistant", model: "", pick: "cli:claude", busy: false,
    trace: [], trace_revision: 0 };
  if (numbersWorkflow && Number(taskId) === NUMBERS_TASK) {
    box.session.provider = box.providers.find(p => p.id === box.session.pick)?.label || box.providers[0].label;
  }
  return box;
};

const dockTask = () => {
  const old = Object.values(state["/api/tasks/detail"] || {}).map((d) => d?.task)
    .find((t) => t?.SourceRef === "assistant:dock");
  if (old) return old;
  const id = ++nextId;
  const row = { TaskId: id, ref: `TQ-${String(id).padStart(4, "0")}`, Title: "Taskuary guide",
    Summary: "An always-available walkthrough of the work rail, outstanding work, reviews, and agent output.",
    Kind: "general", Status: "open", Priority: "normal", Source: "assistant", SourceRef: "assistant:dock",
    CreatedAt: new Date().toISOString().slice(0, 19).replace("T", " ") };
  state["/api/tasks/detail"][id] = { task: row, ref: row.ref, messages: [], attachments: [], routes: [], comments: [], runs: [], audit: [], reviews: [], session: null };
  state["/api/tasks/detail"][`${id}:assistant`] = { messages: [], session: null,
    providers: state["/api/tasks/detail"]?.["1:assistant"]?.providers || [] };
  return row;
};

const demoReply = (taskId, asked) => {
  if (numbersWorkflow && Number(taskId) === NUMBERS_TASK) return NUMBERS_RESULT;
  const task = state["/api/tasks/detail"]?.[String(taskId)]?.task;
  if (task?.SourceRef === "assistant:skill") {
    const text = "---\nname: prepare-updated-item-numbers\ndescription: Prepare updated numbers for an item. Use when someone requests the latest figures for an item.\n---\n"
      + "# Prepare updated item numbers\n\n1. Identify the item and the reporting period.\n2. Gather the latest figures from the connected reporting source.\n"
      + "3. Compare them with the previous period.\n4. Draft a summary with its sources for the owner's review.\n";
    const preview = text.replace(/^---\n[\s\S]*?\n---\n/, "");
    return `Here is the scripted example skill. In your own Taskuary, your AI adapts it to your answers and connections, and it is saved to Skills.\n\n${preview}\nNothing is saved to your real workspace from this demo.`;
  }
  if (task?.SourceRef !== "assistant:dock") return REPLIES[assistantBox(taskId).messages.length % REPLIES.length];
  // the guide answers its suggestions by their exact words and nothing else (DOCK_PROMPTS) - it never reads what was typed for meaning
  const said = DOCK_PROMPTS.find((p) => p.ask === asked);
  if (!said) return `${DEMO_OUT} Ask one of these: ${DOCK_PROMPTS.map((p) => `“${p.ask}”`).join(", ")}.`;
  return said.answer();
};

// THE DEMO CHAT ANSWERS ITS OWN SUGGESTIONS, AND ONLY THOSE (the owner, 2026-10-28: never decide what typed words mean with a word list).
// A script cannot read what a visitor types, and the regexes that pretended to ("later", "tomorrow", "done", "agent") misread as often
// as they read. So each suggestion is a chip that sends its own words and gets the answer recorded for them - matched by string
// equality, nothing looser - and anything else typed is told so, with the suggestions under it (taskuary/demo.py PROMPTS, the same rule).
export const DEMO_OUT = "In the demo I answer the suggested questions - in your own Taskuary your AI answers anything.";
const taskLink = (t) => `[${t.ref || `TQ-${String(t.TaskId).padStart(4, "0")}`}](#task=${t.TaskId})`;
const openWork = () => taskRows().find((t) => t.Status && !["done", "dropped"].includes(t.Status));
const DOCK_PROMPTS = [
  { id: "first", ask: "What needs me first?", answer: () => {
    const attention = feedRows().find((r) => r.NeedsYou) || feedRows()[0];
    if (!attention) return "Nothing on your rail is marked as needing you. I’d use this quiet window to review the active task list.";
    const ref = attention.TaskId ? taskLink(attention) : "the newest item on your rail";
    return `I’d start with ${ref}: **${attention.Subject || attention.Title || "the latest message"}**. ${attention.RouteReason || "It is the item currently marked as needing you."} Then open Review for any answer that is already drafted.`;
  } },
  { id: "agents", ask: "Where is the latest agent work?", answer: () => {
    const work = openWork();
    return work ? `The freshest agent work is on ${taskLink(work)}. Open it to see the live output and filed result; I would check anything marked waiting before starting more work.`
      : "No agent is working on anything right now.";
  } },
  { id: "tasks", ask: "Which task should I start with?", answer: () => {
    const work = openWork();
    return work ? `Start with ${taskLink(work)} — **${work.Title}**. It is ${work.Status || "open"}; after that, I would clear anything already waiting on the task.`
      : "Every task is done or dropped.";
  } },
];
// ...and the walk's: each carries its recorded line and the tool call it stands for - the walk moved, or the table's item settled
const agentAsking = () => scriptedAssistant.pile.items.find((i) => i.kind === "agent" && i.asking)?.key || null;
const DEMO_PROMPTS = [
  { id: "next", ask: "What's next?", walk: () => null },
  { id: "agent", ask: "Show me the agent waiting on me", walk: agentAsking },
  { id: "approve", ask: "Send the draft", item: true, decision: "approve", say: "The demo will mark the invented draft sent; nothing leaves the demo." },
  { id: "later", ask: "Not now", item: true, decision: "later", say: "I will move this invented item back in the demo pipe." },
  { id: "tomorrow", ask: "Remind me tomorrow", item: true, decision: "skip", say: "It will reappear tomorrow in the demo." },
  { id: "done", ask: "Mark this done", item: true, decision: "done", say: "Marked done in this temporary demo." },
];
// the suggestions a line offers: the walk's always, the item's only with an item on the table
export const demoPromptChips = (onTable) => DEMO_PROMPTS.filter((p) => onTable || !p.item).map((p) => ({ ask: p.ask, label: p.ask, prompt: p.id }));

const scriptedItemLine = (item) => {
  if (!item) return "The scripted demo pipe is clear. Nothing here connects to a mailbox, an agent, or an AI.";
  if (item.kind === "agent") return item.asking
    ? `${item.agent || "The coding agent"} is waiting on you on ${item.ref} - one choice: ${item.preview || item.why}`
    : `${item.ref} is still with ${item.agent || "the coding agent"}. Nothing needs you there until it stops.`;
  if (item.kind === "review") return `${item.who || "The sender"} is waiting on \u201c${item.title}\u201d. The invented draft is ready below; approving it in this demo sends nothing.`;
  if (item.kind === "report") return `${item.title} landed normally. Open the recorded report below if you want the detail.`;
  if (item.kind === "idea") return `I would keep an eye on \u201c${item.title}\u201d. ${item.why}.`;
  if (item.kind === "fyi") return `${item.who || "Someone"} sent \u201c${item.title}\u201d. It is only an FYI; no work was started.`;
  return `${item.who || "Someone"} asked about \u201c${item.title}\u201d. ${item.why || "It is still waiting for a decision."}`;
};

const itemFromTimeline = (key) => {
  const match = /^msg:(\d+)$/.exec(String(key || ""));
  if (!match) return null;
  // Advisor evidence can be outside the visible feed (the scripted badge quote is one).
  // Resolve the stored message too, or a source link silently advances to an unrelated task.
  const row = feedRows().find((r) => String(r.MessageId) === match[1]) || state["/api/messages/one"]?.[match[1]];
  if (!row) return null;
  return {
    key, kind: row.Channel === "report" ? "report" : "fyi", lane: "fyi",
    title: row.Subject || row.Title || "Item", who: row.FromName || row.FromEmail || row.SourceName,
    when: row.SentAt, why: row.RouteReason, mid: row.MessageId, tid: row.TaskId, channel: row.Channel,
    preview: row.Preview,
  };
};

const scriptedNext = (key = null, only = null) => {
  // ...a task an agent is working is walked like any task (the owner, 2026-10-21)
  const candidates = scriptedAssistant.pile.items.filter((i) => !i.settling
    && (!only || only !== "mail" || (i.mid && !["report", "assistant"].includes(i.channel))));
  const item = (key ? scriptedAssistant.pile.items.find((i) => i.key === key) || itemFromTimeline(key) : null)
    || candidates.find((i) => !i.surfaced) || candidates[0] || null;
  if (item && scriptedAssistant.pile.items.includes(item)) {
    item.surfaced = true;
    item.surfaced_at = now();
    scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
  }
  const say = scriptedItemLine(item);
  // ...with Next under it, as a live turn has: without the word the walk stopped on its second card
  const shown = item ? { ...clone(item), chips: [{ verb: "next", label: label("next"), hint: hint("next") }] } : null;
  scriptedAssistant.messages.push({ id: `demo-turn-${++nextId}`, role: "assistant", text: say, card: shown, at: now() });
  return { item: clone(shown), say, options: [], left: Math.max(0, candidates.length - (item ? 1 : 0)), exhausted: null, scripted: true };
};

const scriptedSay = (asked, key) => {
  const text = String(asked || "").trim();
  const onTable = scriptedAssistant.pile.items.some((i) => i.key === key);
  const p = DEMO_PROMPTS.find((x) => x.ask === text && (onTable || !x.item));
  if (p?.walk) return scriptedNext(p.walk(), null);
  const decision = p ? { verb: p.decision } : null;
  const say = p ? p.say : DEMO_OUT;
  scriptedAssistant.messages.push({ id: `demo-user-${++nextId}`, role: "user", text, at: now() });
  scriptedAssistant.messages.push({ id: `demo-answer-${++nextId}`, role: "assistant", text: say, at: now() });
  return { say, options: [], decision, item: null, scripted: true, chips: p ? [] : demoPromptChips(onTable) };
};

// Start the demo's answer OUTSIDE the mounted assistant-ui generator. If the visitor clicks
// another task, React stops listening but this timer still completes and files the reply in the
// recorded task state. Coming back therefore behaves like the desktop server instead of losing
// both the progress and the answer at navigation time.
// THE DEMO'S CHAT IS THE SERVER'S OWN LIST, as recorded (demo_fixtures.mjs: GET /conversation of every task - a coding task's turns and
// each card in its turn among them), and what the visitor said in the demo since stands under it: his line, the scripted answer, a turn at work
let chatRead = 0;
const demoConversation = (box, kept) => {
  const items = clone(kept?.items || []);
  // Older recordings store the review separately. The live reader expects it on each card.
  for (const card of items.flatMap((item) => item.kind === "card" ? [item] : item.cards || [])) {
    const review = state["/api/reviews"].data.find((r) => r.ReviewId === card.review);
    if (review) card.row = clone(review);
  }
  let anchor = items.findLast((x) => x.kind !== "turn" && x.kind !== "card")?.id || "0", n = items.length;
  const said = (m) => (m.content || []).filter((c) => c.type === "text").map((c) => c.text).join("\n");
  // ...the recorded messages are the list's already: only the ones the demo added since (their ids are the demo's own)
  if (box && box.kept0 == null) box.kept0 = kept ? (box.messages || []).filter((m) => !/^(u|a|d)\d+$/.test(String(m.id))).length : 0;
  for (const m of (box?.messages || []).slice(box?.kept0 || 0)) {
    if (m.role === "assistant") items.push({ id: `t:${anchor}:${n++}`, kind: "turn", state: "done", steps: [{ k: "said", id: `s:said:${m.id}`, text: said(m) }], cards: [], at: m.createdAt, answer: m.id });
    else if (m.press) items.push({ id: `p:${m.id}`, kind: "press", text: said(m), at: m.createdAt });
    else if (m.brief) (m.mail || []).forEach((x, i) => { anchor = `m:${x.mid || `${m.id}-${i}`}`; items.push({ ...x, id: anchor, kind: "arrival" }); });
    else { anchor = m.line || m.id; items.push({ id: anchor, kind: "line", text: said(m), at: m.createdAt, files: [] }); }
  }
  const busy = !!box?.session?.busy;
  if (busy) items.push({ id: `t:${anchor}:${n}`, kind: "turn", state: "working", steps: [], cards: [], started: Date.now() / 1000 });
  // ...and what the chat stands on beside it, in the same answer (server _chat_read `chat`)
  return { ...(kept || {}), n: [0, ++chatRead], rev: `${items.length}:${busy}:${items.at(-1)?.id || ""}`, items, chat: clone(box) || { messages: [], providers: [], session: null }, pending: [], working: busy, started: null, asking: null, permissions: [], live: null,
    hold: kept?.hold || null, published: kept?.published || [], ran: items.some((x) => x.kind === "turn") };
};

export const startDemoAssistant = (taskId, body, emit = () => {}) => {
  const box = assistantBox(taskId);
  const asked = String(body?.text || "").trim();
  if (!asked) return Promise.reject(new Error("empty message"));
  box.messages.push({ id: `u${++nextId}`, role: "user", content: [{ type: "text", text: asked }] });
  box.session.busy = true;
  box.session.trace = [{ type: "start", session: { provider: box.session.provider } }];
  box.session.trace_revision += 1;
  emit({ type: "start", session: clone(box.session) });
  return new Promise((resolve) => {
    setTimeout(() => {
      const progress = { type: "progress", name: "text", detail: numbersWorkflow && Number(taskId) === NUMBERS_TASK
        ? "Reading the fictional posted-invoice report; comparing August with July and checking the category totals."
        : "reading the task and the thread it came from" };
      box.session.trace.push(progress); box.session.trace_revision += 1; emit(clone(progress));
      setTimeout(() => {
        const said = demoReply(taskId, asked);
        box.messages.push({ id: `a${++nextId}`, role: "assistant", content: [{ type: "text", text: said }] });
        box.session.busy = false;
        if (numbersWorkflow && Number(taskId) === NUMBERS_TASK) {
          finishNumbersWorkflow(state);
          box.session.waiting = true; box.session.phase = "parked";
          const item = scriptedAssistant.pile.items.find((i) => i.tid === NUMBERS_TASK);
          if (item) Object.assign(item, { key: `review:${NUMBERS_REVIEW}`, kind: "review", lane: "approve", rid: NUMBERS_REVIEW,
            why: "the checked result and reply are ready for your approval", surfaced: false, working: null });
          scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
          journeyChanged();
        }
        const done = { type: "done", reply: said, payload: clone(box) };
        emit(done); resolve(done);
      }, numbersWorkflow && Number(taskId) === NUMBERS_TASK ? 2400 : 800);
    }, 500);
  });
};

// what the visitor DID, named. Every write goes through here and the panel's reads of one
// message or one task are the only reads that mean "they opened something", so this is the
// whole of the demo's instrumentation - nothing is sprinkled through the components.
const noted = (method, p) => {
  let m;
  if (method === "get" && (m = p.match(/^\/api\/(messages|tasks)\/\d+$/))) track("row", m[1]);
  else if ((m = p.match(/^\/api\/messages\/\d+\/([a-z-]+)$/))) track("verdict", m[1]);
  else if (/\/assistant\/messages$/.test(p)) track("ask", "assistant");
  else if (/\/api\/tasks$/.test(p) && method === "post") track("verdict", "new-task");
  else if (/\/api\/board\/notes$/.test(p)) track("ask", "wall-note");
  else if (method !== "get") track("verdict", p.split("/").slice(-1)[0].slice(0, 24));
};

// THE TASK TOOLS (taskOps.runOperation): the task page's presses run down the operations road (Stream B, 2026-10-18). The demo keeps
// each proposal and, on its yes, does what the page's old door did here - the same in-memory change, nothing more. A kind with no
// door here falls through to the demo's own "needs a Taskuary of your own", as it always did.
const demoOps = {};
const OP_DOORS = {
  "task.update": (t, p) => ["patch", `/api/tasks/${t}`, { ...(p.priority ? { Priority: p.priority } : {}), ...(p.title ? { Title: p.title } : {}),
    ...(p.assignee ? { Assignee: p.assignee === "none" ? "" : p.assignee } : {}), ...(p.due ? { DueAt: p.due === "none" ? null : p.due } : {}) }],
  "task.set_kind": (t, p) => ["patch", `/api/tasks/${t}`, { Kind: p.kind }],
  "task.check": (t, p) => p.id && ["patch", `/api/tasks/${t}/checklist/${p.id}`, { done: String(p.done) !== "false" }],
  "task.defer": (t, p) => ["post", `/api/tasks/${t}/remind`, { until: p.until }],
  "dispatch.prepare": (t, p) => ["post", `/api/tasks/${t}/dispatch`, { kind: p.kind, instruction: p.instructions }],   // ...Send to agent (itemHand.sendToAgent)
};
const write = (method, url, body) => {
  const p = path(url);
  noted(method, p);
  let m;

  if (method === "post" && numbersWorkflow && p === `/api/tasks/${NUMBERS_TASK}/dispatch`) {
    const existing = numbersStarted;
    if (!existing) {
      numbersStarted = true;
      const detail = state["/api/tasks/detail"][NUMBERS_TASK];
      detail.comments.push({ ActorType: "assistant_user", Actor: "Ruth Bennett", Body: NUMBERS_REQUEST, CreatedAt: now() });
      startDemoAssistant(NUMBERS_TASK, { text: NUMBERS_REQUEST });
      const item = scriptedAssistant.pile.items.find((i) => i.tid === NUMBERS_TASK);
      if (item) Object.assign(item, { kind: "agent", lane: "working", working: "Agent", agent: "Agent",
        why: "preparing the fictional report and checking its totals" });
      scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
      journeyChanged();
    }
    return { dispatch: "assistant", started: !existing, existing, taskId: NUMBERS_TASK, ref: "TQ-0018", demo: true };
  }

  // TRUST <SENDER> (the chat's one action on an untrusted sender's task, server.task_trust): the hold is gone from the task's recorded list
  const trusted = method === "post" && p.match(/^\/api\/tasks\/(\d+)\/trust$/);
  if (trusted) { const c = state["/api/tasks/detail"]?.[`${trusted[1]}:conversation`]; if (c) c.hold = null; return { origin: "trusted", why: "", started: "" }; }

  if (method === "post" && p === "/api/assistant/dock/new") {
    const previous = scriptedAssistant.chats.find((c) => c.taskId === scriptedAssistant.activeTaskId);
    if (previous) previous.open = false;
    const taskId = ++nextId;
    scriptedAssistant.activeTaskId = taskId;
    scriptedAssistant.task = { TaskId: taskId, Title: "New demo chat", Kind: "general", Status: "open", Source: "assistant", SourceRef: "assistant:dock", CreatedAt: now() };
    scriptedAssistant.messages = [];
    scriptedAssistant.transcripts[taskId] = scriptedAssistant.messages;
    scriptedAssistant.chats.unshift({ taskId, title: "New demo chat", at: now(), started: now(), turns: 0, seen: 0, mail: 0, minutes: 0, open: true });
    for (const item of scriptedAssistant.pile.items) delete item.surfaced;
    scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
    return { task: clone(scriptedAssistant.task), ref: `TQ-${String(taskId).padStart(4, "0")}`, created: true, scripted: true };
  }

  if (method === "post" && p === "/api/concierge/next") return scriptedNext(body?.key || null, body?.only || null);
  if (method === "post" && p === "/api/concierge/open") return scriptedNext(null, null);
  // THE WALK'S OWN ROUTES (railwalk, 2026-10-30): the page posts every move here; the static demo stands in for railwalk with its script -
  // a close takes its row off, Back is the row above, the rest walk on as the scripted Next does
  const walkRoute = method === "post" && p.match(/^\/api\/walk\/(start|next|back|open|leave)$/)?.[1];
  if (walkRoute === "leave") scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((i) => i.key !== body?.key);
  if (walkRoute === "back") {
    const rows = scriptedAssistant.pile.items, at = rows.findIndex((i) => i.key === body?.from_key);
    return at > 0 ? scriptedNext(rows[at - 1].key, null) : { item: null, top: true, say: "", options: [], scripted: true };
  }
  if (walkRoute) return scriptedNext(walkRoute === "open" ? body?.key || null : null, null);
  if (method === "post" && p === "/api/concierge/say") return scriptedSay(body?.text, body?.key);

  if (method === "post" && p === "/api/funnel/settle") {
    const item = scriptedAssistant.pile.items.find((i) => i.key === body?.key);
    if (item) {
      if (body?.verb === "later" || body?.verb === "skip") {
        item.surfaced = false;
        item.later = body.verb === "skip" ? scripted(["2026-09-04 07:00:00"])[0] : fmtStamp(Date.now() + 3 * 3600000);
      } else if (body?.verb === "done") {
        scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((i) => i.key !== body.key);
      } else if (body?.verb === "surfaced") item.surfaced = true;
    }
    scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
    return { key: body?.key, verb: body?.verb, until: item?.later || null, scripted: true };
  }

  if (method === "post" && (m = p.match(/^\/api\/reviews\/(\d+)\/decide$/))) {
    const review = (state["/api/reviews"]?.data || []).find((r) => String(r.ReviewId) === m[1]);
    // ...an answer to an invite, a meeting's invite or a share the agent set up says it is the demo where it was pressed - nothing is told
    let env = {};
    try { env = JSON.parse(review?.Deliver || "{}") || {}; } catch { env = {}; }
    if (body?.verb === "approve" && (env.kind === "calendar" || env.share)) {
      const err = new Error(DEMO_PRESS); err.response = { status: 403, data: { detail: DEMO_PRESS, demo: true } }; throw err;
    }
    if (review) {
      review.Status = body?.verb === "approve" ? "sent" : body?.verb || "dismissed";
      review.FinalText = body?.final_text ?? review.DraftText;
      const row = feedRows().find((r) => Number(r.ReviewId) === Number(review.ReviewId));
      if (row) { row.ReviewStatus = review.Status; row.NeedsYou = 0; }
      settledItem = scriptedAssistant.pile.items.find((i) => Number(i.rid) === Number(review.ReviewId)) || settledItem;
      scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((i) => Number(i.rid) !== Number(review.ReviewId));
      if (numbersWorkflow && review.TaskId === NUMBERS_TASK && body?.verb === "approve") {
        for (const key of ["/api/tasks", "/api/tasks?active=1"]) {
          const task = state[key]?.data?.find((t) => t.TaskId === NUMBERS_TASK);
          if (task) Object.assign(task, { Status: "done", ClosedAt: now() });
        }
        Object.assign(state["/api/tasks/detail"][NUMBERS_TASK].task, { Status: "done", ClosedAt: now() });
        if (row) row.TaskStatus = "done";
        const box = state["/api/tasks/detail"][`${NUMBERS_TASK}:assistant`];
        if (box?.session) Object.assign(box.session, { alive: false, busy: false, waiting: false });
        scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((i) => i.tid !== NUMBERS_TASK);
        journeyChanged();
      }
      scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
    }
    if (!review) return { ok: true, status: "handled", demo: true };
    const sent = body?.verb === "approve";
    const view = { ...review.view, state: "done", verb: body?.verb, mark: sent ? "approved" : "dismissed",
      words: sent ? "Demo approved. Nothing was sent." : "Dismissed in the demo.", waits: false, lit: false, presses: [] };
    review.view = view;
    const detail = state["/api/tasks/detail"][review.TaskId];
    const stored = detail?.reviews?.find((r) => r.ReviewId === review.ReviewId);
    if (stored) Object.assign(stored, review);
    const conv = state["/api/tasks/detail"][`${review.TaskId}:conversation`];
    for (const item of conv?.items || []) {
      for (const card of item.kind === "card" ? [item] : item.cards || []) {
        if (card.review === review.ReviewId && card.status === "pending")
          Object.assign(card, { status: review.Status, state: review.Status, view, waits: false, decided: now() });
      }
    }
    if (conv) conv.needsOwner = detail.reviews.some((r) => r.Status === "pending");
    return { ok: true, status: review.Status, demo: true, row: { task: review.TaskId, review: review.ReviewId,
      view, waits: false, status: review.Status, n: [0, ++chatRead] } };
  }

  if (method === "post" && (m = p.match(/^\/api\/reviews\/(\d+)\/draft$/))) {
    const review = (state["/api/reviews"]?.data || []).find((r) => String(r.ReviewId) === m[1]);
    const draft = review?.DraftText || "Thanks - I have this. I will confirm the remaining detail and follow up shortly.";
    if (review) review.DraftText = draft;
    return { draft, reviewId: Number(m[1]), demo: true };
  }

  if (method === "post" && (m = p.match(/^\/api\/tasks\/(\d+)\/waitroom$/))) {
    const item = scriptedAssistant.pile.items.find((i) => String(i.tid) === m[1]);
    if (item) { item.asking = false; item.lane = "working"; item.why = "the scripted agent is shown as working again"; }
    scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
    return { ok: true, queued: true, demo: true };
  }

  if (method === "post" && p === "/api/concierge/act") {
    const item = scriptedAssistant.pile.items.find((i) => i.key === body?.key);
    if (item && body?.verb === "dismiss") scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((i) => i !== item);
    scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
    return { ok: true, verb: body?.verb, demo: true };
  }

  // THE CARD'S OWN BUTTONS (U8, 2026-10-17): Mark done, Remind me, Not ours and a draft were refused with "Report this bug" under
  // them. They are this page's own state, so they happen here and say so in one plain line; Start and Send are the demo saying no
  // in the same voice. No id on the answer = no card to confirm, the same shape the server uses for a refused verb.
  if (method === "post" && p === "/api/concierge/propose") {
    const verb = String(body?.verb || ""), item = scriptedAssistant.pile.items.find((i) => i.key === body?.key) || (settledItem?.key === body?.key ? settledItem : null);
    if (/^(approve|send)/.test(verb)) return { say: SENDS, chips: [] };
    if (/^(regular|coding)_agent$|^(start|dispatch|continue)/.test(verb)) return { say: STARTS, chips: [] };
    if ((verb === "reply" || verb === "redraft") && item?.mid) {
      const out = write("post", `/api/messages/${item.mid}/reply`, {});
      return { ...out, say: "A draft is on the card - read it there. In the demo it stays on this page.", chips: [] };
    }
    const said = { close: "Marked done", stop_agent: "Stopped and saved", defer: "Put away for later", not_ours: "Set aside as not yours", mine: "Kept as your task" }[verb];
    if (!said || !item) return { say: "This is the demo - that one needs a Taskuary of your own.", chips: [] };
    scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((i) => i !== item);
    if (verb === "close" && item.tid) for (const t of [...taskRows(), state["/api/tasks/detail"]?.[item.tid]?.task]) if (t?.TaskId === item.tid) Object.assign(t, { Status: "done", ClosedAt: now() });
    scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
    return { say: `${said} - in the demo that only changes this page.`, chips: [{ verb: "next", label: label("next") }] };
  }

  // the demo has no put-offs of yours to count: Remind me opens on no usual day (RemindMe.jsx, usual.remind_day)
  if (method === "get" && /^\/api\/tasks\/\d+\/remind\/usual$/.test(p)) return {};
  // ...nor hand-offs: Hand it to a person opens on nobody (Handoff.jsx, usual.handoff_usual)
  if (method === "get" && /^\/api\/tasks\/\d+\/handoff\/usual$/.test(p)) return {};
  if (method === "post" && (m = p.match(/^\/api\/tasks\/(\d+)\/remind$/))) {
    scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((i) => String(i.tid) !== m[1]);
    for (const t of taskRows()) if (String(t.TaskId) === m[1]) t.RemindAt = body?.until || null;
    scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
    return { ok: true, until: body?.until || null, demo: true };
  }

  if (method === "post" && (m = p.match(/^\/api\/reports\/(\d+)\/rerun$/))) {
    const item = scriptedAssistant.pile.items.find((i) => String(i.source_id) === m[1]);
    return { queued: true, sourceId: Number(m[1]), title: item?.title || "Demo report", demo: true };
  }

  if (method === "post" && (m = p.match(/^\/api\/messages\/(\d+)\/(reply|dispatch|chat|mine|not-mine)$/))) {
    const messageId = Number(m[1]);
    const verb = m[2];
    if (numbersWorkflow && messageId === NUMBERS_MESSAGE && verb === "dispatch") {
      return write("post", `/api/tasks/${NUMBERS_TASK}/dispatch`, body);
    }
    const row = feedRows().find((item) => Number(item.MessageId) === messageId);
    const item = scriptedAssistant.pile.items.find((candidate) => Number(candidate.mid) === messageId);
    if (verb === "reply") {
      let review = (state["/api/reviews"]?.data || []).find((candidate) => Number(candidate.MessageId) === messageId && candidate.Status === "pending");
      if (!review) {
        review = {
          ReviewId: ++nextId, TaskId: row?.TaskId || item?.tid || null, MessageId: messageId, RunId: null, Kind: "draft",
          DraftText: "Thanks - I have this. I will confirm the remaining detail and follow up shortly.", FinalText: null,
          Status: "pending", Reason: "Scripted demo draft", DecidedBy: null, DecidedAt: null,
          CreatedAt: now(), Deliver: null, Title: row?.Title || item?.title,
          Subject: row?.Subject || item?.title, FromName: row?.FromName || item?.who, FromEmail: row?.FromEmail || null,
          SentAt: row?.SentAt || item?.when, Channel: row?.Channel || item?.channel || "email", SourceName: row?.SourceName || null,
          ConversationId: row?.ConversationId || null, Preview: row?.Preview || item?.preview || "", CanSend: true,
        };
        (state["/api/reviews"].data ||= []).unshift(review);
      }
      if (row) { row.ReviewId = review.ReviewId; row.ReviewStatus = "pending"; row.HasDraft = 1; row.NeedsYou = 1; row.Category = "review"; }
      scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((candidate) => candidate !== item);
      scriptedAssistant.pile.items.unshift({
        key: `review:${review.ReviewId}`, kind: "review", lane: "approve", title: review.Subject,
        who: review.FromName || review.FromEmail, when: review.SentAt, why: "a scripted draft is waiting for your yes",
        mid: messageId, tid: review.TaskId, ref: review.TaskId ? `TQ-${String(review.TaskId).padStart(4, "0")}` : null,
        rid: review.ReviewId, channel: review.Channel, preview: review.Preview,
      });
      scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
      return { reviewId: review.ReviewId, draft: review.DraftText, demo: true };
    }
    if (verb === "dispatch") {
      const taskId = row?.TaskId || item?.tid || ++nextId;
      scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((candidate) => candidate !== item && candidate.key !== `agent:${taskId}`);
      scriptedAssistant.pile.items.push({ ...(item || {}), key: `agent:${taskId}`, kind: "agent", lane: "working", tid: taskId,
        ref: `TQ-${String(taskId).padStart(4, "0")}`, agent: "claude", working: "claude", asking: false,
        why: "the scripted demo shows this as handed off; no agent was started" });
      scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
      return { taskId, ref: `TQ-${String(taskId).padStart(4, "0")}`, agent: "coding", demo: true };
    }
    if (verb === "not-mine") {
      scriptedAssistant.pile.items = scriptedAssistant.pile.items.filter((candidate) => candidate !== item);
      scriptedAssistant.pile.rev = `demo-assistant-${++nextId}`;
      return { ok: true, remembered: body?.scope || "subject", demo: true };
    }
    return { ok: true, taskId: row?.TaskId || item?.tid || 1, ref: item?.ref || null, demo: true };
  }

  if (method === "post" && p === "/api/assistant/dock") {
    const task = dockTask();
    return { task: clone(task), ref: task.ref, created: true };
  }

  if (method === "post" && (m = p.match(/^\/api\/tasks\/(\d+)\/resume$/))) {
    const id = Number(m[1]);
    const review = (state["/api/reviews"]?.data || []).find((r) => r.TaskId === id && r.Status === "pending");
    return { action: review ? "review" : "open", taskId: id, reviewId: review?.ReviewId };
  }

  // SET UP WITH AI (taskuary/build.py) is the owner's own AI building on its page: the demo has none, and says so - nothing is pretended
  if (method === "post" && p === "/api/build") {
    const v = { id: `demo-${++nextId}`, kind: body?.kind || "report", busy: false, done: false, ask: "", no_ai: false, ref: null, link: "",
      steps: body?.words ? [{ kind: "you", text: String(body.words) }] : [],
      error: "The demo has no AI of its own to build this. In Taskuary, your connected AI drafts it, checks it and saves it here." };
    demoBuilds[v.id] = v;
    return clone(v);
  }
  if ((m = p.match(/^\/api\/build\/([\w-]+)(\/answer)?$/))) return clone(demoBuilds[m[1]] || {});

  if (method === "post" && p === "/api/tasks") {
    const id = ++nextId;
    const row = { TaskId: id, ref: `TQ-${String(id).padStart(4, "0")}`, Title: body?.Title || "New task",
      Summary: body?.Summary || "", Kind: body?.Kind || "general", Status: "open", Priority: "normal",
      Tags: body?.Tags || null, CreatedAt: new Date().toISOString().slice(0, 19).replace("T", " ") };
    taskRows().unshift(row);
    state["/api/tasks/detail"][id] = { task: row, ref: row.ref, messages: [], attachments: [],
      routes: [], comments: [], runs: [], audit: [], reviews: [], session: null };
    state["/api/tasks/detail"][`${id}:assistant`] = { messages: [], session: null,
      providers: state["/api/tasks/detail"]?.["1:assistant"]?.providers || [] };
    return { taskId: id, ref: row.ref };
  }

  if (method === "post" && (m = p.match(/^\/api\/tasks\/(\d+)\/continue$/))) {
    const id = Number(m[1]);
    const detail = state["/api/tasks/detail"]?.[m[1]];
    if (!detail) throw new Error("task not found");
    const report = [...(detail.comments || [])].reverse().find((c) => /^(?:AGENT|CODER) REPORT/.test(String(c.Body || "")));
    const agent = detail.transcript?.agent || report?.Actor || "coding";
    const sid = `continued${id}`;
    const cwd = detail.transcript?.cwd || detail.runs?.find((r) => r.AgentName === agent)?.Cwd || "~/northwind/importers";
    const instruction = String(body?.instruction || "").trim();
    const terminal = { sid, taskId: id, agent, label: agent, cwd, alive: true,
      tail: [`Owner asked next: ${instruction}`, "Opening the saved task context and checking the current checkout…"] };
    state["/api/terminals"] ||= { data: [] };
    const terminals = state["/api/terminals"].data ||= [];
    terminals.splice(0, terminals.length, terminal, ...terminals.filter((t) => Number(t.taskId) !== id));
    detail.session = terminal;
    detail.task.Status = "in_progress";
    const row = taskRows().find((t) => Number(t.TaskId) === id);
    if (row) row.Status = "in_progress";
    return { continued: true, agent, fromSession: detail.transcript?.sid || null, session: terminal };
  }

  if ((m = p.match(/^\/api\/messages\/(\d+)\/(file|promote)$/))) {
    const row = feedRows().find((r) => String(r.MessageId) === m[1]);
    if (row) {
      row.NeedsYou = 0;
      row.RouteDecision = m[2] === "file" ? "file" : "create";
      row.RouteReason = m[2] === "file" ? "nothing to do - filed by you, in the demo"
                                        : "you promoted this into a task, in the demo";
    }
    return { ok: true, taskDeleted: m[2] === "file" };
  }

  if ((m = p.match(/^\/api\/tasks\/(\d+)\/assistant\/(messages|session)$/))) {
    const box = assistantBox(m[1]);
    if (m[2] === "session") {
      if (numbersWorkflow && Number(m[1]) === NUMBERS_TASK && body?.pick) {
        box.session.pick = body.pick;
        box.session.provider = box.providers.find(p => p.id === body.pick)?.label || box.session.provider;
      }
      return { ...box, providers: box.providers || [] };
    }
    const asked = String(body?.text || "").trim();
    if (asked) {
      box.messages.push({ id: `u${++nextId}`, role: "user", content: [{ type: "text", text: asked }], ...(body?.line_id ? { line: body.line_id } : {}) });
      const said = demoReply(m[1], asked);
      box.messages.push({ id: `a${++nextId}`, role: "assistant", content: [{ type: "text", text: said }] });
      return { reply: said, ...box };
    }
    return { ...box };
  }

  // Hub: vote, comment, post, remove, restore - all on the recording, none of it kept
  if ((m = p.match(/^\/api\/(?:hub|handbook)\/(\d+)\/(vote|comment|retire|restore)$/))) {
    const live = hubRows(false), gone = hubRows(true);
    const i = live.findIndex((r) => String(r.LoreId) === m[1]), j = gone.findIndex((r) => String(r.LoreId) === m[1]);
    const row = i >= 0 ? live[i] : gone[j];
    if (!row) throw new Error("no such entry");
    if (m[2] === "vote") {
      const up = !/up=false/.test(query(url));
      const was = row.MyVote || 0, now = up ? 1 : -1;
      row.Score = (row.Score || 0) - was + now; row.MyVote = now;
      if (row.Score < 0 && i >= 0) { row.Status = "downvoted"; live.splice(i, 1); gone.unshift(row); }
      else if (row.Score >= 0 && j >= 0 && row.Status === "downvoted") { row.Status = "live"; gone.splice(j, 1); live.unshift(row); }
      return clone(row);
    }
    if (m[2] === "comment") {
      (row.comments ||= []).push({ CommentId: ++nextId, LoreId: row.LoreId, Body: body?.body || "", Author: "you",
        CreatedAt: new Date().toISOString().slice(0, 19).replace("T", " ") });
      row.Comments = row.comments.length;
      return { commentId: nextId, comments: clone(row.comments) };
    }
    if (m[2] === "retire" && i >= 0) { row.Status = "retired"; live.splice(i, 1); gone.unshift(row); return { retired: true }; }
    if (m[2] === "restore" && j >= 0) { row.Status = "live"; gone.splice(j, 1); live.unshift(row); }
    return clone(row);
  }
  if (method === "post" && (p === "/api/hub" || p === "/api/handbook")) {
    const row = { LoreId: ++nextId, Topic: (body?.topic || "general").toLowerCase().replace(/[^a-z0-9]+/g, "-"), Title: body?.title || "",
      Body: body?.body || "", Author: "you", Kind: body?.kind || "howto", TaskId: null, Score: 0, MyVote: 0, Status: "live", Comments: 0,
      CreatedAt: new Date().toISOString().slice(0, 19).replace("T", " "), UpdatedAt: new Date().toISOString().slice(0, 19).replace("T", " ") };
    hubRows(false).unshift(row);
    const box = hubBox(); box.count = { ...box.count, posts: (box.count?.posts || 0) + 1 };
    if (!(box.topics || []).some((t) => t.Topic === row.Topic)) (box.topics ||= []).push({ Topic: row.Topic, n: 1 });
    return clone(row);
  }

  if (method === "post" && p === "/api/board/notes") {
    const note = { NoteId: ++nextId, TaskId: body?.task_id ?? null, Agent: body?.agent || "you",
      Cwd: "", Kind: body?.kind || "note", Body: body?.body || "", Files: "", ReadBy: "",
      CreatedAt: new Date().toISOString().slice(0, 19).replace("T", " ") };
    (state["/api/board/notes"].data ||= []).unshift(note);
    return note;
  }

  if ((m = p.match(/^\/api\/tasks\/(\d+)$/)) && method === "patch") {
    const row = taskRows().find((t) => String(t.TaskId) === m[1]);
    if (row) Object.assign(row, body || {});
    const det = state["/api/tasks/detail"]?.[m[1]];
    if (det?.task) Object.assign(det.task, body || {});
    return { ok: true };
  }

  if (method === "patch" && (m = p.match(/^\/api\/tasks\/(\d+)\/checklist\/([^/]+)$/))) {
    let closed = false;
    for (const k of ["/api/tasks", "/api/tasks?active=1"]) for (const t of state[k]?.data || []) {
      if (String(t.TaskId) !== m[1] || !t.Checklist) continue;
      const list = JSON.parse(t.Checklist).map((c) => (c.id === m[2] ? { ...c, done: !!body?.done } : c));
      t.Checklist = JSON.stringify(list);
      if (list.every((c) => c.done)) { t.Status = "done"; closed = true; }
    }
    return { ok: true, closed, demo: true };
  }
  if (method === "post" && p === "/api/operations" && OP_DOORS[body?.kind]?.(body.target, body.params || {})) {
    const id = `demo-op-${++nextId}`; demoOps[id] = body;
    return { id, version: 1, kind: body.kind, target: body.target, params: body.params || {}, status: "proposed" };
  }
  if (method === "post" && (m = p.match(/^\/api\/operations\/([^/]+)\/execute$/)) && demoOps[m[1]]) {
    const op = demoOps[m[1]]; delete demoOps[m[1]];
    const [verb, to, sent] = OP_DOORS[op.kind](op.target, op.params || {});
    return { id: m[1], kind: op.kind, status: "done", outcome: write(verb, to, sent), demo: true };
  }
  // a workflow's steps: tested, repaired and saved in memory, like every other change a visitor makes (demoWorkflows.js)
  if (method === "post" && p === "/api/workflows/step-test") return demoStepTest(body);
  if (method === "post" && (m = p.match(/^\/api\/workflows\/(\d+)\/repair$/))) return demoRepair(state, m[1]);
  if (method === "post" && p === "/api/sources" && (body?.Channel === "report"
    || (state["/api/sources"]?.data || []).some((s) => s.SourceId === body?.SourceId && s.Channel === "report"))) return demoSaveSource(state, body);
  // a clock the editor holds, said as the server says it (reports.schedule_words): the demo has no server, so it reads the words recorded
  // on the saved routine that keeps the same clock - the editor's line was blank in the demo
  if (method === "post" && p === "/api/schedule-words") {
    const CLOCK = ["cron", "daily_at", "every_minutes", "on_startup", "once_per_day", "once_per_week", "on_mail"];
    const at = (c) => JSON.stringify(CLOCK.map((k) => c?.[k] || null)), want = at(body?.cfg);
    const hit = (state["/api/sources"]?.data || []).find((s) => { try { return s.ScheduleWords && at(JSON.parse(s.ConfigJson || "{}")) === want; } catch { return false; } });
    return { words: hit?.ScheduleWords || "on the clock you set", error: null };
  }
  if (p === "/api/settings" || p.startsWith("/api/setup")) return { ok: true };

  // everything else is a door out of the demo - and there is nothing on the other side of it
  // said as the demo, not as a fault: the Assistant posts these as a plain line (AssistantView demoNo), never with "Report this bug"
  const why = /send|approve/.test(p) ? SENDS
    : /dispatch|continue|terminals|agents/.test(p) ? STARTS
    : /^\/api\/(cli|deps|update)(\/|$)/.test(p) ? "This is the demo - nothing happens. Its AI tools are pretend, and nothing on your computer is touched."
    : /connector|tools|sync|ingest/.test(p) ? "This is the demo - there are no real systems behind it, so nothing connects or runs."
    : "This is the demo - that one needs a Taskuary of your own. This page is a recording you can click.";
  const err = new Error(why);
  err.response = { status: 403, data: { detail: why, demo: true } };
  throw err;
};

const respond = (fn) => new Promise((resolve, reject) => {
  // a beat, so spinners and disabled states are seen working rather than skipped
  setTimeout(() => { try { resolve({ data: fn() }); } catch (e) { reject(e); } }, 90);
});

const demoApi = {
  get: (url, config) => respond(() => {
    const params = new URLSearchParams(config?.params || {}).toString();
    const target = params ? `${url}${String(url).includes("?") ? "&" : "?"}${params}` : url;
    noted("get", path(url)); return read(target);
  }),
  post: (url, body) => respond(() => write("post", url, body)),
  patch: (url, body) => respond(() => write("patch", url, body)),
  put: (url, body) => respond(() => write("put", url, body)),
  delete: (url) => respond(() => write("delete", url)),
  interceptors: { request: { use() {} }, response: { use() {} } },
};

export default demoApi;
