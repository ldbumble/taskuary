// WHAT TASKUARY MADE ON ITS OWN IS A TASK, IN THE ONE TASK PAGE (the owner, 2026-11-24: "reports/dashboards/ideas and tasks are the SAME CODE, not
// just consistent - the one task page, the same cards, the prompt as the input into the agent, the same box. Made-item special pages get deleted;
// only the data mapping differs"). This is that mapping, and nothing else: a report's run, a dashboard or an Advisor's idea read into the record
// TaskPage draws a task from - its head, its Came from (the item's SOURCE: the routine that runs it, its schedule, its prompt, the data it reads,
// its Edit; for an idea the mails and tasks it rests on) and its chat (the prompt that asked, as the input line; Taskuary's run, as the turn that
// answered, its content that turn's artifact). Opening it starts nothing: the box under it starts the agent, through the item's start.
// The view a run or an idea is drawn as is read here too - the spec an agent's `show` draws (viewSpec.js), never a renderer of its own.
// Pure: test/madeTask.test.mjs; drawn by TaskPage: test/onePage.test.mjs.
import { colWords, jsonRows, numOf, reportShape, reportSummary } from "./reportRows.js";
import { briefOf } from "./reportBrief.js";
import { ideaWord } from "./lanes.js";

// the review id the run's turn places its artifact under (GeneralWorkspace Conversation: a turn's cards are the page's nodes, by review)
export const MADE_RUN = "made:run";

// `input`: { head, text } - what asked for it, marked automated (head) with the whole prompt (text); `source`: { head, rows: [[label, value]] }
// `wide`: drawn at the chat's whole width (a dashboard is looked at - the owner, 2026-11-23: "real estate is paramount")
const madeRows = (ask, run, { head, text, at, ...turn }) => [{ kind: "line", id: ask, auto: head || "Automated", text: String(text || ""), at },
  { kind: "turn", id: run, state: "done", at, cards: [{ id: `${run}:card`, review: MADE_RUN, status: "shown", ...turn }] }];
export function madeTask({ key, kind, label, title, when = null, channel = "", input, source, wide = false }) {
  const at = when || null;
  return { key, kind, wide, source,
    detail: { made: kind, ref: label, task: { TaskId: key, Title: String(title || ""), Kind: "general", Status: "open", Source: channel, CreatedAt: at, Summary: "", Tags: "" },
      messages: [], comments: [], runs: [], reviews: [], routes: [], checklist: [], attachments: [], links: [], artifacts: [], earlier: [] },
    list: { rev: `made:${key}`, items: madeRows(`${key}:ask`, `${key}:run`, { ...input, at }), pending: [] } };
}

// A REPORT'S OR A DASHBOARD'S SOURCE: the routine behind it, as the Reports tab keeps it - its name, when it runs (the server's ScheduleWords),
// its prompt, what it reads (each source's type, in the Reports tab's words), where its runs go - and the way to change it
export function routineSource(row, cfg, { types = {}, edit = "Edit", kind = "report" } = {}) {
  const reads = [...new Set((cfg?.sources?.length ? cfg.sources : cfg?.type ? [cfg] : []).map((s) => types[s.type] || s.type).filter(Boolean))].join(", ");
  return { head: kind === "dashboard" ? "The dashboard" : "The report", edit: row?.SourceId != null ? { label: edit, href: `#report=${row.SourceId}` } : null,
    rows: [["Name", row?.Address || cfg?.title || cfg?.name || ""], ["Runs", row?.ScheduleWords || ""], ["Prompt", String(cfg?.ai_prompt || "").trim()],
      ["Reads", reads], ["Goes to", row?.RouteWords || ""]].filter(([, v]) => v) };
}

