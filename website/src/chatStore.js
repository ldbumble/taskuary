// ONE COPY OF A TASK'S CHAT ON THE PAGE, IN THE SERVER'S ORDER (design gap 2, 2026-12-10: the page kept about ten copies of one task - the list
// each view last read, the server's list under it, one read ahead with the task, one a write let go of - and picked among them by WHEN EACH WAS
// ASKED, its own clock; a card stood lit then greyed, twice for a beat, the header and the chat a read apart). Every answer that says how a
// task's chat stands carries its place in the server's own order (`n`: chatlog.nth - [the log's Rev as that read found it, the count of
// answers]). Here is the one copy: an answer REPLACES it only where its `n` is higher, whichever landed last and whoever asked - the view's own
// read, the open's, the read ahead, a start's answer. Two other writers, each by a row's own id and never a list of its own: a press's answered
// row (settle), and the rows a turn streams as it writes them (stream). No React, so it runs under bare node.
import { applySince } from "./funnelPile.js";

const HELD = new Map(), ASKED = new Map(), EARS = new Map(), AHEAD = new Map(), FLOOR = new Map();
const idOf = (tid) => Number(tid) || 0;
export const newer = (a, b) => !b || (!!a && (a[0] !== b[0] ? a[0] > b[0] : a[1] > b[1]));
export const chatOf = (tid) => HELD.get(idOf(tid)) || null;
// ...when the answer held was asked: what a first paint asks of it (GeneralWorkspace `paints`), never what picks between two answers
export const askedAt = (tid) => ASKED.get(idOf(tid)) || 0;
export const hear = (tid, f) => { const id = idOf(tid), s = EARS.get(id) || new Set(); EARS.set(id, s); s.add(f); return () => { s.delete(f); }; };
// ...`pressed`: his press's answer wrote it (settle) - whoever reads the task's chat looks once more (useConversation), push or no push
const set = (id, d, pressed = false) => { HELD.set(id, d); (EARS.get(id) || []).forEach((f) => f(d, pressed)); };
const cardsIn = (x) => (x.kind === "card" ? [x] : x.kind === "turn" ? x.cards || [] : []);

// THE ROWS A TURN STREAMED AHEAD OF THE READS (chatlog.pushed - a message as it streams, a call as it moves): each goes into its turn by its
// own id, in place, or at the turn's foot where it is new; an answer that replaces the list keeps those its turn has not caught up to - the read
// was taken a beat before the row was written - so a row drawn is never taken away and drawn again
// A poll can be newer than the previous poll but older than a push already drawn.
// Compare the actual row revisions so that a newer edit can still shorten the message.
const behind = (a, b) => a?.wordRev != null && b?.wordRev != null && a.wordRev < b.wordRev;
const mergeSteps = (steps, updates, allowNew = true) => {
  let out = steps;
  for (const s of updates) {
    const i = out.findIndex((y) => y.id === s.id);
    if (i < 0 && !allowNew) continue;
    // A queued start cannot undo a server hold or a result for the same call.
    if (s.status === "in_progress" && !s.output && !s.held && i >= 0 &&
        (out[i].held || out[i].status === "completed" || out[i].status === "failed")) continue;
    if (i >= 0 && behind(s, out[i])) continue;
    if (i >= 0 && s.wordRev != null && s.wordRev === out[i].wordRev && stood(out[i], s) === out[i]) continue;
    if (out === steps) out = [...steps];
    if (i < 0) out.push(s);
    else out[i] = s;
  }
  return out;
};
const into = (list, by) => {
  let hit = false;
  const items = (list.items || []).map((x) => {
    const ss = x.kind === "turn" && by.get(x.id);
    if (!ss) return x;
    // A parallel call can stream before the waiting card hides it. Keep it in AHEAD until the card settles.
    const steps = mergeSteps(x.steps || [], ss, !x.cards?.some((c) => c.waits));
    if (steps === x.steps) return x;
    hit = true;
    return { ...x, steps };
  });
  return hit ? { ...list, items } : list;
};
const caughtUp = (id, d, delta) => {
  const by = AHEAD.get(id);
  if (!by?.size) return d;
  // applySince reuses local turns, including pushes. Only rows sent by the server can confirm them.
  const rows = delta ? delta.set?.items ?? Object.values(delta.items?.rows || {}) : d.items;
  const has = new Map(rows.filter((x) => x.kind === "turn" && by.has(x.id)).map((x) => [x.id, new Map((x.steps || []).map((s) => [s.id, s]))]));
  if (!has.size) return d;
  for (const [turn, ss] of [...by]) { const got = has.get(turn), left = got ? ss.filter((s) => !got.has(s.id) || behind(got.get(s.id), s)) : ss;
    if (left.length) by.set(turn, left); else by.delete(turn); }
  return by.size ? into(d, by) : d;
};
export const stream = (tid, pushed) => {
  const id = idOf(tid), cur = HELD.get(id), by = new Map(), ahead = AHEAD.get(id) || new Map();
  for (const p of pushed || []) if (p?.step?.id && String(p.tid) === String(tid)) {
    if (!by.has(p.turn)) by.set(p.turn, []);
    by.get(p.turn).push(p.step);
  }
  if (!cur?.items || !by.size) return false;
  for (const [turn, ss] of by) ahead.set(turn, mergeSteps(ahead.get(turn) || [], ss));
  AHEAD.set(id, ahead);
  const next = into(cur, by);
  if (next !== cur) set(id, next);
  return next !== cur;
};

