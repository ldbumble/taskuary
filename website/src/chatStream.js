// ONE STREAM, ONE MAPPER (the owner, 2026-11-06: "one shared chat object for coding and regular ... combine the code as much as possible").
// Every task's agent draws in the one chat (GeneralWorkspace.jsx), and every source it reads becomes ONE row shape here:
// - a general agent's run trace (general.shown_history's messages, the session's live `trace`) - trace events as agents.py writes them;
// - a turn of the task's one list (conversation.items): its steps in the log's shape ({k, text, name, args, file, edit, at} - a CLI's own log
//   as sessionrecord reads it, an ACP session's updates as conversation.acp_steps does), read into trace events (eventsOf).
// Trace events are the one currency: turnParts reads them into a turn's parts - its words, its work (agentSteps.stepsOf, one line a step),
// each edit its own row with its diff ("Edited budget.py (+12 −3)"), its plan a checklist. Whatever drew them, a turn is those parts.
import { baseName, describeCall, isWork, present, raisesCard, stepsOf } from "./agentSteps.js";
import { editHunks, stat } from "./diffView.js";
import { isSignin } from "./browserSplit.js";
import { liveTerminal } from "./taskLayout.js";
import { asks, filesOf, SHOW, viewOf } from "./viewSpec.js";
import { plural } from "./timeWords.js";
import { elapsedText } from "./agentWork.js";
import { isOpen } from "./cardView.js";

// ── a coding session's steps -> trace events, the one currency ───────────────────────────────────
// a step the record kept without its arguments (saved before they were) is read off its one line of text
const argsOf = (s) => (s.args && Object.keys(s.args).length ? s.args
  : { file_path: s.file || s.text, command: s.detail || s.text, ...(s.detail ? { description: s.text } : {}), pattern: s.text, query: s.text, url: s.text });
// ...a call over ACP is running until ACP says it ran (`status`); a log's, until something came after it. A turn that is over has nothing running
const OVER = ["completed", "failed"];
const runs = (s, running, last) => running && (s.status ? !OVER.includes(s.status) : last);
// ...and one ACP still called pending or running when nothing runs any more NEVER FINISHED - a session that died mid-call: drawn done,
// "Edited totals.py" read as made (the stress round, 2026-11-10)
const ended = (s, output) => (s.status && !OVER.includes(s.status) ? { result: output || "It never finished.", is_error: true, never: true }
  : { result: output, is_error: s.status === "failed" });
// A TURN WITH ITS FAILED LINE SAYS THE FAILURE ONCE (chatlog.read's rule, on the steps the open chat patched in as they came - walk 19: "No AI is
// connected" stood twice, the error step pushed live and the turn's own line under it)
// ...AND A FINISHED TURN'S LONG OUTPUTS ARE FETCHED WHEN HE OPENS ONE (chatlog._cut: its chat carries their size, `cut`): each such step knows
// where from (the turn's `more`)
export const turnSteps = (t) => {
  const ss = t?.fail ? (t.steps || []).filter((s) => s.k !== "error") : t?.steps || [];
  return t?.more ? ss.map((s) => (s.cut ? { ...s, more: t.more } : s)) : ss;
};
// A CARD STANDS WHERE THE AGENT RAISED IT (the owner, 2026-12-01: "card is not hard coded at bottom, it's where the agent needs you"): each of
// `cards` among the turn's steps right after the step it came after (chatlog.read `after`; none: before them all) - a card whose step is not
// among them at its foot. Drawn there at work and after alike, so nothing moves when the turn ends or writes on under it
export const withCards = (steps, cards) => {
  if (!cards?.length) return steps;
  // ...EACH AFTER THE STEP ITS ROW SAYS IT CAME AFTER (`after`, written once as the row was put - chatlog.put; one transcript, pass 3), in the
  // order raised: `null` before every step, and one whose step this level does not draw (or a row with no place) at the turn's foot. Nothing
  // places it again here: nothing of the agent's is written under a card that waits (chatlog.step)
  const mark = (c) => ({ k: "card", id: `card:${c.id}`, card: c }), at = new Set((steps || []).map((s) => s.id));
  const after = (id) => cards.filter((c) => (id === undefined ? c.after !== null && !at.has(c.after) : c.after === id)).map(mark);
  return [...after(null), ...(steps || []).flatMap((s) => [s, ...after(s.id)]), ...after(undefined)];
};
// ...AND ONE HELD AT ITS CARD IS NEITHER RUNNING NOR OVER (the visual check, 2026-12-01: "could not ask you" over every card that waited, and a
// "Running ... push --force" spinner over a force-push still held): EVERY call still open - its answer not come - when a card of its turn waits
// is held at that card (locked rule 3), not only the one right over it (the design judge, 2026-12-07: a second `propose` of the same message read
// "asked for your yes" as done over the card it was held at, nothing asked yet). The one that raised the card reads as what it raised - the first
// of them that is a card's own call: calls are answered in the order made - and every other as held for his press. -> Map(step -> "raised" | "held")
const heldAt = (steps) => { const out = new Map(); let open = [];
  for (const s of steps) {
    if (s.k === "tool" && !OVER.includes(s.status) && !String(s.output || "").trim()) open.push(s);
    else if (s.k === "card" && s.card?.status === "pending") { const by = open.find((x) => raisesCard(x.name)); open.forEach((x) => out.set(x, x === by ? "raised" : "held")); open = []; }
  }
  return out; };
// ...and a log's newest call is the last STEP: the card it is held at, drawn after it, is no step that came after
export const eventsOf = (steps, running, tail = true, held = heldAt(steps), last = steps.findLastIndex((s) => s.k !== "card")) => steps.flatMap((s, i) => {
  const id = s.id || `t${i}`, output = String(s.output || "").trim();
  if (s.k === "tool") return [{ type: "tool_call", name: s.name, detail: { tool_call_id: id, args: argsOf(s), output,
      ...(s.parent ? { parent: s.parent } : {}), ...(s.edit ? { edit: s.edit } : {}), ...(s.file ? { file: s.file } : {}),
      ...(s.outcome ? { outcome: s.outcome } : {}), ...(s.why ? { why: s.why } : {}), ...(s.times > 1 ? { times: s.times } : {}), ...(s.did ? { did: s.did } : {}),
      // ...the agent's own words for it - its title, its kind, its files (agentSteps.agentWords)
      ...(s.title ? { title: s.title } : {}), ...(s.tool_kind ? { tool_kind: s.tool_kind } : {}), ...(s.paths?.length ? { paths: s.paths } : {}), ...(s.call ? { call: s.call } : {}),
      // ...and when it began, its row's own time on the server (chatlog._item `at`): a call at work says how long it has waited (workingLine)
      ...(Number(s.at) > 0 ? { at: Number(s.at) } : {}), ...(s.cut ? { cut: s.cut, more: s.more } : {}) } },
    ...(held.has(s) ? [{ type: "tool_result", name: id, detail: { tool_call_id: id, result: "", held: held.get(s) } }]
      : runs(s, running, tail && i === last) ? [] : [{ type: "tool_result", name: id, detail: { tool_call_id: id, ...ended(s, output), ...(s.count !== undefined ? { count: s.count } : {}) } }])];
  if (s.k === "plan") return [{ type: "tool_call", name: "TodoWrite", detail: { tool_call_id: id, args: { todos: s.items || [] } } },
    { type: "tool_result", name: id, detail: { tool_call_id: id, result: "" } }];
  if (s.k === "said") return [{ type: "progress", name: "text", detail: s.text, ...(s.id ? { id: s.id } : {}) }];
  if (s.k === "thought") return [];                    // ...a model's private reasoning is never a step (conversation._said)
  if (s.k === "card") return [{ type: "card", id: s.id, card: s.card }];
  if (s.k === "error") return [{ type: "error", ...(s.name ? { name: s.name } : {}), detail: { result: s.text } }];      // ...by the call it came from
  return s.text ? [{ type: "progress", name: "note", detail: s.text }] : [];
});