// AN IDEA'S SOURCE IS THE EVIDENCE IT RESTS ON (the owner, 2026-11-24): the message it was raised on, why, and each mail or task it cites - a link
// into the app (#msg=, #task=)
export const citeHref = (ref) => { const m = /^(msg|task)(\d+)$/.exec(String(ref || "")); return m ? `#${m[1]}=${m[2]}` : null; };
// ...and a look's idea by the person and the thread it is about (`on`, the newest message it cites - lookout._about): "Draft a reply on the
// existing thread" named neither (the owner, 2026-11-25); an attachment opens as its message (`link`)
export function ideaSource(card) {
  const a = card?.action || {}, mid = a.mid || card?.mid, who = a.who || (/^(factory|advisor)$/i.test(card?.who || "") ? "" : card?.who);
  const cites = (a.type === "lookout" && Array.isArray(a.evidence) ? a.evidence : []).map((e) => ({ label: e?.label || e?.ref, ...(e?.quote ? { quote: e.quote } : {}), href: citeHref(e?.link || e?.ref) })).filter((e) => e.href);
  const links = [...(mid ? [{ label: who ? `${who}'s message` : "the message", href: `#msg=${mid}` }] : []), ...cites,
    ...(a.tid || card?.tid ? [{ label: "its task", href: `#task=${a.tid || card.tid}` }] : [])];
  // ...Based on: its source, else the thread it is about, as its cite says it (the day, the sender, the subject), else by its sender
  const on = a.on?.mid ? cites.find((e) => e.href === `#msg=${a.on.mid}`)?.label || (a.on.who ? `${a.on.who}'s message` : "") : "";
  return { head: "What it rests on", links, rows: [["Based on", a.source?.label && !mid ? a.source.label : mid ? "" : on], ["Why", a.why || card?.why || ""]].filter(([, v]) => v) };
}

// a tree of {type, props, children} -> {title, root, elements}: one column, a hairline between its blocks (viewSpec.css)
const view = (title, kids) => {
  const elements = {}; let n = 0;
  const put = (e) => { const id = `e${n++}`; elements[id] = { type: e.type, props: e.props || {}, children: [] }; elements[id].children = (e.children || []).map(put); return id; };
  return { title: title || "", root: put({ type: "grid", props: { cols: 1 }, children: kids.filter(Boolean) }), elements };
};
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const words = (text, title) => ({ type: "text", props: { ...(title ? { title } : {}), text } });
const BARS = 12;     // a ranking past a dozen is the table's job; the table under it holds every row

// a data report: what it found in a line, the chart its rows make (the server's pick, artifacts.chart_columns), then every row
function rowsView(rows, name) {
  const shape = reportShape(rows), { lab, val } = shape, what = lab ? `${colWords(val)} by ${colWords(lab)}` : colWords(val);
  const pts = rows.slice(0, shape.chart === "line" ? rows.length : BARS).map((r, i) => ({ label: lab ? String(r[lab] ?? "") : `#${i + 1}`, value: numOf(r[val]) }));
  return view(name, [words(reportSummary(rows, shape)),
    shape.chart && { type: "chart", props: { kind: shape.chart === "line" ? "line" : "bar", title: cap(what), points: pts } },
    { type: "table", props: { columns: shape.cols.map((k) => cap(colWords(k))), rows: rows.map((r) => shape.cols.map((k) => r[k] ?? null)) } }]);
}
// a brief (evening.PROMPT's shape, reportBrief.briefOf): a note on what it could not read, its roll-ups side by side, each group of items, its close
const item = (it) => `- ${[it.who && `**${it.who}**`, it.what].filter(Boolean).join(" · ") || it.text}${it.status.includes("meeting") ? " · _meeting_" : ""}${it.gist && (it.who || it.what) ? `  \n  ${it.gist}` : ""}`;
const briefView = (b, name) => view(name, [...b.notes.map((t) => ({ type: "note", props: { tone: "warning", text: t } })),
  b.rollups.length && { type: "grid", props: { cols: Math.min(b.rollups.length, 2) }, children: b.rollups.map(([k, v]) => words(v, k)) },
  ...b.groups.map((g) => words(g.items.map(item).join("\n"), g.title ? `${g.title} · ${g.items.length}` : "")), b.closing.length && words(b.closing.join(" "))]);

// {spec, owns}: a report's words as the view its turn draws, and which of the files its run carries that view already IS - the chart's
// picture, where the chart is drawn live from the rows (ONE THING, ONE PLACE: taskOutputs.carried), never drawn again under it
export function reportView(text, name = "") {
  const rows = jsonRows(text), brief = !rows && briefOf(text), chart = !!rows && !!reportShape(rows).chart;
  return { brief, spec: rows ? rowsView(rows, name) : brief ? briefView(brief, name) : view("", [words(String(text || "").trim())]),
    owns: (a) => chart && a?.content_type === "image/svg+xml" };
}

