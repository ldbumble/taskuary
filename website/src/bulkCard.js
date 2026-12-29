// ONE CARD FOR A BULK JOB (taskuary/bulkcard.py; the owner, 2026-11-16: "For a job that is a bulk process you should be able to review a few of
// them and then send them all out ... On the bulk version, the send should show a progress bar in the action card"). The reading of it, kept
// apart from BulkCard.jsx so it is tested alone: a row in a line, the press's words, where the run stands.
import { handed, rowState, running } from "./cardView.js";
export { rowState, running };
import { actionFor } from "./actionCard.js";
import { cardWhy, proposalFrom } from "./reviewProposal.js";
import { bareAddresses, drawnEnvelope } from "./replyDelivery.js";
import { plural } from "./timeWords.js";
import { label } from "./buttons.js";

const env = (r) => { try { return JSON.parse(r?.Deliver || "{}") || {}; } catch { return {}; } };
const one = (w) => String(w || "").split(/\r?\n/).map((x) => x.trim()).find(Boolean) || "";
// a row as the list shows it: whom or what it goes to, its one line, and what to check before the press
export const rowOf = (r) => {
  if (r.Kind !== "action") {
    const e = env(r), to = (Array.isArray(e.to) ? e.to : [e.to]).filter(Boolean).join(", ") || r.FromEmail || "";
    const target = [to, ...["cc", "bcc"].flatMap(k => e[k]?.length ? [(k === "cc" ? "Cc " : "Bcc ") + [].concat(e[k]).join(", ")] : [])].join(" · ");
    const guessed = new Set(bareAddresses(e.guessed).map(a => a.toLowerCase()));
    const warn = guessed.size && [to, e.cc, e.bcc].some(field => bareAddresses(field).some(a => guessed.has(a.toLowerCase())));
    return { id: r.ReviewId, target, line: e.subject || one(r.DraftText), flags: warn ? ["address guessed"] : [] };
  }
  const p = proposalFrom(r) || {};
  if (p.action === "shell_act" && p.command) return { id: r.ReviewId,
    target: p.system_offer?.system || p.shell || "Command", line: one(p.command), flags: [] };
  const target = [p.repo && (p.number != null ? `${p.repo}#${p.number}` : p.repo), p.to, p.target].filter(Boolean).join(" · ");
  // ...an act that names nobody goes to its system, by the name its card has (a post: "LinkedIn") - never the tool's own id
  return { id: r.ReviewId, target: target || actionFor(p.type)?.title || p.type || p.action || "", line: one(p.title || p.comment || p.body || p.text || p.what || r.Reason), flags: [] };
};
// ...WHAT HE DECIDES A ROW BY, on the row itself, opened or not (the owner, 2026-12-26: "any review of multiple items has to show everything that
// allows users to make decision"): what its agent wrote for it on the card, else its note on that item, and what others wrote on it (taskuary/batch.py
// about). `shared`: the words several rows carry (sharedWhy), said once on the card's face and never as one row's own. An item with neither says so
const flat = (w) => String(w || "").replace(/\s+/g, " ").trim().toLowerCase();
export const aboutOf = (r, shared = "") => {
  const a = r?.About, why = cardWhy(r), own = why && flat(why) !== flat(shared) ? why : "";
  if (!a) return own ? { found: "", note: own, said: [], link: "" } : null;
  return { found: own || a.found || UNSAID, note: "", said: a.said || [], link: a.link || "" };
};
export const UNSAID = "The agent left no explanation for this one.";
// ...the call's own why rides on every item that wrote none (agenttools._many): what two rows or more say is the card's, not a row's
export const sharedWhy = (rows) => { const n = new Map(); for (const w of rows.map(cardWhy)) if (w) n.set(w, (n.get(w) || 0) + 1);
  return [...n].filter(([, k]) => k > 1).sort((x, y) => y[1] - x[1])[0]?.[0] || ""; };