// ── a tool call that is an EDIT, and one that is a PLAN ─────────────────────────────────────────
// AN EDIT IS ITS OWN ROW, its diff behind it: THE CALL'S OWN DIFF (the owner, 2026-11-23: adopt the open-source model) - an ACP agent's `diff`
// content, a trace road's said as one where its input is the edit (conversation.acp_of_trace), a log's own record (`edit`) - never one guessed
// here from the arguments it was handed
const FILE_KEYS = ["file_path", "path", "filePath", "absolute_path"];
// ...but an edit that FAILED or never ran is no edit made: drawn "Edited totals.py (+1 −1)" from the diff it asked to make, it read as done -
// it is its step, drawn failed (the stress round, 2026-11-10)
export function editOf(e, res, running = false) {
  if (e?.type !== "tool_call" || res?.detail?.is_error) return null;
  const d = e.detail || {}, a = d.args || {};
  if (!d.edit && describeCall(e.name, a).kind !== "edit") return null;
  const edit = d.edit || null, file = d.file || FILE_KEYS.map((k) => a[k]).find(Boolean) || "";
  // ...a log's own edit row stands even with no diff kept; a trace's call is a row of its own only when it carries one
  return edit || d.file ? editRow({ name: e.name, edit, file, running: running && !res, id: d.tool_call_id, more: d.more }) : null;
}
// ...A FINISHED TURN'S LONG DIFF IS FETCHED WHEN HE OPENS IT (chatlog._edit_cut: the open carried the whole file before and after, 100-250 KB a
// turn): its row carries the counts it is drawn with (`cut`), the same as its hunks give, and where its diff comes from (`more`, the step's `id`)
export const editRow = (s) => {
  const cut = s.edit?.cut ? s.edit : null, hunks = cut ? [] : editHunks(s.edit), { plus, minus } = cut || stat(hunks), file = s.file || "";
  const wrote = /^(write|writefile|createfile)$/i.test(String(s.name || "").replace(/[^a-z]/gi, "")) || (cut ? !!cut.wrote : hunks.length && hunks.every((h) => h.lines.every((l) => l[0] === "+")));
  // ...an edit still being made is "Editing x", never "Edited x (+1 −1)" over a call that has not returned (and the working line says it, workingLine)
  // - its verb in the present by the one table every running step is worded by (agentSteps.present), never a pair of its own
  const did = wrote ? "Wrote" : "Edited", verb = s.running ? present(did) : did;
  return { type: "edit", file, wrote: !!wrote, running: !!s.running, summary: `${verb} ${baseName(file) || "a file"}${(cut || hunks.length) && !s.running ? ` (+${plus} −${minus})` : ""}`, plus, minus, hunks,
    ...(cut && s.more ? { cut: true, more: s.more, id: s.id } : {}) };
};
// THE PLAN IS A CHECKLIST, the newest one of the turn where it was last updated - never "Updated its plan (3 steps)" six times over
const PLAN_MARK = { completed: "done", done: "done", in_progress: "now", now: "now" };
const PLAN_TOOLS = new Set(["todowrite", "updateplan", "update_plan"]);
export function planOf(e) {
  if (e?.type !== "tool_call" || !PLAN_TOOLS.has(String(e.name || "").toLowerCase().replace(/[^a-z_]/g, ""))) return null;
  const a = e.detail?.args || {}, list = a.todos || a.plan || [];
  const items = (Array.isArray(list) ? list : []).map((x) => (typeof x === "string" ? { text: x, status: "pending" } : { text: String(x?.text || x?.content || x?.step || ""), status: x?.status }))
    .filter((x) => x.text).map((x) => ({ text: x.text, state: PLAN_MARK[x.status] || "todo" }));
  return items.length ? { type: "plan", items } : null;
}

// ── THE ONE MAPPER: trace events -> a turn's parts ──────────────────────────────────────────────
// in order: its words, a fold of the work it did, each edit with its diff, each view it showed, its plan - THE SAME WHILE IT WORKS AND ONCE IT
// IS FILED (the owner, 2026-11-23: words stay where they were said): nothing is moved, merged or taken out when the turn ends; the answer's
// own repeat of its words is the server's to leave out (chatlog.read `tail`). A call's result is its own wherever it came - a run of steps
// cut by an edit keeps the results that arrived after the edit, so nothing it started is left spinning
export function turnParts(events, { keepStart = false, live = false } = {}) {
  const evs = (events || []).filter(Boolean), results = new Map(), parts = [], special = new Set();
  for (const e of evs) if (e.type === "tool_result") results.set(e.detail?.tool_call_id || e.name, e);
  let run = [], first = true;
  const flush = () => {
    if (!run.length) return;
    const ids = new Set(run.filter((e) => e.type === "tool_call").map((e) => e.detail?.tool_call_id));
    const got = [...ids].map((id) => results.get(id)).filter(Boolean);
    for (const st of stepsOf([...run, ...got], { keepStart: keepStart && first })) {
      if (st.kind === "said") parts.push({ type: "said", text: st.summary, id: st.id });
      else { const w = parts.at(-1)?.type === "work" ? parts.at(-1) : (parts.push({ type: "work", steps: [], id: st.id }), parts.at(-1)); w.steps.push(st); }
    }
    run = []; first = false;
  };
  for (const e of evs) {
    if (e.type === "tool_result") continue;
    if (e.type === "card") { flush(); parts.push({ type: "card", id: e.id, card: e.card }); continue; }
    // ...and a VIEW the agent showed (agenttools `show`) is its own part, drawn as the UI it describes (ViewSpec.jsx)
    // ...and the FILES it showed with it (viewSpec.filesOf): the pictures themselves, over any view the same call drew
    // ...each part by the call it is of (its row's own id in the log), never by where it falls: one drawn later never re-keys those after it
    const cid = e.detail?.tool_call_id, res = results.get(cid), ps = [filesOf(e, res), editOf(e, res, live) || planOf(e) || viewOf(e, res)].filter(Boolean)
      .map((p, j) => ({ ...p, id: j ? `${cid}:${j}` : cid }));
    if (ps.length) { flush(); special.add(cid); parts.push(...ps); } else run.push(e);
  }
  flush();
  // ...an edit that failed and was then made is no failure (agentSteps' `recovered`): Claude's first try at a string not found, its second made
  const made = (s, q) => s.kind === "edit" && q.type === "edit" && q.summary.startsWith(s.summary);
  parts.forEach((p, i) => p.type === "work" && p.steps.forEach((s) => { if (s.status === "error" && parts.slice(i + 1).some((q) => made(s, q))) s.status = "recovered"; }));
  // ...and its plan is the one row the agent keeps replacing (chatlog: one per plan, in place) - never a filter keeping the last of several
  return parts.map((p, i) => ({ ...p, id: p.id || `p${i}` }));
}
// ...AND A TURN THAT ENDED HAS NOTHING STILL AT WORK (the owner, 2026-11-05: a step kept its spinner under the answer): a call that never got
// its result before the answer was filed is drawn done, never circling. IN A CHAT A STEP IS NEVER "FAILED" (the owner, 2026-11-05: "it's just a
// internal thought failure, for the user the task is getting done. failure means nothing") - a TURN that failed says so in its own words.
// ...AND EVERY ROW STAYS (locked rule 10; the design judge, 2026-12-07): a try the agent made good was taken out once its retry worked - it is
// the row it was, said quietly (`recovered`: "retried - worked"). Only what a row says changes here, never which rows there are
export const calmParts = (parts, live, chat) => (parts || []).map((p) => (p.type !== "work" ? p : { ...p, steps: p.steps.map((st) =>
  (!live && st.status === "running" ? { ...st, status: "done", alongside: false } : chat && st.status === "error" ? { ...st, status: "done" } : st)) }));