// an Advisor's idea: what it noticed and what to do, and its pitch - what it rests on is its Came from (ideaSource)
// ...ITS TITLE ONCE, the page's own head (the owner, 2026-12-14, of the quiet line: its title, then the same words again): the turn is what it
// found - what to do, or a line with nothing to do but say what its looks did, its why (the looks behind it, as a report says its run)
// ...and WHAT DRIVES IT, never what was searched on the way (the owner, 2026-12-30: "you should show what drives the idea not what you searche"): why, then each
// mail and task it cites, a link with the very words it took from there
const plain = (s) => String(s).replace(/\s+/g, " ").trim().replace(/[\\`*_[\]<>]/g, "\\$&");
const citedAs = (e) => { const name = plain(String(e.label || e.ref || "").trim().replace(/^task (\w+): /, "").replace(/:$/, "")), href = citeHref(e.link || e.ref);
  return `- ${href ? `[${name}](${href})` : name}${e.quote ? `  \n  “${plain(e.quote)}”` : ""}`; };
export function ideaView(card) {
  const a = card?.action || {}, look = a.type === "lookout", why = String(a.why || "").trim(), cites = look && Array.isArray(a.evidence) ? a.evidence : [];
  const lead = String((look ? a.next_step || a.suggest : a.suggest) || "").trim() || (a.type === "note" ? why : "");
  // ...and a job for one of his goals: what he will have in hand, and the team designed for it
  const job = (look && a.job) || null, team = job && [...job.team.map((t) => `- **${plain(t.name)}**: ${plain(t.does)}`), ...(job.needs?.length ? [`\nNeeds ${plain(job.needs.join(", "))}`] : [])].join("\n");
  return view("", [lead && lead !== card?.title && words(lead), job && words(plain(job.done), "Done means"), job && words(team, "Team"), look && why && words(why, "Why"), cites.length > 0 && words(cites.map(citedAs).join("\n"), "What it comes from"), look && a.pitch && words(a.pitch, "Pitch")]);
}

// THE PROMPT RIGHT, THE IDEA LEFT - ON ITS PAGE AND IN THE TASK IT BECOMES (the owner, 2026-12-23: "right side is input into advisor prompt and left side is
// result"; 2026-12-22: "When you type on advisor idea the card from the advisor disappears"): the item an idea's task opens on (conversation.idea_card)
// read as its page's own two rows. A row kept before the idea rode on it has its words alone, its title first
export const ideaHead = (kind) => `Automated · Factory · ${ideaWord(kind)}`;
const IDEAS = new WeakMap();      // ...one reading a row: the same rows while it is the same, so nothing is drawn again
export const isIdeaRow = (x) => x?.kind === "arrival" && (!!x.idea || (x.channel === "assistant" && /^s:/.test(String(x.id || ""))));
// A REPORT'S OR A DASHBOARD'S RUN THE SAME (the owner, 2026-12-23: "check that all inputs are right side and left side is result"): what asked for it
// right, what it made left, drawn by its page's own turn (`made`: assistantCards MadeRun), then the job the run gave its agent, where it gave one (`ask`: an input, right).
// A row kept before the run rode on it stays as it came: its words may be either
export const runInput = (name, runs, asked) => ({ head: ["Automated", name, runs].filter(Boolean).join(" · "), text: String(asked || "").trim() || `Run ${name}` });
const isRunRow = (x) => x?.kind === "arrival" && !!x.made?.mid;
// `draws`: the chat has its page's cards to draw a run with - a coding task's has none, and keeps the item as it came
export function itemRows(x, draws = true) {
  if (!isRunRow(x) || !draws) return ideaRows(x);
  if (!IDEAS.has(x)) {
    const m = x.made, [line, turn] = madeRows(x.id, `${x.id}:run`, { ...runInput(m.name, m.runs, m.asked), at: m.at || x.at, made: m });
    IDEAS.set(x, [line, { ...turn, by: "Taskuary" }, ...(m.ask ? [{ kind: "line", id: `${x.id}:ask`, auto: x.head, text: m.ask, at: x.at }] : [])]);
  }
  return IDEAS.get(x);
}
export function ideaRows(x) {
  if (!isIdeaRow(x)) return [x];
  if (!IDEAS.has(x)) {
    const [title, ...rest] = String(x.words || "").split("\n\n"), card = x.idea || { title, action: { suggest: rest.join("\n\n") } };
    const spec = ideaView(card), bare = !Object.keys(spec.elements).some((k) => k !== spec.root);
    const [line, turn] = madeRows(x.id, `${x.id}:run`, { head: ideaHead(card.idea_kind), text: card.asked, at: x.at, spec: bare ? view("", [words(card.title || title)]) : spec });
    IDEAS.set(x, [line, { ...turn, by: "Taskuary" }]);
  }
  return IDEAS.get(x);
}