// a row as the card drew it, sent with the one press (taskuary/bulkcard.unlike_drawn): what one card's press sends as `shown`, and its words
export const drawnRow = (r) => (r.Kind === "action" ? { card: proposalFrom(r) } : { card: drawnEnvelope(r), text: r.DraftText ?? "" });
// the press, by the act's own words: "Send 24 emails", "Close 37 issues" (a catalogue press of verb and noun), else "Approve all 5"
// ...AND A CARD OF DIFFERENT ACTS SAYS EACH (the owner, 2026-12-26: three reviewed, two to merge and one to answer): "Merge 2, comment on 1"
const actOf = (r) => (r.Kind !== "action" ? "email" : proposalFrom(r)?.action === "run_tool" ? proposalFrom(r).type : proposalFrom(r)?.action) || "";
const ACTS = { merge_pr: ["merge", "to merge"], comment_issue: ["comment on", "to comment on"], close_issue: ["close", "to close"], email: ["email", "to email"] };
const mixed = (rows, at) => {
  const n = new Map(); for (const r of rows) n.set(actOf(r), (n.get(actOf(r)) || 0) + 1);
  return n.size < 2 ? null : [...n].map(([a, k]) => { const [verb, to] = ACTS[a] || ["run", "to run"]; return at ? `${verb} ${k}` : `${k} ${to}`; }).join(", ");
};
// ...emails nobody can say went, all that is picked: looked for in Sent again, or sent anyway - as a card of one says it (ReviewDecision.jsx)
export const unsure = (picked) => picked.length > 0 && picked.every((r) => r.Kind !== "action" && r.DeliveryState === "unknown");
export const pressOf = (rows, n, picked = rows) => {
  const each = mixed(picked, true);
  if (each) return each[0].toUpperCase() + each.slice(1);
  const r = picked[0] || rows[0] || {};
  if (unsure(picked)) return label("approve", "check");
  if (r.Kind !== "action") return `Send ${plural(n, "email")}`;
  if (proposalFrom(r)?.action === "merge_pr") return n > 1 ? `Merge all ${n}` : "Merge";
  const press = actionFor(proposalFrom(r)?.type)?.press || "", [verb, ...rest] = press.split(" ");
  return rest.length === 1 ? `${verb} ${plural(n, rest[0])}` : press ? `${press} - all ${n}` : `Approve all ${n}`;
};
// ...and what the card holds, by the same words: "24 emails", "30 issues", "6 posts" (a post's press names its network, its kind what it is),
// else "5 steps"
export const countOf = (rows) => {
  const each = mixed(rows, false);
  if (each) return each;
  const r = rows[0] || {}, n = rows.length;
  if (r.Kind !== "action") return plural(n, "email");
  if (proposalFrom(r)?.action === "merge_pr") return plural(n, "pull request");
  const act = actionFor(proposalFrom(r)?.type), rest = (act?.press || "").split(" ").slice(1);
  return plural(n, rest.length === 1 ? rest[0] : act?.kind === "post" ? "post" : "step");
};
// ...WHICH ROWS STAND OPEN in their own card: the first few, to review, and any he opened - never one he shut (`open`: ids he opened, a shut one
// its negative). WAITING, AT WORK OR SETTLED ALIKE (the owner, 2026-11-26: "cards or anything generated on chat never go away"): a row he
// pressed or dismissed in its own card stays open there, saying what came of it, and the ones open stay open through the run - they folded to
// a line the moment one settled, and all of them the moment he pressed (the card shrank under his pointer and grew back at the run's end)
// ...and on a card of different acts the first of each: words about to be posted never stood folded under a list of merges
export const firstOfAct = (rows, i) => rows.findIndex((r) => actOf(r) === actOf(rows[i])) === i;
export const rowOpens = (id, i, { open, sample = 2, first = false }) => open.has(id) || ((first || i < sample) && !open.has(-id));
// ...AND A SET UNDER TABS (taskuary/cardqueue.py sets - each of its rows carries its tab's name, `Tab`): [{key, name, done, no, front}] in the
// order they were raised, the first that waits in front - null for the list card. `step`: the step held on one tab's browser road
// (chatlog.advance, its `card` the tab's review) - that tab waits for his press again, however it read before. And one his press HANDED to its
// agent for the site is not done until it went (cardqueue.handed, as the server's `sets` reads it): the card stays on it till then
export const tabsOf = (rows, run, step = null) => {
  if (!(rows || []).length || !rows.every((r) => r.Tab)) return null;
  const st = rows.map((r) => ((step && step.card === r.ReviewId) || handed(r) ? { waiting: true } : rowState(r, run))), w = st.findIndex((s) => s.waiting);
  // ...and one that is over shows the tab its last press settled (round-3 walk, F4: after a reload it showed the last in the row instead)
  // ...when it went up, for a post handed for the site (cardqueue.went_up: its result's `at`), else his press
  const at = (r) => { try { return String(JSON.parse(r.FinalText || "{}")?.result?.at || r.DecidedAt || ""); } catch { return String(r.DecidedAt || ""); } };
  const front = w >= 0 ? w : rows.reduce((b, r, i) => (at(r) >= at(rows[b]) ? i : b), 0);
  return rows.map((r, i) => ({ key: String(r.ReviewId), name: r.Tab, done: !st[i].waiting, front: i === front, ...(st[i].waiting || st[i].done ? {} : { no: true }),
    ...(st[i].failed && !st[i].waiting ? { failed: true } : {}) }));
};
// ITS RUN AS THE PAGE KNOWS IT NEWEST: what its card's row served, or the count pushed since (taskuary/bulkcard._push) - the pushed one until
// what is served OF THAT SAME RUN (`id`: one press's) has gone further. A push of another run is the newer press's: a retry starts with the rows
// that failed counted again, so by the counts alone the read of the run before it - "5 of 5 · finished" - stood over the one at work
const settled = (run) => (run?.done || 0) + (run?.left || 0);
const far = (run) => settled(run) + (run?.failed || 0);
// Stop and completion can advance the same press without another row landing.
const phase = (run) => ({ running: 1, cancelling: 2, stopped: 3, finished: 3 }[run.state] || 0);
export const newest = (served, pushed, { bothPushed = false } = {}) => {
  if (!pushed) return served;
  if (!served || served.id !== pushed.id) return pushed;
  // A retry clears prior failures one row at a time. Counts can fall, but Stop cannot go backwards.
  if (served.id && phase(served) !== phase(pushed)) {
    const [on, was] = phase(served) > phase(pushed) ? [served, pushed] : [pushed, served];
    // ...while it stops, the row in flight still lands: its count is kept though the read that has it was made before the Stop. An ended run's own counts are final
    return on.state === "cancelling" && settled(was) > settled(on) ? { ...was, state: on.state } : on;
  }
  // Successful and skipped rows stay settled even while old failures are being retried.
  if (served.id && settled(served) !== settled(pushed)) return settled(served) > settled(pushed) ? served : pushed;
  // At equal settled counts a later push can clear a failure from the previous attempt.
  if (bothPushed) return pushed;
  return far(served) > far(pushed) ? served : pushed;
};
// the bar: what of this run is over, of its total
export const progress = (run) => (run?.total ? Math.round((100 * far(run)) / run.total) : 0);