// A VIEW NAMED IS ONE VIEW, AND IT STAYS UP TO DATE IN THE CHAT (the owner, 2026-11-26: the renderer draws a view again from new input, and
// never keeps an old one above): ANY view - a chart, a table, an availability - the agent shows again under the same `id` (viewspec.check) is
// drawn once, at its newest call, as it now is; its earlier places draw nothing, and a turn that held only one of them draws nothing at all.
// Read off the turns' own steps, so a reload and the phone draw the same. {id: {at: "<turn>:<call>" of the newest, spec, was}}; `was` is the
// spec it replaces, so the new draw can move from it (ViewSpec `was`); one he can answer is its own each time
export function viewHomes(turns) {
  const homes = new Map();
  for (const t of turns || []) {
    const shows = []; turnSteps(t).forEach((s, i) => { if (s.k === "tool" && SHOW.test(String(s.name || ""))) shows.push(s.id ? s : { ...s, id: `t${i}` }); });
    const evs = eventsOf(shows, false), res = new Map(evs.filter((e) => e.type === "tool_result").map((e) => [e.detail.tool_call_id, e]));
    for (const e of evs) { const v = e.type === "tool_call" ? viewOf(e, res.get(e.detail.tool_call_id)) : null, id = v && !asks(v.spec.elements) && v.spec.id;
      if (id) homes.set(id, { at: `${t.id}:${e.detail.tool_call_id}`, spec: v.spec, was: homes.get(id)?.spec }); }
  }
  return homes;
}
// ...the spec a turn's view part draws: its own - or null where a newer one of its name stands below
export const viewAt = (homes, turn, p) => { const h = p.spec.id ? homes?.get(p.spec.id) : null;
  return !h || h.at === `${turn}:${String(p.id).replace(/:1$/, "")}` ? p.spec : null; };
