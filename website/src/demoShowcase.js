import { bindIds } from "./demoAssistantData.js";

// Keep the full recording available for deep links and the guided tour. Only the
// public inbox, task lists, reviews and search share this shorter selection.
export function installShowcase(state, assistant, at) {
  const { pile } = assistant;
  const details = state["/api/tasks/detail"];
  const one = state["/api/messages/one"];
  const [bakery] = pile.items;
  const gl = pile.items.find(i => i.kind === "wrapup");
  const invoice = pile.items.find(i => i.title.startsWith("Invoice 88213"));
  const issue = pile.items.find(i => i.lane === "blocked");
  const teams = bindIds(state, { bind: { review: "Vendor spend as a dashboard?" },
    kind: "review", lane: "approve", channel: "teams", who: "Gail Moreno",
    title: "Vendor spend as a dashboard?", why: "Gail's dashboard and a Teams reply are ready" });
  const tasks = [bakery, teams, gl, invoice, issue];
  const ids = tasks.map(i => i.tid);
  for (const key of ["/api/tasks", "/api/tasks?active=1"]) {
    const box = state[key];
    box.data = ids.map(id => box.data.find(t => t.TaskId === id));
  }
  const reviews = state["/api/reviews"];
  reviews.data = reviews.data.filter(r => ids.includes(r.TaskId));
  bakery.surfaced = true;
  bakery.title = "Winter butter quote · +9%";
  Object.assign(gl, { channel: "email", who: "Marcus Reed", mid: details[gl.tid].messages[0].MessageId });
  issue.title = "Fix the overnight sync";
  // This fictional sender has already been cleared in the recorded investigation.
  details[issue.tid + ":conversation"].hold = null;
  const chat = item => details[item.tid + ":conversation"].items;
  for (const item of tasks) {
    const mail = one[item.mid];
    item.when = mail.SentAt;
    item.preview = mail.BodyText;
    // Some recorded agent turns predate the import of the email that prompted them.
    if (item !== bakery) {
      chat(item).sort((a, b) => Number(b.kind === "arrival") - Number(a.kind === "arrival"));
      for (const row of chat(item)) if (row.kind === "turn") row.at = at;
    }
  }
  const turns = chat(gl).filter(i => i.kind === "turn");
  turns[0].steps[0].text = "I matched the 1,284 rows in the August export. Four more entries appear only in the bank feed.";
  turns[1].steps[0].text = "All four are internal transfers. The export requires an outside counterparty, so it skipped them.";
  const table = { title: "August bank feed", columns: ["Date", "From", "To", "Transfer"],
    rows: [["Aug 04", "Riverside", "Lakeview", "$1,200"], ["Aug 12", "Fairhaven", "Riverside", "$980"],
      ["Aug 19", "Lakeview", "Fairhaven", "$1,500"], ["Aug 28", "Riverside", "Fairhaven", "$500"]] };
  turns[1].steps.push({ k: "tool", name: "show", id: "s:transfers", status: "completed",
    output: "TASKUARY-VIEW " + JSON.stringify({ root: "a", elements: { a: { type: "table", props: table } } }) });
  turns[2].steps[0].text = "**$4,180 explained · $0 unmatched.** I left the ledger unchanged. Shall I draft the close note for Marcus?";
  chat(invoice).splice(1, 0, { id: "t:invoice", kind: "turn", at, state: "done", cards: [],
    steps: [{ k: "said", id: "s:invoice", text: "Invoice **88213** is already approved for Friday’s payment run. I drafted a reply so Tom knows when to expect payment." }] });

  const report = (name, why) => bindIds(state, { bind: { report: name }, kind: "report", lane: "report",
    dashboard: true, channel: "report", when: at, title: name, who: name, why, bad: false });
  const spend = report("Vendor spend, weekly", "Compare suppliers and categories across six months of payments");
  const overview = report("Taskuary at a glance", "Message volume, completed work and AI costs");
  const money = { source: "spend", agg: "sum", y: "amount", unit: "$" };
  const dash = state["/api/dashboards/" + spend.source_id];
  dash.config.filters = { range: 30, segment: "vendor" };
  dash.config.components = [
    { kind: "kpis", title: "Accounts payable", w: 4, items: [
      { ...money, title: "Total paid" }, { source: "spend", title: "Payments", agg: "count" },
      { ...money, title: "Supplies", where: { category: "Supplies" } },
      { ...money, title: "Food", where: { category: "Food" } },
    ] },
    { kind: "trend", title: "Daily payments", w: 4, metrics: [
      { ...money, label: "Spend", splits: [["vendor", "vendor"], ["category", "category"]] },
      { source: "spend", agg: "count", label: "Payments", splits: [["vendor", "vendor"]] },
    ] },
    { ...money, kind: "compare", title: "Change from previous period", x: "vendor", w: 2 },
    { ...money, kind: "pie", title: "Share by category", x: "category", w: 2 },
    { ...money, kind: "heatmap", title: "Payment calendar", x: "vendor", w: 4 },
  ];
  const advisor = (kind, title, asked, next_step, pitch, evidence) => ({
    key: "idea:" + kind, kind: "idea", lane: "forgotten", order_band: 4, idea_kind: kind,
    title, who: "Factory", channel: "assistant", when: at, asked, why: pitch,
    action: { type: "lookout", next_step, pitch, evidence,
      research: evidence.map(({ ref, label }) => ({ ref, text: label })) },
  });
  const ideas = [
    advisor("money", "Protect $540 in winter margin", "Which supplier changes could affect profit?",
      "Ask Alex to lock in **$2,000 a month** for December through February. Compare the delivered price with **$6,540** for the quarter at the new rate.",
      "A fixed quote could save up to $540 without changing menu prices. Check the minimum order before committing.",
      [{ ref: "msg" + bakery.mid, label: "Alex Baker’s 9% price increase" }, { ref: "task" + bakery.tid, label: "Bakery margins and winter forecast" }]),
    advisor("early_warning", "Prevent a repeat at close", "What could delay next month’s close?",
      "Add an **internal transfers** section to the GL export. Check that the four August transfers total **$4,180** before using it for September.",
      "The bank feed has caught up. Re-running the same export will still omit transactions without an outside counterparty.",
      [{ ref: "msg21", label: "Marcus confirmed the bank feed is complete" }, { ref: "task" + gl.tid, label: "August reconciliation and four matched transfers" }]),
  ];
  const updates = [
    [21, "August bank feed restored", "Thursday’s missing entries are back. The bank feed now covers all of August."],
    [41, "Riverside export passed", "The overnight job finished at 04:10. All 12 files passed validation and the Riverside dashboard is up to date."],
    [16, "Sunday portal maintenance", "The vendor portal will be offline Sunday from 02:00 to 04:00. Scheduled payments will run as usual."],
  ];
  const fyis = updates.map(([mid, title, body]) => {
    const m = one[mid];
    Object.assign(m, { Subject: title, BodyText: body, ReadText: body, Preview: body });
    Object.assign(state["/api/feed"].data.find(row => row.MessageId === mid), { Subject: title, Preview: body });
    return { mid, key: "msg:" + mid, kind: "fyi", lane: "fyi", channel: m.Channel, who: m.FromName,
      title: m.Subject, when: m.SentAt, preview: m.BodyText, why: m.BodyText };
  });
  pile.items = [...tasks, spend, overview, ...ideas, ...fyis];
  pile.lanes = pile.lanes.map(l => ({ ...l, n: pile.items.filter(i => i.lane === l.lane).length })).filter(l => l.n);
  const feed = state["/api/feed"];
  feed.data = feed.data.filter(m => pile.items.some(i => i.mid === m.MessageId));
  feed.data.unshift({ ...one[bakery.mid], Preview: bakery.preview, Title: bakery.title, Category: "task",
    ReviewId: bakery.rid, ReviewStatus: "pending", HasDraft: true, NeedsYou: 1, Unread: 1, FunnelKey: bakery.key });
  assistant.messages = [{ id: "demo-intro", role: "assistant", at,
    text: "Start with Alex’s price increase, then open Gail’s Teams request to explore the vendor dashboard. All messages and actions here are simulated." }];
}