// A ROW AN ANSWER SAYS AGAIN AS IT STOOD IS THE ROW HELD (his live app, 2026-12-17: Next onto a long chat held the page 2-3 s - each read of an
// open brought every row as a new thing, and the chat drew all of them again though none had changed): the same object where it says the same,
// so only a row that moved is drawn. The same for what its turns asked and what the chat stands on (`asked`, `chat`), value by value
const SAID = new WeakMap(), say = (x) => { if (!x || typeof x !== "object") return JSON.stringify(x) ?? ""; let s = SAID.get(x); if (s == null) SAID.set(x, s = JSON.stringify(x)); return s; };
const stood = (was, now) => (was !== undefined && say(was) === say(now) ? was : now);
const each = (was, now) => { if (!was || !now || typeof was !== "object" || typeof now !== "object") return now;
  const ks = Object.keys(now), out = Object.fromEntries(ks.map((k) => [k, stood(was[k], now[k])]));
  return ks.length === Object.keys(was).length && ks.every((k) => out[k] === was[k]) ? was : out; };
// ...AND AN OLDER TURN THE OPEN LEFT WITHOUT ITS STEPS (`unread`: chatlog._part) KEEPS THE ONES HELD: a chat read whole and opened again never draws
// one of its rows as room again. What the answer does say of it stands, and the next read brings what moved
const filled = (was, x) => { if (!x.unread || !was || was.unread) return x; const { unread, steps, folded, more, ...now } = x; return { ...was, ...now }; };
// ...put into the answer itself: it is the page's one copy from here, whoever holds it
const keep = (cur, d) => {
  if (!cur) return d;
  const by = new Map((cur.items || []).map((x) => [x.id, x])), items = d.items.map((x) => stood(by.get(x.id), filled(by.get(x.id), x)));
  d.items = items.length === cur.items?.length && items.every((x, i) => x === cur.items[i]) ? cur.items : items;
  if ("asked" in d) d.asked = each(cur.asked, d.asked);
  if ("chat" in d) d.chat = each(cur.chat, d.chat);
  return d;
};
// AN ANSWER OF THE TASK'S CHAT, WHOLE: the one copy where it is the newest the server has said. `asked`: when it was asked (askedAt)
// ...a chat that has drawn never draws empty: an answer with nothing in it says nothing newer of rows he has read
export const put = (tid, d, asked = Date.now(), delta) => {
  const id = idOf(tid), cur = HELD.get(id);
  // ...the very list held, answered again: nothing to put, and the copy is the newest word as of now
  if (cur && d?.n && d.n[0] === cur.n[0] && d.n[1] === cur.n[1]) ASKED.set(id, Math.max(asked, ASKED.get(id) || 0));
  if (!id || !Array.isArray(d?.items) || !d.n || (cur && !newer(d.n, cur.n)) || d.n[1] < (FLOOR.get(id) || 0) || (!d.items.length && cur?.items?.length)) return false;
  ASKED.set(id, Math.max(asked, ASKED.get(id) || 0));
  set(id, caughtUp(id, keep(cur, d), delta));
  return true;
};
// ...AND WHAT A POLL ANSWERED (server _chat_read): the name alone (`same`), only what moved from the list it named (`since`:
// funnel_presentation.since), or the list whole. -> "same" | "put" | "old" (a newer answer already stands) | "again" (said against a list no
// longer held: read it whole)
export const land = (tid, data, asked = Date.now()) => {
  const id = idOf(tid), cur = HELD.get(id);
  if (!data) return "old";
  const d = "since" in data ? applySince(cur, data, "rev", (o) => o?.id) : data;
  if (!d) return "again";
  if (data.same) { if (cur?.rev === data.rev) ASKED.set(id, Math.max(asked, ASKED.get(id) || 0)); return cur?.rev === data.rev ? "same" : "again"; }
  return put(id, d, asked, "since" in data ? data : undefined) ? "put" : "old";
};
// HIS PRESS'S ANSWER IS ITS CARD'S ROW (server decide `row`: chatlog.pressed_row - its view, whether it still waits, where it stands, under the
// task's `n`): that row is settled in the one copy, where it stands, and the press asks nothing again. -> true where the copy now says it
export const settle = (row) => {
  const id = idOf(row?.task), cur = HELD.get(id);
  if (!cur || !row?.view || !row.n || !(row.n[1] > cur.n[1])) return false;
  let hit = false;
  const one = (c) => { if (c.review !== row.review && !(c.views && String(row.review) in c.views)) return c;
    hit = true;
    return c.review === row.review ? { ...c, view: row.view, waits: row.waits, status: row.status, ...(c.row ? { row: { ...c.row, Status: row.status } } : {}) }
      : { ...c, views: { ...c.views, [row.review]: row.view }, rows: (c.rows || []).map((r) => (r.ReviewId === row.review ? { ...r, view: row.view, Status: row.status } : r)) }; };
  const items = cur.items.map((x) => (cardsIn(x).length ? (x.kind === "card" ? one(x) : { ...x, cards: x.cards.map(one) }) : x));
  // ...its place is its count in the server's answers (the press reads no Rev for it): an answer counted before the press's cannot know the
  // press, and never replaces what it said - whatever Rev it carries
  if (hit) { FLOOR.set(id, row.n[1]); set(id, { ...cur, items, n: [cur.n[0], row.n[1]] }, true); }
  return hit;
};
// ...a page that holds no chat yet: what a test starts from (nothing on the page lets go of a chat)
export const forget = (tid = null) => { for (const m of [HELD, ASKED, AHEAD, FLOOR]) if (tid == null) m.clear(); else m.delete(idOf(tid)); };