// ── ANY PROCESS IS THIS ONE CARD (the owner, 2026-12-09: "the card should be a bulk card for any purpose and it can display the process"): its bar
// is {shown, value - null while nothing counts it, a moving bar - and said}, a bulk run's or a command's his press started (ProcessCard)
export const bulkBar = (run, { total, waiting = 0, past = false } = {}) => {
  const ran = running(run) || ["finished", "stopped"].includes(run?.state);
  if (!ran) return { shown: false, value: 0, said: `0 of ${total}` };
  const end = run.state === "stopped" ? ` · stopped${waiting && !past ? " - the rest still waits" : ""}` : run.state === "cancelling" ? " · stopping after this one"
    : run.state === "finished" ? " · finished" : "";
  return { shown: true, value: progress(run), said: `${far(run)} of ${run.total} · ${run.done || 0} done`
    + `${run.failed ? ` · ${run.failed} failed` : ""}${run.left ? ` · ${run.left} left out` : ""}${end}` };
};
// ...A COMMAND IN ONE LINE, AS THE SERVER SAYS IT (serve.said): "Running · batch 3/5 · 12 min", "Finished · exit 0 · 47 min", "Failed · exit 1 · 3 min" -
// `more` seconds since it was read, so a running one's time moves between reads
const took = (secs) => { if (secs == null) return ""; const s = Math.floor(secs);
  return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h${s % 3600 >= 60 ? ` ${Math.floor((s % 3600) / 60)} min` : ""}`; };
const PHASES = { running: "Running", finished: "Finished", failed: "Failed", stopped: "Stopped", gone: "Not running now" };
export const runPhase = (st) => st?.phase || (st?.running ? "running" : st?.stopped ? "stopped" : st?.gone ? "gone" : st?.exit === 0 ? "finished" : st?.exit != null ? "failed" : "gone");
export const runSaid = (st, more = 0) => { const ph = runPhase(st);
  return [PHASES[ph], ph === "running" ? (st.progress?.pct === 100 ? "Last step reported 100%" : st.progress?.text || "") : "", ["finished", "failed"].includes(ph) && st.exit != null ? `exit ${st.exit}` : "",
    ph !== "gone" && st.secs != null ? took(st.secs + (ph === "running" ? Math.max(0, more) : 0)) : "",
    ph === "running" && st.quiet_secs >= 60 ? `No new output for ${took(st.quiet_secs)}` : ""].filter(Boolean).join(" · "); };
// ...and its bar: how far its output counts it (serve.progress), a moving bar while it counts nothing; ended, full in how it ended
export const commandBar = (st, more = 0) => {
  const ph = runPhase(st), p = st?.progress;
  return { shown: true, value: ph === "running" ? (p?.pct === 100 ? null : p?.pct ?? null) : ph === "finished" ? 100 : p?.pct ?? 100, said: st ? runSaid(st, more) : "Reading the command…" };
};

