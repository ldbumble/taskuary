// WHAT A REPLAY MAY KNOW OF A TASK (the owner, 2026-12-25: "it also hides all the anything secret in there"). A replay is made to be seen by
// strangers, and no scrub can know every name an agent came across - so nothing is scrubbed here: the task's own words never enter. Its chat is
// read into kinds (a list of our own, replayKinds.STEP) and numbers (how many, how long, lines added and removed), and that is all that
// leaves this file. A tool, a file, a person or a system this app has never heard of is "Used a tool". The one sentence on the film is ours, or
// the one its owner types over it. Pinned in test/replay.test.mjs with a chat whose every word is poison.
import { eventsOf, turnParts, turnSteps } from "./chatStream.js";
import { STEP } from "./replayKinds.js";
import { plural } from "./timeWords.js";

// describeCall's kinds (agentSteps.js) -> the film's. One not named here is `tool`; null is no step of the work
const KIND = { read: "read", skill: "read", search: "search", list: "search", web: "web", page: "web", mail: "mail", sync: "mail", data: "data", task: "data", edit: "edit", write: "edit",
  delete: "edit", move: "edit", run: "run", plan: "plan", helper: "helper", email: "wrote", reply: "wrote", post: "wrote", note: null, error: null, thought: null, said: null };
const kindOf = (k) => (Object.hasOwn(KIND, k) ? KIND[k] : "tool");
const WRITTEN = ["draft", "draft_reply", "slot", "outbound"], WENT = ["approved", "edited", "sent", "answered"];
const whole = (n) => (Number.isFinite(+n) && +n > 0 ? Math.min(1e7, Math.round(+n)) : 0);
// a time as the log gives it - seconds, or its own clock's words - as seconds
const secs = (v) => { const n = typeof v === "number" ? v : Date.parse(String(v || "").replace(" ", "T")) / 1000; return Number.isFinite(n) && n > 1e9 ? n : 0; };

// ...a card is what was put to him, and - only where he pressed it himself - his yes
const cardSteps = (c) => {
  const his = WENT.includes(c?.status) && !c.view?.auto && ["owner", "you"].includes(String(c.row?.DecidedBy || "").toLowerCase());
  return [WRITTEN.includes(c?.what) ? "wrote" : "ask", ...(his ? ["press"] : [])];
};

// ...agentSteps calls a draft, a form or a meeting set up an `edit` too: only one that changed a file is a file changed, counted once however
// often it was changed. A draft is said by its card, never twice
const fileOf = (raw) => raw.file || raw.args?.file_path || raw.args?.path || raw.args?.filePath || "";
function workStep(s, raw, files) {
  const k = kindOf(s.kind), said = String(s.summary || ""); if (k !== "edit") return k && { k };
  if (s.own || !/^(Changed|Wrote|Edited) /.test(said)) return /^Drafted /.test(said) ? null : { k: "tool" };
  const many = +(/^Changed (\d+) files$/.exec(said)?.[1] || 1);
  if (many > 1) for (let i = 0; i < many; i += 1) files.add(`${s.id}:${i}`); else files.add(String(fileOf(raw) || s.id));
  return { k };
}

// the turn's parts, as its chat draws them (chatStream.turnParts), as kinds and numbers - `files` counts names and keeps none
function partSteps(p, raw, files) {
  if (p.type === "work") return p.steps.filter((s) => !["error", "refused", "notdone", "never"].includes(s.status)).map((s) => workStep(s, raw, files)).filter(Boolean);
  if (p.type === "edit") { files.add(String(p.file || p.path || p.id)); return [{ k: "edit", add: whole(p.plus), del: whole(p.minus) }]; }
  if (p.type === "view" || p.type === "files") return [{ k: "make" }];
  if (p.type === "plan") return [{ k: "plan" }];
  if (p.type === "exchange") return [{ k: "helper" }];
  return [];
}

const CHAT = ["teams", "slack", "whatsapp", "telegram", "sms", "chat", "imessage", "discord", "signal"];
const cameAs = (items) => { const x = (items || []).find((i) => ["arrival", "line"].includes(i.kind)); if (!x) return "routine"; if (x.kind === "line" || x.own) return "you";
  return CHAT.includes(String(x.channel || "").toLowerCase()) ? "inchat" : "inmail"; };

// how long a turn worked: the time its head says it ran, less what it stood waiting for a press on its cards - that time is his
function worked(x) {
  const from = secs(x.started), end = from + (Number(x.ran) || 0); let wait = 0, seen = from;
  if (!from) return 0;
  for (const [a, b] of (x.cards || []).map((c) => [secs(c.at), secs(c.row?.DecidedAt || c.decided)]).filter(([p, q]) => p && q > p).sort((p, q) => p[0] - q[0])) {
    const since = Math.max(a, seen), till = Math.min(b, end); if (till > since) { wait += till - since; seen = till; }
  }
  return Math.max(0, end - from - wait);
}