// what a turn did, counted for its fold's line: "6 steps" - its edits each one
export const workCount = (parts) => workRows(parts).length;
// ONE LAYOUT, AT WORK AND FILED (the owner, 2026-11-23: "the live layout IS the finished layout"): a turn's parts in the order they came, what it
// said and showed standing where it said it, each run of work between them one fold of its own - keyed by its first part, so a run that grows,
// and the turn's end, leave every fold where it was and as he left it (open or shut). A grouping that wraps rows, never one that moves them
// ...and a card is one of them: it stands where it was raised, between the folds of work before and after it
export const SHOWN_PARTS = ["said", "view", "files", "card"];
export const runsOf = (parts) => (parts || []).reduce((out, p) => {
  if (SHOWN_PARTS.includes(p.type) && !p.fold) out.push({ id: p.id, parts: [p] });
  else if (out.at(-1)?.fold) out.at(-1).parts.push(p);
  else out.push({ id: p.id, fold: true, parts: [p] });
  return out;
}, []);
// A TURN'S ANSWER IS WHAT THE AGENT SAID, OR WHAT IT SHOWED - NEVER BOTH (the owner, 2026-11-27: "it's either or to visualize or explain"):
// where its own last words are empty (Codex ends on its tools; an opening only is no answer, general.read_summary) the answer filed is its
// end_turn `did` - the record's summary, there for the rail and the phone - and a turn that showed a view or files would say what it showed
// twice ("the availability view shows the two windows" under the view). The summary stands in for an answer only where nothing was shown
export const VISUALS = ["view", "files"];
// ...AND WHAT IT SAID IS ITS ROWS, each written once (chatlog.said_rest - one transcript, pass 4): the summary stands in only where it said nothing
export const answerOf = (t, parts) => {
  if ((parts || []).some((p) => VISUALS.includes(p.type) || (p.type === "said" && String(p.text || "").trim()))) return "";
  const sum = t?.summary;
  return sum ? [sum.about, sum.did].map((x) => String(x || "").trim()).filter(Boolean).join("\n\n") : "";
};
// ...and what he copies is all it said, its rows in their order
export const saidOf = (t) => (t?.steps || []).filter((s) => s.k === "said").map((s) => String(s.text || "").trim()).filter(Boolean).join("\n\n");
// ONE FATE FOR A TABLE IN ITS WORDS, DECIDED ONCE (walk 32: a view drawn, then the same rows again as a markdown table under it; an eval's
// frames, 2026-12-06: a table streamed in row by row, its frame growing as each came; the design judge, 2026-12-07: a table drawn as it streamed
// was folded away at the turn's end - the streaming hold and the filed fold each decided it). While its turn still writes it (`live`: the words
// end in its rows, or in the heading over them) it is held back, whole. Once the words go past it, or the turn ends, it is a row of the fold
// where a view shown BEFORE it holds its cells - a table whose every row, its head among them, is at least half cells of `held` - with the
// heading directly over it; else it is drawn. Never decided again: a table drawn stays drawn, whatever is shown after it. Read by the table's
// grammar and the view's own cells, never by what the words mean. -> the words in their order: [{text} | {table}]
const MD_HEAD = /^\s*(#{1,6}\s+\S.*|\*\*[^*]+\*\*:?)\s*$/;
const MD_ROW = /^\s*\|.*\|\s*$/, MD_RULE = /^\s*\|?(\s*:?-{3,}:?\s*\|)+\s*(:?-{3,}:?\s*)?$/;
// ...a figure is its number, however it is written ("$8,060" in the words, 8060 with its format in the view)
const cellOf = (x) => { const s = String(x ?? "").replace(/[*_`]/g, "").replace(/\s+/g, " ").trim().toLowerCase(), n = s.replace(/[$€£,%\s]/g, "");
  return /^-?\d+(\.\d+)?$/.test(n) ? String(+n) : s; };
const cellsIn = (o, out = new Set()) => { if (o && typeof o === "object") Object.values(o).forEach((v) => cellsIn(v, out));
  else if (["string", "number"].includes(typeof o) && cellOf(o)) out.add(cellOf(o)); return out; };
const NO_CELLS = new Set();
export const tablePieces = (text, held = NO_CELLS, live = false) => {
  let lines = String(text || "").split("\n");
  if (live) {
    let i = lines.length; while (i && !lines[i - 1].trim()) i -= 1;
    let j = i; while (j && /^\s*\|/.test(lines[j - 1])) j -= 1;
    let k = j; while (k && !lines[k - 1].trim()) k -= 1;
    if (k && MD_HEAD.test(lines[k - 1])) j = k - 1;
    if (j < i) lines = lines.slice(0, j).join("\n").replace(/\s+$/, "").split("\n");
  }
  const out = [], keep = [], said = () => { if (keep.join("").trim()) out.push({ text: keep.join("\n") }); keep.length = 0; };
  for (let i = 0; i < lines.length;) {
    if (!(held.size && MD_ROW.test(lines[i]) && MD_RULE.test(lines[i + 1] || ""))) { keep.push(lines[i]); i += 1; continue; }
    let j = i + 2; while (j < lines.length && MD_ROW.test(lines[j])) j += 1;
    const rows = [lines[i], ...lines.slice(i + 2, j)].map((r) => r.trim().replace(/^\||\|$/g, "").split("|").map(cellOf).filter(Boolean));
    if (rows.every((cs) => cs.filter((c) => held.has(c)).length * 2 >= cs.length)) {
      // ...and the heading line directly over it is its title, folded with it (walk 33, Neon: "3-Year Cost and Terms Breakdown" stood alone)
      let k = keep.length; while (k > 0 && !keep[k - 1].trim()) k -= 1;
      const head = k > 0 && MD_HEAD.test(keep[k - 1]) ? [keep[k - 1], ""] : [];
      if (head.length) keep.length = k - 1;
      said(); out.push({ table: [...head, ...lines.slice(i, j)].join("\n") });
    } else keep.push(...lines.slice(i, j));
    i = j;
  }
  said();
  // ...words no table was taken out of are as they were written
  return out.some((x) => x.table) ? out.map((x) => (x.table ? x : { text: x.text.replace(/\n{3,}/g, "\n\n").trim() })) : [{ text: lines.join("\n") }];
};
// ...a turn's parts with each table at its fate: `live`, its last part is still being written. A table of the fold is a part of its own where
// it stood among the words (`fold`: runsOf keeps it in the fold), the words after it a part after it - so what is written on never moves it
export const foldShown = (parts, answer, live = false) => {
  const held = new Set(), all = parts || [];
  const out = all.flatMap((p, i) => {
    if (p.type === "view") cellsIn(p.spec?.elements, held);
    return p.type !== "said" ? [p] : tablePieces(p.text, held, live && i === all.length - 1)
      .map((x, k) => (x.table ? { type: "said", text: x.table, id: `${p.id}:${k}`, fold: true } : { ...p, text: x.text, id: k ? `${p.id}:${k}` : p.id }));
  });
  return { parts: out, answer: tablePieces(answer, NO_CELLS, live)[0].text };
};
// ...and a fold is drawn round its steps, or round its words where it holds only words
export const folding = (parts) => workCount(parts) > 0 || (parts || []).some((p) => p.type === "said" && String(p.text || "").trim());
// THE ROWS THE SERVER PUSHED AS IT WROTE THEM (chatlog.pushed - a message as it streams, a call as it moves): each patched into its turn in
// place, by its own id, or added at the turn's foot where it is new - the list's next read is the same rows, so nothing moves when it lands
export const patchSteps = (list, pushed, tid) => {
  const by = new Map();
  for (const p of pushed || []) if (p?.step?.id && String(p.tid) === String(tid)) by.set(p.turn, [...(by.get(p.turn) || []), p.step]);
  if (!list?.items || !by.size) return list;
  let hit = false;
  const items = list.items.map((x) => {
    const ss = x.kind === "turn" && by.get(x.id);
    if (!ss) return x;
    const steps = [...(x.steps || [])];
    for (const s of ss) { const i = steps.findIndex((y) => y.id === s.id); if (i >= 0) steps[i] = s; else steps.push(s); }
    hit = true;
    return { ...x, steps };
  });
  return hit ? { ...list, items } : list;
};
// ...AND A READ ONLY EVER GROWS THE LIST DRAWN (the owner, 2026-12-09: "we made this one chat, append only, how can it not be?"): it lands on
// that list by id - a row it holds is updated where it stands, a row new to it goes at the foot, a row it lacks stays where it was - and a turn's
// steps the same way (run-tail's, patchSteps; every level keeps every row of a turn, chatlog.detailed). No read - an older one, an empty one,
// one taken mid-stream - takes a row away or moves one
const byId = (was, now) => { const of = new Map(now.map((x) => [x.id, x])), had = new Set(was.map((x) => x.id));
  return [...was.map((x) => (of.has(x.id) ? of.get(x.id) : x)), ...now.filter((x) => !had.has(x.id))]; };
export const grown = (held, read) => {
  if (!held?.items?.length || !read?.items) return read || held || null;
  const was = new Map(held.items.map((x) => [x.id, x]));
  const kept = (x) => (x.kind === "turn" && was.get(x.id)?.steps?.length ? { ...x, steps: byId(was.get(x.id).steps, x.steps || []) } : x);
  return { ...read, items: byId(held.items, read.items.map(kept)) };
};
// A ROUTINE'S CHAT STARTS OVER EACH RUN (the owner, 2026-11-30: "it should clear the chat and start over every day no?"): every run after its
// first begins at the arrival its run wrote (workflows._run, key `s:<task>:<when>`), and what came before the newest one - the earlier runs,
// their greyed cards and questions - is one fold over it, kept and opened by his press (locked rule 10: folded, nothing gone).
// -> {at: the index the current run starts at, n: how many runs are folded} or null
export const runFold = (items) => {
  const starts = (items || []).flatMap((x, i) => (x?.kind === "arrival" && /^s:\d+:\d{4}-\d\d-\d\d/.test(String(x.id || "")) ? [i] : []));
  const at = starts[starts.length - 1];
  return at > 0 ? { at, n: starts.length } : null;
};
// A TURN HAS ONE HEAD (the owner, 2026-12-09: "Agent · <time> · ran Ns" drawn twice over one answer): what is appended while a turn works
// stands above the rest of it, and the turn goes on in a row under it (chatlog._goes_on: `cont`, the row it continues) - that row is the same
// turn, under the head its first drawn row carries, at work while any of its rows is. And that head's clock is all of it (the owner, 2026-11-23:
// "ran 1m 15s" over steps that went on for five minutes): every row drawn under it, run for run - each to its last step (chatlog.run_of) - so a
// wake hours later adds its own minutes, never the hours between. -> per turn row: {head: the index of the row that draws its head, ran: seconds
// (on a head), live: the row under it at work, whose start its clock counts from (on a head)}. `at`: the index a run's own chat starts at
// (runFold) - nothing above it is its head. A ROW RIGHT AFTER A TURN THAT DID NOT FAIL IS UNDER ITS HEAD TOO - the work going on (a second turn
// of its session, its answer filed after) - and BY ITS PLACE ALONE, NEVER BY WHETHER IT IS AT WORK (the owner, 2026-12-09: "Make up your
// mind... you can't have both" - a turn drew its own head while it worked, and lost it to the head above the moment his line closed its row)
const LIVE_ROW = (x) => x?.state === "working" || x?.state === "starting";
const blank = (x) => !LIVE_ROW(x) && !x?.steps?.length && !String(x?.text || x?.answer || "").trim() && !x?.cards?.length && !x?.fail;
export const turnHeads = (items, at = null) => {
  const out = [], of = new Map();
  (items || []).forEach((x, i) => {
    if (i === at) of.clear();
    if (x?.kind !== "turn") return;
    const prev = i !== at && items[i - 1];
    const up = x.cont != null && of.has(x.cont) ? of.get(x.cont) : prev?.kind === "turn" && prev.state !== "failed" ? out[i - 1].head : i;
    // ...a head over nothing is drawn by no row (ConvTurn's `quiet`): the first row of the turn that has something carries it
    const head = up !== i && blank(items[up]) ? i : up;
    if (head !== up) for (const [k, v] of of) if (v === up) of.set(k, head);
    of.set(x.id, head);
    out[i] = { head, ran: 0, live: false };
    out[head].ran += Number(x.ran) || 0; if (LIVE_ROW(x)) out[head].live = x;
  });
  return out;
};
// ...a helper's own steps among them (walk 5: "4 steps" stood five minutes while the helper under one of them did all the work)
const withKids = (ss) => ss.filter(isWork).flatMap((s) => [s, ...withKids(s.kids || [])]);
const workRows = (parts) => (parts || []).flatMap((p) => (p.type === "edit" ? [p] : p.type === "work" ? withKids(p.steps) : []));
// ...AND ITS ONE LINE SAYS THE ROWS IT OPENS ON (the real-Claude walk, 2026-11-19: "3 steps - ran 2 commands, used a tool" opened on two rows,
// and "1 step - used a tool" named nothing): counted from those rows, in their own words - the first few, then how many more
const FEW = 3, LEADS = "skill", NOT_RUN = "not run";
const lower = (t) => String(t || "").replace(/^[A-Z](?![A-Z])/, (c) => c.toLowerCase());
// ...EVERY ROW SAID BY ITS OWN LINE (agentSteps, from what its tool is and what it answered), a line said twice said once, counted - never a word
// of a guessed kind counted in its place (the design judge, walk 2, 2026-12-07: two web searches read "searched files 2 times", reads of the
// owner's documents "read 2 files", mailbox reads "searched your mail")
const calls = (r) => r.n || 1;
// ...ONE COUNTING UNIT (the judge's walk, 2026-11-19: "1 step - ..., and 2 more" - the head counted rows, the tail counted calls): every
// number is of calls - a row folding three calls is three steps - and "and N more" is the steps the named words did not cover
const callsOf = (r) => (r.type === "edit" ? 1 : calls(r));
export const foldLine = (parts) => {
  const rows = workRows(parts), n = rows.reduce((t, r) => t + callsOf(r), 0);
  if (!n) { const k = (parts || []).filter((p) => p.type === "said" && String(p.text || "").trim()).length; return k ? plural(k, "note") : ""; }
  const kinds = [], by = new Map();
  // ...and a call that was not run (agentSteps `refused`) is counted as that, never said as the act it would have been
  for (const r of rows) { const k = r.type === "edit" ? "edit" : r.status === "refused" ? NOT_RUN : r.kind; if (!by.has(k)) { by.set(k, []); kinds.push(k); } by.get(k).push(r); }
  // ...AND THE SKILL IT USED LEADS (walk 25, 2026-11-26: which skill did a job was said by one AI in its own words and by the others not at
  // all): his skill read by name (agentSteps `skill`) is named first, wherever in the turn it was read - never lost in "and 3 more"
  kinds.sort((x, y) => (y === LEADS) - (x === LEADS));
  // ...and a row that is its command (agentSteps `code`) is counted, never quoted: the line read "1 step - ran $p = '..\..\attachments…'" (walk 18)
  const words = kinds.flatMap((k) => { const rs = by.get(k), once = new Map();
    // ...a call still at work in its present - "opening youtube.com", never "opened" over one that never finished (another owner's screen, 2026-11-29)
    for (const r of rs) { const w = r.code ? "" : lower(r.status === "running" ? r.doing || present(r.summary) : r.summary); once.set(w, (once.get(w) || 0) + callsOf(r)); }
    if (k === NOT_RUN) { const c = rs.reduce((t, r) => t + callsOf(r), 0); return [[c === n ? NOT_RUN : `${c} ${NOT_RUN}`, c]]; }
    return [...once].map(([w, c]) => [w || `ran ${plural(c, "command")}`, c]); }).filter(([w]) => w);
  const said = words.slice(0, words.length > FEW ? FEW - 1 : FEW), more = n - said.reduce((t, [, c]) => t + c, 0);
  return `${plural(n, "step")}${said.length ? ` - ${said.map(([w]) => w).join(", ")}${more > 0 && words.length > said.length ? `, and ${more} more` : ""}` : ""}`;
};
// A DRAFT WHERE IT STOOD, no longer the one to press (GeneralWorkspace wasCard): the list's card in one of these states, carrying what it said
export const isPastCard = (c) => ["superseded", "passed", "withdrawn", "rejected"].includes(c?.status) && !!c.was;
// ...AND AN EARLIER VERSION NEVER TAKES ITS REVIEW'S OWN CARD (recorded 2026-11-15: a reply the agent rewrote and he then sent - the rewrite
// is the same review - left no "Sent" card at all: the earlier draft's record, drawn first, had claimed every card of that review): the
// reviews that still have a card of their own in the list, whatever earlier versions of them stand above it
export const standing = (items) => new Set((items || []).flatMap((x) => (x.kind === "card" ? [x] : x.kind === "turn" ? x.cards || [] : []))
  .filter((c) => !isPastCard(c)).map((c) => c.review));
const cardsIn = (x) => (x.kind === "card" ? [x] : x.kind === "turn" ? x.cards || [] : []);
// ...AND NOTHING OF TASKUARY'S IS DRAWN AFTER A CARD THAT WAITS (locked rule 10; the owner, 2026-11-27): while one does, the page's own pieces
// under the chat - its trailing block, a start's why, the queued line - are not drawn; only his own line may come after the card
export const cardWaits = (items) => (items || []).some((x) => cardsIn(x).some((c) => c.status === "pending"));
export const hasParts = (parts) => (parts || []).some((p) => p.type !== "said" || p.text);

// WHICH AGENT a task's chat is typed to: a coding task, or any task with a coding CLI live on it, is its CLI's; every other the general agent's.
// The chat itself is the same either way (the owner, 2026-11-25: "exactly the same") - one list, one payload; this picks only the default
// detail (chatDetail.detailFor) and where Stop and the box go
export const chatSource = (task, term) => (task?.Kind === "coding" || liveTerminal(term) ? "coding" : "general");
// WHAT WAITS BY THE BOX, WHEN MANY DO (decided 2026-11-12): the NEWEST lines and the count - the strip scrolled from the oldest, so the line he
// had just typed stood out of sight under a dozen older ones. A line that failed to go in is kept where it is wherever it stands
export const WAIT_SHOWN = 4;
export const waitingShown = (items, k = WAIT_SHOWN) => (items.length <= k ? items : items.filter((x, i) => i >= items.length - k || x.err));

/* IS THE CHAT STILL HELD AT ITS END, after a scroll event (the owner, 2026-11-11: "task should open on last thing not randomly in middle")?
   Only HIS OWN scroll up lets go of it (`own`: a wheel, a finger, a key or a press just before; `top` under `was`), and coming back to the end
   takes it again. A scroll event that finds the end far away is NOT him: the chat grew between the pin and the event - forty "Show all"
   buttons measured in after the first draw, a picture getting its size - and reading that as "he moved away" left a long chat opened ~900px
   short of its end, never to follow again. */
export const AT_END = 40;
export const heldAtEnd = (held, { top, was, gap, own }) => gap < AT_END || (held && !(own && top < was - 1));
// ...AND AWAY FROM ITS END, WHAT HE WAS READING STAYS WHERE IT WAS (walk 12, recorded: the browser pane opened and shut beside the chat, every line
// re-wrapped to the new width, the chat grew from 997 to 1502 px and back, and what he read jumped ~500 px each time). The row at the top of the
// view - the deepest one still taller than the view gives way to its child - is marked with its offset, and after a change of size the view is
// moved by however far that row went
export const anchorOf = (view, root, depth = 5) => {
  if (!view || !root) return null;
  const top = view.getBoundingClientRect().top, h = view.clientHeight;
  let el = null, rows = [...root.children];
  for (let d = 0; d < depth && rows.length; d += 1) {
    const hit = rows.find((r) => r.getBoundingClientRect().bottom > top);
    if (!hit) break;
    el = hit;
    if (hit.getBoundingClientRect().height <= h) break;
    rows = [...hit.children];
  }
  return el ? { el, off: el.getBoundingClientRect().top - top } : null;
};
export const anchorShift = (view, a) => (a?.el?.isConnected ? a.el.getBoundingClientRect().top - view.getBoundingClientRect().top - a.off : 0);
/* A CHAT OPENS AT THE START OF ITS NEWEST REPLY (the owner, 2026-11-24): opened at its very bottom, a long answer was read from its last lines up.
   The top of the newest row - the turn its trailing cards belong to - goes to the top of the view, or the end where that is nearer (a short
   reply, a chat that fits). -> the scrollTop to open at. Held there for OPEN_HOLD ms while rows measure themselves in, unless he moves first */
export const OPEN_HOLD = 1000;
// ...AND A CHAT WITH A CARD WAITING ON HIM OPENS ON THAT CARD (round-3 walk, F4: reloaded, it opened on the reply's top, the waiting question a
// screen under it): its foot at the view's foot, its top where it is taller - every time, whatever reply stands above it (revealAt). A settled card
// whose next step is his (ReviewDecision: a page step of putting a post up) is that card
// ...the newest card that waits on his press, as he can see it: never a tab not shown (inert) nor a row inside another card
const waitingCard = (root) => [...(root?.querySelectorAll?.('[data-tq-act-state="waiting"], [data-tq-step-waits]') || [])]
  .filter((c) => !c.closest("[inert]") && !c.parentElement?.closest("[data-tq-act-state]")).pop();
export const openAt = (view, root) => {
  const end = view.scrollHeight - view.clientHeight;
  if (end <= 0 || !root) return Math.max(0, end);
  const wait = waitingCard(root);
  if (wait) return revealAt({ scrollTop: 0, scrollHeight: view.scrollHeight, clientHeight: view.clientHeight,
    getBoundingClientRect: () => ({ top: view.getBoundingClientRect().top - view.scrollTop }) }, wait);
  const rows = [...root.querySelectorAll("[data-tq-item]")].filter((r) => !r.parentElement?.closest("[data-tq-item]"));
  let i = rows.length - 1;
  while (i > 0 && rows[i].hasAttribute("data-tq-row-cards")) i -= 1;
  if (i < 0) return end;
  const top = rows[i].getBoundingClientRect().top - view.getBoundingClientRect().top + view.scrollTop;
  return Math.max(0, Math.min(end, Math.round(top)));
};
/* ...AND HELD AT ITS END IT FOLLOWS WHAT IS DRAWN UNDER IT, WHOLE (the card gallery, 2026-11-25: a view taller than the window, drawn a beat after
   its chat opened, carried its title off the top; 2026-12-03: a card drawn under a short reply at rest was left half under the fold - the chat
   held the reply's top). One rule for every kind of thing drawn at the foot: the chat goes to its new end, but never so far that the top of what
   came since he stood at the end (`from`: the chat's height then) leaves the view - what fits is seen whole, what is taller from its top.
   A turn at work is followed to its last word, as it was. And a card that waits on him is in view as a chat opened on it is (openAt): drawn under
   a run of steps taller than the view (the real-data replay, 2026-12-09), the chat held their top and left the card it raised under the fold.
   -> the scrollTop to stand at */
export const endAt = (view, root, from = Infinity) => {
  const end = Math.max(0, view.scrollHeight - view.clientHeight);
  if (root?.querySelector?.('[data-tq-turn="working"], [data-tq-turn="starting"]')) return end;
  const wait = waitingCard(root);
  return Math.round(Math.min(end, Math.max(view.scrollTop, from - 8, wait ? revealAt(view, wait) : 0)));
};
// ...AND A CHAT MADE NARROWER OR WIDER IS NO NEW CONTENT (the owner, 2026-12-07: the browser opened beside the chat for a sign-in "and the chat
// scrolled up"): the same words wrap taller, and held where the new began, the view stood on lines above what he was reading. A change of
// the view's width (`was`: its width before) keeps a chat held at its end at its end
export const stuckAt = (view, root, foot, was) => endAt(view, root, was != null && view.clientWidth !== was ? Infinity : foot);
// ...where what is new starts: the chat's height whenever he stands within AT_END of its end
export const footOf = (view, was) => (view.scrollHeight - view.scrollTop - view.clientHeight < AT_END ? view.scrollHeight : was);
/* ...AND A CARD THAT COMES FORWARD IS BROUGHT INTO THE VIEW (the owner's live routine, 2026-11-29: "it did not move to the next card?? ... it
   deadended again???" - three posts raised one after another, his Post on LinkedIn brought the X card forward under it, and the chat, holding the
   reply's top, left it under the fold: nothing to press in sight). A card that waits for his press and was not drawn before, drawn just after
   his press on a card (GeneralWorkspace: the next in line as the one he pressed settles), is scrolled up to - its foot at the view's foot, its
   top where it is taller than the view - never further than the end and never up; the card he pressed keeps its place in the chat. Only one he can press: never a tab not shown (inert) nor a row inside another card.
   `seen`: the cards drawn so far, by their key - every waiting card is added to it, shown or not, so a tab he moves to is never "new" */
export const PRESSED_FOR = 15000;        // ...how long after his press on a card the card it brings forward is his to see, wherever he scrolled
export const comeForward = (root, seen) => {
  let out = null;
  for (const c of root?.querySelectorAll?.('[data-tq-review-card][data-tq-act-state="waiting"]') || []) {
    const k = c.getAttribute("data-tq-review-card");
    if (!k || seen.has(k)) continue;
    seen.add(k);
    if (!out && !c.closest("[inert]") && !c.parentElement?.closest("[data-tq-review-card]")) out = c;
  }
  return out;
};
export const revealAt = (view, el) => {
  const end = Math.max(0, view.scrollHeight - view.clientHeight), b = el.getBoundingClientRect(), v = view.getBoundingClientRect();
  const top = b.top - v.top + view.scrollTop, foot = b.bottom - v.top + view.scrollTop;
  const want = foot - top + 16 <= view.clientHeight ? foot + 8 - view.clientHeight : top - 8;
  return Math.round(Math.max(view.scrollTop, Math.min(end, want)));
};
// THE CHAT'S OWN LIST ON THE PAGE (GeneralWorkspace): what is drawn is the server's list (conversation.items), with two things of the page's -
// THE LIST ASKED LAST: the one this view last read, or one read ahead with its task as he came back to it (taskDetail.prefetchTask) - an older
// read is never drawn over a newer one (the owner's live task, 2026-11-12: he left a task and came back); `_at` is when each was ASKED
export const newerList = (a, b) => (!a ? b || null : !b ? a : (b._at || 0) > (a._at || 0) ? b : a);
// ...WHAT A CHAT MAY PAINT BEFORE ITS OWN READ LANDS (the owner, 2026-11-13: a long task opened on messages from his last visit, the rest
// coming in after - "if you need time to load full convo then just spin, don't open with weird data"): only a list read a moment ago - the
// view drawn again as its session starts, one read ahead for Next. An older one is not painted; the chat spins until its read lands
export const HELD_FOR = 15000;
export const paintable = (own, ahead, now = Date.now()) => newerList(own && now - (own._at || 0) < HELD_FOR ? own : null, ahead || null);
/* ...AND HIS OWN LINES: a line it sent is drawn at once - in the conversation when the agent was at rest (it is heard as it is sent, its turn
   under it), by the box when a turn was at work - and the server's copy takes over by the same name.
   ...ABOVE THE TURN HIS LINE BEGAN (the owner's live task, 2026-11-12: back on a task, he typed - the dots stood above "try now"): a read that
   already has that turn starting, with nothing in it, and not yet his line - the line goes over it, never under */
export const withMine = (list, mine) => {
  const items = list?.items || [], pending = list?.pending || [], known = new Set([...items, ...pending].map((x) => x.id));
  const own = mine.filter((l) => !known.has(l.id));
  // ...A LINE WHOSE SEND FAILED STAYS WHERE IT STANDS, in its own words (the owner's live task, 2026-11-12: it went down by the box, red, the
  // app's error glued to his words): the failure is one line under it with Try again (ConvLine), and no turn starts under it
  const rest = own.filter((l) => l.rest), wait = own.filter((l) => !l.rest);
  // ...and the turn it begins under it while the server's read has none yet - at rest, or at work in the beat before his line is filed there
  const live = (x) => x?.kind === "turn" && ["starting", "working"].includes(x.state);
  const tail = rest.some((l) => !l.err) && (!list?.working || !live(items.at(-1))) ? [{ id: `t:${rest.at(-1).id}:0`, kind: "turn", state: "starting", mine: true, steps: [], text: "", cards: [], started: +rest.at(-1).at / 1000 }] : [];
  const at = items.length && rest.length && ((x) => x.kind === "turn" && ["starting", "working"].includes(x.state) && !x.text && !(x.steps || []).length)(items.at(-1)) ? items.length - 1 : items.length;
  // ...AND A REPLY DRAFT ABOVE IT GREYS IN ITS PLACE FROM THE SAME FRAME (the owner, 2026-11-12: "grey out buttons right away"): what the
  // server does as it hears the line (proposals.set_aside_drafts), drawn before its read comes back - its buttons stood lit ~300 ms
  // ...a line sent while a turn works too (the owner, 2026-11-16: "The second a new prompt comes in ... it should gray out the action card but never move")
  // ...the same card, its buttons greyed, no line saying why (the owner, 2026-11-18): the server marks each card his line would grey (`aside`)
  const by = own.findLast((l) => !l.err);
  // ...ONLY A CARD THAT STOOD BEFORE HIS LINE (a walk, 2026-11-18): a Post card raised twelve seconds after his line was drawn greyed "you wrote
  // ... after it" - he never saw it lit. A card from his line's own second on is the answer to it (the server's rule: proposals._older)
  const before = (c) => !c.at || +new Date(String(c.at).replace(" ", "T")) + 1000 <= +new Date(by.at);
  const aside = (c) => (by && c.status === "pending" && c.aside && before(c) ? { ...c, status: "passed" } : c);
  // ...AND HIS LINE KEEPS ITS WORDS THROUGH THE SWAP (the owner, live 2026-11-20: his line showed, vanished, came back): the server places his
  // line the moment it is heard and fills its words a beat later, when its row is filed - in that beat its item had no words and drew nothing.
  // One identity from the send: the server's item takes the place, the words he sent stay in it until the server's own arrive
  const sent = new Map(mine.map((l) => [l.id, l]));
  const said = (x) => (x.kind === "line" && !String(x.text || "").trim() && sent.has(x.id) ? { ...x, text: sent.get(x.id).text, files: x.files?.length ? x.files : sent.get(x.id).files || [] } : x);
  const greyed = items.map((x) => (x.kind === "card" ? aside(x) : x.kind === "turn" && (x.cards || []).length ? { ...x, cards: x.cards.map(aside) } : said(x)));
  return { items: [...greyed.slice(0, at), ...rest, ...greyed.slice(at), ...tail], pending: [...pending, ...wait] };
};
// THE BASIC FLOW OF WHAT THE PAGE DRAWS (conversation.flow_breaks, the page's half): his newest line has no turn at work above it, and
// nothing already drawn changes place or has anything new drawn above it (`was`: the list drawn before). [] when it reads like a chat
export const flowBreaks = (now, was = null) => {
  const xs = now?.items || [], out = [], ids = xs.map((x) => x.id), live = (x) => x.kind === "turn" && ["starting", "working"].includes(x.state);
  const his = xs.map((x) => x.kind === "line").lastIndexOf(true);
  xs.slice(0, Math.max(his, 0)).forEach((x) => { if (live(x)) out.push(`a: the turn at work ${x.id} stands above his newest line ${ids[his]}`); });
  if (!was) return out;
  const old = (was.items || []).map((x) => x.id), set = new Set(old), kept = old.filter((i) => ids.includes(i));
  if (JSON.stringify(ids.filter((i) => kept.includes(i))) !== JSON.stringify(kept)) out.push("f: items already drawn changed their order");
  const top = Math.max(-1, ...kept.map((i) => ids.indexOf(i)));
  ids.slice(0, Math.max(top, 0)).forEach((i) => { if (!set.has(i)) out.push(`f: ${i} is drawn above ${ids[top]}, which was already there`); });
  old.forEach((i) => { const x = was.items.find((y) => y.id === i); if (!ids.includes(i) && !(live(x) && !x.text && !(x.steps || []).length)) out.push(`c: ${i} was on the canvas and is gone`); });
  return out;
};
// THE WAITING ROOM'S MESSAGES ARE COUNTS ON THEIR SENDER'S CHIP (the owner, 2026-11-12: "From Cat Priem · 2 new"): what came in and the agent
// has not heard yet, one chip per sender - his own replies on another channel one per channel ("You on WhatsApp · 1") - each naming the
// items it stands for (`ids`), so one item is in one place. `came`: the label of the chip the box already wears for where the task came
// from - a sender's count joins it rather than stand beside it
const CHANNELS = { email: "email", whatsapp: "WhatsApp", teams: "Teams", telegram: "Telegram", slack: "Slack", sms: "SMS" };
export const waitingChips = (pending, came = "") => {
  const by = new Map();
  for (const x of pending || []) {
    if (x.kind !== "arrival") continue;
    const base = x.own ? `You on ${CHANNELS[String(x.channel || "").toLowerCase()] || x.channel || "another channel"}` : `From ${x.who || "someone"}`;
    by.set(base, [...(by.get(base) || []), x.id]);
  }
  return [...by].map(([base, ids]) => ({ key: base, came: !!came && base === came, ids,
    label: `${base} · ${ids.length}${base.startsWith("You on") ? "" : " new"}` }));
};
// THE WORKING LINE SAYS WHAT IS HAPPENING, AND WHAT WE ARE WAITING FOR (the owner, 2026-11-12: "in summary it says what its doing while it's
// working instead of just ... which means nothing"; and on every level, "what it's doing and what are we waiting for"): one line beside a turn's
// dots, from what the list already holds - what the turn waits on him for (`ask`), else the newest step at work in its own words
// (agentSteps.stepLabel), else the model writing; a turn not begun yet waits for its agent to start. Plain code, never a model call
// ...but only the CHAT'S FIRST turn says it waits for its agent (the owner, 2026-11-16, mid-conversation on a session gone idle: "Waiting for the
// agent to start" is the app's mechanics) - a `later` turn starting is the work going on, and reads as the turn it becomes: bare dots stood
// over it, then words (the walks, 2026-11-17). One whose CLI is opening is not `later` (ConvTurn), so a later line never steps back
// `doing`: the answer it is writing, while that is the newest thing it did (conversation `doing`)
// ...AND NEVER THE WORDS OF A ROW IN SIGHT (the status walk, 2026-11-18: a short thought's row and the line under it read "The budget note comes
// first, then the archive" at one beat; with the fold opened, "Reading budget.md" stood as a row and again on the line under it at every tool
// beat). One structural test, for a thought and a step alike: is the row that holds those words drawn open right now - a turn's rows stand open
// while it has no work to fold (TurnWorkView), and inside a fold he opened or the dock's trail (`open`); shut in the fold, the line names it
// ...AND A CALL THAT HAS WAITED A WHILE SAYS FOR HOW LONG (another owner's machine, 2026-11-29: "opened youtube.com", then five minutes with no
// word until he pressed Stop - "regardless it should say what it's struggling with"): past WAIT_SAID seconds the call at work is said with its
// wait - "Opening youtube.com in the browser - 25s" - from its row's own start (`at`, epoch seconds) on the clock `now` (ms)
export const WAIT_SAID = 5;
const waited = (st, now) => { const s = now && st?.at ? Math.floor(now / 1000 - st.at) : 0; return s >= WAIT_SAID ? s : 0; };
// ...AND A MODEL ANSWERING SLOWER THAN ITS USUAL IS SAID BESIDE IT (the owner, 2026-12-04: a hard model at 45-60 s a call read as stuck): the
// task's status says it while its calls are slow (taskstate `slow`, aiusage.pace), and it goes once they are back to usual
// ...AND ITS START IS PENDING ONLY WHERE THE SERVER SAYS ITS AGENT IS OPENING (chatlog._now `opening`), or where the page drew the turn itself
// before any read (`mine`): a server turn still "starting" with its CLI up is a hand-over a beat from done (task chat, 2026-12-08: "Waiting for
// the agent to start" stood under an answered question while its agent was already at work)
// ...AND A TURN AT WORK THAT HAS DRAWN NOTHING YET - no words, step, card, question or failure - has no head of its own: its dots say it works
export const unborn = ({ drawn = [], said = "", marks = [], ask = null, asked = null, t = {} } = {}) =>
  !hasParts(drawn) && !said && !marks.length && !ask && !asked?.length && !t.fail;
export const startPending = (t) => !!t?.opening || (t?.state === "starting" && !!t.mine);
export const workingLine = (parts, label, { slow = "", ...o } = {}) => {
  const line = working_(parts, label, o);
  return slow && !o.ask ? `${line.replace(/…$/, "")} · ${slow}` : line;
};
const working_ = (parts, label, { starting = false, later = false, ask = "", thinking = "", open = false, now = 0 } = {}) => {
  if (ask) return ask;
  // the newest thing the turn did: its last step, or an edit made after it (an edit is a part of its own, editRow)
  const newest = (parts || []).flatMap((p) => (p.type === "work" ? (p.steps || []).map((st) => ({ st, row: String(label(st) || "") }))
    : p.type === "edit" ? [{ edit: p, row: p.summary }] : [])).at(-1);
  const inSight = open || workCount(parts) === 0;
  const say = (line, held) => (line && !(inSight && flat(newest.row).includes(flat(line))) ? line : held);
  // ...an edit being made, or a step at work, is the newest thing at work, in its own words (editRow `running`, stepLabel)
  if (newest?.edit?.running) return say(newest.edit.summary, "Working…");
  if (newest?.st?.status === "running") {
    const line = say(newest.row.split(/\r?\n/)[0].trim(), "Working…"), s = waited(newest.st, now);
    return s ? `${line.replace(/…$/, "")} - ${elapsedText(s * 1000)}` : line;
  }
  // ...and WHAT IT IS THINKING, while that is the newest thing it does (the owner, 2026-11-16: "Thinking..." for three minutes with nothing else):
  // the thought's latest words, as it writes them (chatlog._now `thinking`) - the one place a thought reads, never a step row (conversation._said)
  if (thinking && thinkingLine(thinking)) return thinkingLine(thinking);
  return !newest && starting && !later ? "Waiting for the agent to start" : "Thinking…";
};
const flat = (t) => String(t || "").replace(/\s+/g, " ").replace(/[.…]+$/, "").trim();
// a thought as one short line: its last sentence, cut at a word
export const thinkingLine = (text) => {
  // ...never Taskuary's own marker as it streams in (the goal walk on Codex, 2026-11-22: "Writing: [["): words stop where one opens, even half-written
  const t = String(text || "").replace(/\[\[[\s\S]*$|\[$/, "").replace(/\s+/g, " ").trim().replace(/[.…]+$/, "");
  const s = t.split(/(?<=[.!?])\s+/).filter(Boolean).at(-1) || "";
  return s.length > 110 ? `…${s.slice(-108).replace(/^\S*\s/, "")}` : s;
};
// WHERE THE AGENT'S QUESTION IS DRAWN (the owner, 2026-11-13: "never ever pin items on the bottom of the chat"): in the turn that asked it,
// which the list names (conversation.items `asking.turn`) - "" only while that turn is not in what is drawn (a read behind, a chat with no
// turn yet), when it stands under everything as it did
export const askTurn = (asking, items) => (asking?.turn && (items || []).some((x) => x.kind === "turn" && x.id === asking.turn) ? asking.turn : "");
// ...and A MISSING FACT IS ONE QUESTION (the owner's rule; recorded on the real CLI, 2026-11-15): while the agent waits on his answer, the reply
// it could not write yet - no words, no email beside it - is not drawn under the question as an empty box over a greyed Send; his answer's
// turn writes it (the server's list leaves it out of the turn the same way, conversation.items)
const words = (r) => String(r?.FinalText || r?.DraftText || "").trim();
export const askedFirst = (asking, reviews = []) => !!asking && !(reviews || []).some((r) => isOpen(r) && (r.Kind === "slot" || ["draft_reply", "draft"].includes(r.Kind) && words(r)));
// THE ONE TURN THAT OFFERS ITS TRY AGAIN (its summary's `retry`): the newest turn, at rest, with nothing of his under it (nothing new is drawn
// above his line), and never one whose own ask, card or letters wait: those ARE the step. What a turn left on him ("For you to do") is not this
// one's: each turn says its own, settled once by the list (conversation.left_on_him)
export const onYouTurn = (items, { askAt = "", lettersAt = "", landAt = "" } = {}) => {
  const xs = items || [], i = xs.map((x) => x.kind === "turn").lastIndexOf(true), t = xs[i];
  if (!t || ["starting", "working"].includes(t.state) || xs.slice(i + 1).some((x) => x.kind !== "arrival")) return "";
  return [askAt, lettersAt, landAt].includes(t.id) || (t.cards || []).some((c) => c.status === "pending") ? "" : t.id;
};
// ...what a turn at work waits on HIM for, in words: the step its session is stopped at, a sign-in, a question
// ...(a question the agent asked before is no wait while it works: the recorded walk, 2026-11-12, read "Waiting for your answer" over a turn
// already at work on his answer - only a step it is stopped at, or a sign-in on the page, holds a turn at work)
export const waitingOn = (list) => (isSignin(list?.asking) ? (list.asking.named ? list.asking.text : "Waiting for you to sign in") : "");      // ...a step the agent named, by its name
