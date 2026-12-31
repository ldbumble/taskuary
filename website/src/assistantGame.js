// THE LINE - Taskuary's game. Everything that waits on you stands in a line at your desk, one real item each; you deal with whoever is in
// front, they leave, the next steps up. This file is the rules and nothing else: who stands in the line and in what order, what a round is,
// what is remembered. GameScene draws the office, gameItem the card, AssistantGame presses the real endpoints. Pure: test/assistantGame.test.mjs
//
// ONLY A THING DEALT WITH COUNTS. The first game counted what you had looked at, so a reply sent left its bar where it was. And no clock runs:
// a game that pays for speed pays for sending a reply unread.
import { isAgentKind, levelOf, onYou, toRead, waitsOnYou } from "./lanes.js";
import { isFailed, isOpen, isWent, viewOf } from "./cardView.js";
import { localDay, tsMs } from "./dates.js";
import { plural } from "./timeWords.js";

export const ROUND = 5;         // how many make a round: small enough to finish between two meetings
const BUNDLE = 6;               // how many FYIs come up together, read with one press

// ...the header's "on you", and with it two the rail leaves to its rows: a draft still waiting for your press on a chat that is over, and an
// agent's finished work, there to be closed. Both are one press from done, and a line that skipped them was never empty when it said so
const forYou = (i) => onYou(i) || (!i.settling && levelOf(i) === "task" && (waitsOnYou(i) || (isAgentKind(i.kind) && i.kind !== "agent")));

// Who is in the line, in the rail's own order: what is for you, then the reports, then the FYIs in bundles. An agent at work, a task waiting on
// somebody else and one put away for later wait on nobody here.
export function visitorsOf(items = []) {
  const one = (item) => ({ key: item.key, item });
  const read = items.filter((i) => !forYou(i) && toRead(i) && !i.surfaced), fyi = read.filter((i) => levelOf(i) === "fyi" && i.kind !== "fyis");
  const bundles = [];
  for (let n = 0; n < fyi.length; n += BUNDLE) {
    const part = fyi.slice(n, n + BUNDLE);
    bundles.push(part.length === 1 ? one(part[0]) : { key: `fyis:${part[0].key}`, item: { key: `fyis:${part[0].key}`, kind: "fyis", lane: "fyi", items: part } });
  }
  return [...items.filter(forYou).map(one), ...read.filter((i) => !fyi.includes(i)).map(one), ...bundles];
}