// Is there anything to play: an agent's last turn ended well, and none is at work
export const canReplay = (items) => { const ts = (items || []).filter((x) => x.kind === "turn"); return ts.at(-1)?.state === "done" && !ts.at(-1).fail && !ts.some((t) => ["working", "starting"].includes(t.state)); };

// {came, steps: [{k, at, add?, del?}], timed, secs, files, presses, end} - or null where there is nothing to play
export function replayFacts(items) {
  if (!canReplay(items)) return null;
  const steps = [], files = new Set(); let clock = 0, presses = 0;
  const cards = (list) => (list || []).forEach((c) => cardSteps(c).forEach((k) => { if (k === "press") presses += 1; steps.push({ k, at: clock }); }));
  for (const x of items) {
    if (x.kind === "card") { cards([x]); continue; }
    if (x.kind !== "turn") continue;
    const from = steps.length, left = [...(x.cards || [])]; let planned = false;
    for (const s of turnSteps(x)) {
      for (const p of turnParts(eventsOf([s], false))) for (const step of partSteps(p, s, files)) {
        if (step.k === "plan" && planned) continue;                                       // ...one plan a turn, however often it was ticked
        planned ||= step.k === "plan"; steps.push(step);
      }
      const here = left.filter((c) => c.after && c.after === s.id); cards(here); here.forEach((c) => left.splice(left.indexOf(c), 1));
    }
    // ...and its last words, where no card says them
    if (!x.cards?.length && (x.answer || turnSteps(x).at(-1)?.k === "said")) steps.push({ k: "answer" });
    cards(left);
    // ...a finished turn keeps how long it ran and no step's own time (chatlog.detailed): its steps are spread over its work, and end on it
    const n = steps.length - from, w = worked(x); for (let i = 0; i < n; i++) steps[from + i].at = clock + (w * (i + 1)) / n;
    clock += w;
  }
  if (!steps.length) return null;
  const has = (k) => steps.some((s) => s.k === k), total = Math.round(clock), came = cameAs(items), last = steps.findLast((s) => ["wrote", "make", "edit"].includes(s.k))?.k || "";
  const sent = has("press") && steps.at(-1).k === "press";
  const end = files.size > 0 && has("edit") ? "edit" : last === "wrote" ? (sent ? "sent" : "wrote") : last === "make" ? "make" : "done";
  return { came, steps: steps.map((s) => ({ k: Object.hasOwn(STEP, s.k) ? s.k : "tool", at: Math.round(s.at), ...(s.add ? { add: s.add } : {}), ...(s.del ? { del: s.del } : {}) })), timed: total >= 10, secs: total, files: files.size, presses, end };
}

// ── the film's few words, all of them ours ──────────────────────────────────────────────────────────────────────────────
const SAID = {
  sent: (f) => ["Reply sent", f.came === "inmail" ? "Answered an email" : "Answered a message"], wrote: () => ["Reply ready", "Drafted the reply"],
  edit: (f) => [`${plural(f.files, "file")} changed`, `Changed ${plural(f.files, "file")}`], make: () => ["Ready to look at", "Made a report"], done: () => ["Answer ready", "Found the answer"],
};
export const HEADLINE_N = 60;
export const headlineOf = (facts) => SAID[facts.end](facts)[1];
// a run's length: "48s", "14 min", "2h 05m"
export const lasted = (s) => (s < 90 ? `${Math.round(s)}s` : s < 5400 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)}h ${String(Math.round((s % 3600) / 60) % 60).padStart(2, "0")}m`);
// ...as the film takes them: `headline` his own sentence, or ours; each number with how it counts up
export function filmFacts(facts, headline = "") {
  const add = facts.steps.reduce((n, s) => n + (s.add || 0), 0), n = facts.steps.length, up = (v) => (u) => Math.round(v * u).toLocaleString("en"), few = facts.secs < 90;
  return { came: facts.came, steps: facts.steps, timed: facts.timed, made: SAID[facts.end](facts)[0], headline: String(headline || "").replace(/\s+/g, " ").trim().slice(0, HEADLINE_N) || headlineOf(facts),
    stats: [...(facts.timed ? [{ of: (u) => (few ? `${Math.round(facts.secs * u)}s` : u >= 1 ? lasted(facts.secs) : lasted(Math.max(90, facts.secs * u))), say: "of agent work" }] : []), { of: up(n), say: n === 1 ? "step" : "steps" },
      ...(add ? [{ of: up(add), say: add === 1 ? "line written" : "lines written" }] : []), ...(facts.presses ? [{ of: up(facts.presses), say: facts.presses === 1 ? "press from you" : "presses from you" }] : [])] };
}