// ── a visit: what you did in the line since you opened it ───────────────────────────────────────────
export const freshRun = () => ({ at: null, gone: {}, back: [], round: [], rounds: 0 });
// somebody you dealt with stands in line again only for something newer than your press - the task you left open does not come straight back
const isBack = (run, v) => { const t = run.gone[v.key]; return !t || tsMs(v.item.since || v.item.when) > t; };
// ...the one in front stays in front while the line moves behind them; whoever you let wait is at the back, in the order you sent them there
export function lineOf(visitors, run) {
  const here = visitors.filter((v) => isBack(run, v)), rank = (v) => (v.key === run.at ? -1 : run.back.indexOf(v.key) + 1);
  return here.map((v, n) => [rank(v), n, v]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(([, , v]) => v);
}
// ...and one whose card you have begun on is not taken away because the list moved on without it: a reply that has just gone takes its row off the
// list while the card is still asking whether that was everything
export const withHeld = (line, held, begun) => (held && begun && !line.some((v) => v.key === held.key) ? [held, ...line] : line);
export const call = (run, key) => ({ ...run, at: key, back: run.back.filter((k) => k !== key) });
// Browsing doesn't reorder the queue or touch a task. Only calling changes the desk.
export function browseLine(line, selected, step) {
  if (line.length < 2) return null;
  const at = Math.max(0, line.findIndex((v) => v.key === selected));
  return line[(at + step + line.length) % line.length].key;
}
export const letWait = (run, key) => ({ ...run, at: null, back: [...run.back.filter((k) => k !== key), key] });
// `move` null: they left without being dealt with (an agent is drafting their reply, or it was settled somewhere else) - no mark in the round
export const leave = (run, v, move, now = Date.now()) => ({ ...run, at: null, back: run.back.filter((k) => k !== v.key),
  gone: { ...run.gone, [v.key]: now }, round: move ? [...run.round, { key: v.key, title: titleOf(v), move }] : run.round });
export const roundOver = (run, left) => run.round.length >= ROUND || (!left && run.round.length > 0);
export const nextRound = (run) => ({ ...run, round: [], rounds: run.rounds + 1 });

// what a press on a review came to, off its card's own view, never its raw status: a failed act is `superseded` there, and read as anything but
// pending it was stamped Approved. "stays": still waiting, under way, or failed - its card is where it says so and where the way on is
export const cameTo = (r) => (r && isWent(r) ? "went" : r && (isOpen(r) || isFailed(r)) ? "stays" : "over");
export const underWay = (r) => !!r && viewOf(r).state === "pressed";

// ...what a finished agent said last: every line since yours, off the task's own conversation - the ask alone gives nothing to close it on
export function agentSaid(items = []) {
  const from = items.findLastIndex((i) => i.kind === "line") + 1;
  return items.slice(from).filter((i) => i.kind === "turn").flatMap((i) => i.steps || []).filter((s) => s.k === "said" && s.text).map((s) => s.text).join("\n\n");
}

export const titleOf = (v) => (v.item.kind === "fyis" ? `${v.item.items.length} things to know` : v.item.title || "");
export const whoOf = (v) => (v.item.kind === "fyis" ? "The mail" : v.item.who || "");

// ── what a press came to: the stamp on the card, and how a round counts it ──────────────────────────
export const MOVES = {
  sent: { stamp: "Sent", says: (n) => `${plural(n, "reply", "replies")} sent` },
  approved: { stamp: "Approved", says: (n) => `${n} approved` },
  handed: { stamp: "Handed over", says: (n) => `${n} handed to an agent` },
  answered: { stamp: "Answered", says: (n) => `${plural(n, "agent")} answered` },
  done: { stamp: "Done", says: (n) => `${n} done` },
  kept: { stamp: "On your list", says: (n) => `${n} put on your list` },
  read: { stamp: "Read", says: (n) => `${n} read` },
  later: { stamp: "For later", says: (n) => `${n} put off` },
  passed: { stamp: "Passed on", says: (n) => `${n} passed on` },
};
export const roundSays = (round) => Object.entries(MOVES).map(([k, m]) => [round.filter((r) => r.move === k).length, m]).filter(([n]) => n).map(([n, m]) => m.says(n)).join(", ");
// the server's own words for an item (concierge chips), as the move each one is here
export const VERB_MOVE = { close: "done", defer: "later", watch: "later", not_ours: "passed", not_ours_sender: "passed", block_sender: "passed", mine: "kept",
  report_off: "passed", regular_agent: "handed", coding_agent: "handed", continue: "handed" };

// ── which button leads: one, two beside it, the rest behind More ───────────────────────────────────
const LEADS = { asked: ["reply", "regular_agent", "coding_agent", "close"], other: ["regular_agent", "coding_agent", "reply", "close"], closing: ["close"] };
export function movesFor(item, chips = [], { decided = false } = {}) {
  const has = chips.filter((c) => c.verb !== "next" && c.verb !== "redraft"), of = (v) => has.find((c) => c.verb === v);
  const closing = ["wrapup", "agentdone"].includes(item.kind) || !has.some((c) => c.verb.endsWith("_agent"));
  // ...a card that already holds its own Send leads by itself: the row under it only offers the ways round it
  const known = LEADS[closing ? "closing" : item.lane === "asked" ? "asked" : "other"].map(of).filter(Boolean).slice(0, 3);
  // ...an item with none of those (the Advisor's idea) leads with the first two it has: a card is never only a menu
  const lead = decided ? [] : known.length ? known : has.slice(0, 2);
  return { lead, more: has.filter((c) => !lead.includes(c)) };
}

// ── what is remembered: how many, today and in all. The day is the player's own - it turned at midnight UTC, 7 PM in New York ─────
export const THINGS = [
  { key: "plant", at: 5, name: "A plant" }, { key: "lamp", at: 12, name: "A reading lamp" }, { key: "coffee", at: 25, name: "A coffee machine" },
  { key: "shelf", at: 40, name: "A bookshelf" }, { key: "cat", at: 60, name: "A cat" }, { key: "records", at: 90, name: "A record player" },
  { key: "fish", at: 130, name: "A fish tank" }, { key: "arcade", at: 180, name: "An arcade machine" },
];
export const thingsAt = (cleared) => THINGS.filter((t) => cleared >= t.at);
export const nextThing = (cleared) => THINGS.find((t) => cleared < t.at) || null;

const dayOf = (now) => localDay(new Date(now).toISOString());
export const freshScore = (now = Date.now()) => ({ cleared: 0, day: dayOf(now), today: 0, days: 0, best: 0 });
const yesterday = (now) => { const d = new Date(now); d.setDate(d.getDate() - 1); return dayOf(d); };
// the score as it reads today: a new day starts at nothing, and the days in a row hold only if yesterday had one
export const scoreNow = (s, now = Date.now()) => (s.day === dayOf(now) ? s : { ...s, today: 0, day: dayOf(now), days: s.today && s.day === yesterday(now) ? s.days : 0 });
export function count(score, now = Date.now()) {
  const s = scoreNow(score, now), today = s.today + 1;
  return { ...s, cleared: s.cleared + 1, today, days: s.today ? s.days : s.days + 1, best: Math.max(s.best, today) };
}

const KEY = "taskuary.line.v1", OLD = "taskuary.assistantGame.v1";
// ...what the first game's moves really dealt with comes along: a player keeps the office they earned
const FINISHED = ["approve", "answer", "dispatch", "followup", "done", "set", "read", "file", "rest", "sort", "wrap"];
export function loadScore(store = globalThis.localStorage, now = Date.now()) {
  try {
    const s = JSON.parse(store?.getItem(KEY) || "null"), old = s ? null : JSON.parse(store?.getItem(OLD) || "null");
    return { ...freshScore(now), ...(typeof s?.cleared === "number" ? s : {}), ...(old?.by ? { cleared: FINISHED.reduce((n, k) => n + (Number(old.by[k]) || 0), 0) } : {}) };
  } catch { return freshScore(now); }
}
export const saveScore = (s, store = globalThis.localStorage) => { try { store?.setItem(KEY, JSON.stringify(s)); } catch { /* a private window still plays */ } };

// what Copy result copies: counts only - never a name, a subject or a sender
export const shareText = (round, score) => `Cleared ${plural(round.length, "thing")} in Taskuary: ${roundSays(round)}. ${score.today} today.`;
