import { noteChat } from "./chatRows.js";
import { put as putChat } from "./chatStore.js";
import { noteStatus, statusOf } from "./railStatus.js";
import { liveUp, onLive, taskIdsOf } from "./live.js";
import { reading, rested } from "./wrote.js";
// SWAP, NEVER CLEAR (the 2026-10-19 UI walk, G8): a task view put on the table mounted empty and asked for its task only then, so
// between the press and the answer the canvas held a bordered shell with a spinner and the row held a lone Next - 2-9 frames on
// every Next, rail click and search pick - before the task and its buttons arrived together. The read is asked for EARLIER, where
// the next view is already known (the row Next will bring, a rail row under the pointer, a search hit highlighted), and the view
// draws from it on its first frame; it still reads the task again on mount, so what is held is only ever the first paint.
// ...for as long as a person reads the item before it: six seconds held nothing by the time Next was pressed (G8, verified 2026-10-20).
// What changes a task while it is held says so - an act pressed here (AssistantView's onPressed) or a write anywhere (task-changed) -
// and lets the read go; past this a read is not drawn even so
const TTL = 120000;
const held = new Map();                 // tid -> { at, p, data }
const now = () => Date.now();
const young = (e) => !!e && now() - e.at < TTL;
// ...AND UNDER THE LIVE SOCKET A READ IS HELD UNTIL A WRITE SAYS OTHERWISE, never by its age (the owner, 2026-12-09: "we need the rail click
// around and task loading to be instant"): every write to a task is pushed (task-changed, run-tail) and lets its read go (feedTasks), so one
// still held IS the newest word however long ago it was asked. With the socket down nothing says so, and only a young one is drawn
const fresh = (e) => !e?.stale && (young(e) || (!!e && fed && liveUp()));

// ask for a task's view ahead of drawing it - once per tid while the last read is fresh; a failure is held as nothing
// `ahead`: the rail's own read of a row nobody has pressed (warmTasks) - it touches nothing on the server: no agent's CLI is kept open for it
export const prefetchTask = (api, tid, ahead = false) => {
  const id = Number(tid);
  if (!id) return null;
  const e = held.get(id);
  if (fresh(e)) return e.p;
  // ...ONE READ OF A TASK ON ITS WAY, WHATEVER WAS WRITTEN MEANWHILE (the walk of 2026-12-10: twenty arrivals and agents at work wrote to their
  // tasks every few seconds, each write let the read on its way go, and the pointer, the press and the rail each asked the same open again
  // beside it - 3 s reads, several deep): the one on its way is waited for, drawn as its first paint, and read again after as any write is
  const w = painted.get(id);
  if (!e && w && w.rec.chatP && !w.rec.chatDone) return w.rec.p;
  const rec = { at: now(), data: null, p: null }, asked = rec.at;
  if (!ahead) touchTask(id);            // ...the open is the touch that keeps its agent's CLI open (server task_open)
  // ONE READ OPENS IT (the owner, 2026-12-03: "opening a task is just loading a transcript. There should not be anything else"): its header
  // facts, its chat as the log keeps it and its agent's state come back as one answer (server task_open) - three reads asked side by side
  // queued on the server's store, and its chat drew only once the last of them landed. The view draws all three on its first frame and asks
  // none of them again while this read is the newest word (openRead)
  const all = api.get(`/api/tasks/${id}/open`, ahead ? { params: { ahead: 1 } } : undefined).then(({ data }) => data || {});
  // ...a GOAL's steps with it: they were read only after the view mounted, and "no steps yet" stood over a goal with five (G8)
  rec.p = all.then(({ task: data, conversation: conv, name }) => {
    if (!data?.task) throw new Error("no task");
    rec.name = name || null;
    if (Array.isArray(conv?.items)) noteChat(id, conv.items);      // ...its settled cards' reviews ride on its chat (chatRows), told first
    rec.data = data; noteRead(id, data, asked);
    if (data.task.DoneWhen) api.get(`/api/tasks/${id}/steps`).then(({ data: d }) => { rec.steps = d?.steps || []; }).catch(() => {});
    return data;
  }).catch(() => { if (held.get(id) === rec) held.delete(id); return null; });
  // ...its chat lands in the page's one copy (chatStore.put): drawn where it is the newest the server has said, by the server's own order
  // ...and once it has ANSWERED it is no longer ahead, whatever it said (aheadChat)
  // ...its chat one list: the transcript and what it stands on (server _chat_read)
  rec.chatP = all.then(({ conversation: conv }) => {
    if (Array.isArray(conv?.items)) { rec.conv = conv; putChat(id, conv, asked); }
    return rec.conv || null;
  }).catch(() => null).finally(() => { rec.chatDone = true; rec.at = now(); const w = painted.get(id); if (w?.rec === rec) w.at = rec.at; });
  held.set(id, rec);
  return rec.p;
};
// ...A WRITE LETS THE TASK'S READ GO, NOT ITS CHAT'S FIRST PAINT (the bug hunt, 2026-11-12: a job just made and started writes to its task
// over and over in its first seconds, and the view opened on its head over an empty chat, reading it all again): the chat is drawn from what
// was read for PAINT ms more - the view reads it again on mount and the newer answer wins (chatStore.put) - never its buttons
// ...counted from when it LANDED, and waited for however long it takes: a read slower than PAINT was dropped as it arrived, and asked again
const PAINT = 5000, painted = new Map();             // tid -> { at, rec }: a read a write let go of, for its chat's first paint
// ...AND WHILE THAT ONE READ IS THE NEWEST WORD the view asks none of it again on mount: no write has let it go (task-changed, a press here -
// forgetTasks), which under the live socket is all there is to know (fresh), however long ago the rail read it ahead - a row held for a minute
// was opened by its task read again, its chat read again and the list of sessions, three requests for what was in hand (the walk of
// 2026-12-10). With the socket down nothing says a write came: only a read landed within OPEN_FRESH ms is taken, however long the server took
// over it. What changes after comes as it always does: the poke, the live run's rows, the slow look. `k`: "conv", "data"
export const OPEN_FRESH = 4000;
export const openRead = (tid, k) => { const e = held.get(Number(tid)); return e && !e.stale && (fed && liveUp() || now() - e.at < OPEN_FRESH) && e[k] ? e[k] : null; };
// ...AND THE TOUCH THAT KEEPS ITS AGENT'S CLI OPEN IS THE OPEN'S, MADE ONCE: by the open read (server task_open), by the walk's move that put
// the task on the table (server _walk_answer), else by the view's own post (GeneralWorkspace) - which then says it every minute. A read ahead
// (the pointer over a row, the rail's own) touches nothing: it was a real open, a CLI kept warm, for every row the pointer crossed
const TOUCH = 60000, touches = new Map();           // tid -> when its CLI was last touched from this page
export const touchTask = (tid) => { touches.set(Number(tid), now()); };
export const touched = (tid) => now() - (touches.get(Number(tid)) || 0) < TOUCH;
export const aheadChat = (tid) => { const e = held.get(Number(tid)), w = painted.get(Number(tid));
  const r = fresh(e) && e.chatP ? e : w && (w.rec.chatP && !w.rec.chatDone || now() - w.at < PAINT) ? w.rec : null;
  return r && !r.chatDone ? r.chatP || null : null; };
// ...and the agent's session: whether the task has one decides half its row (Answer it, Review changes, Stop and save), and a view that
// waited to look put a session-less row up first - Reply and Send out results for ~100ms over a task whose agent was waiting on the
// owner (G8, verified 2026-10-20). It comes in the task's own read (server _task_detail `term`: the live one, else the one that ended and is
// still listed) - the list of every session was asked beside each task read, and again by the view that mounted before it landed
// undefined while not known - the view waits for its read, or looks for itself - and null for a task with no session
export const heldTerm = (tid) => { const d = heldTask(tid); return d && "term" in d ? d.term || null : undefined; };
// the task as last read, while it is fresh - what a view draws on its first frame
// ...and a read asked ahead and still on its way (a rail row under the pointer, pressed): the view waits for it rather than asking beside it
export const aheadTask = (tid) => { const e = held.get(Number(tid)); return fresh(e) && !e.data ? e.p : null; };
export const heldTask = (tid) => { const e = held.get(Number(tid)); return fresh(e) && e.data?.task?.TaskId === Number(tid) ? e.data : null; };
export const heldSteps = (tid) => { const e = held.get(Number(tid)); return fresh(e) && Array.isArray(e.steps) ? e.steps : null; };
// ...a view's own read is the newest word on its task; an act on any task makes every held read old. `asked`: when that read was asked
// (noteRead), never when it landed - a read that waited behind the rail's build reflects the moment it was sent
export const keepTask = (tid, data, _wait = undefined, asked = now()) => { const id = Number(tid), e = held.get(id);
  // ...unless something was written to the task after this read was asked: it is drawn, and never held as the newest word (feedTasks)
  if (id && data?.task?.TaskId === id && !(fed && (asked <= allMoved || asked <= (movedAt.get(id) || 0))))
    held.set(id, { at: now(), data, p: Promise.resolve(data), steps: e?.steps, conv: e?.conv });
  noteRead(id, data, asked); };
// ...AND A START'S ANSWER IS THAT ONE READ (server execute_operation `open`: task_open's payload, read once the start wrote its lines): held as
// the open read, so the chat draws every line where it stands, the turn at work under them, and asks none of it again while it is the newest word
export const keepOpen = (o) => { const id = Number(o?.task?.task?.TaskId), at = now();
  if (!id) return;
  const conv = Array.isArray(o.conversation?.items) ? o.conversation : null, e = held.get(id);
  if (conv) putChat(id, conv, at);
  held.set(id, { at, data: o.task, p: Promise.resolve(o.task), steps: e?.steps, conv, chatDone: true, name: o.name || null });
  touchTask(id);                        // ...its session began with this very answer
  noteRead(id, o.task, at); };
// ...AND THE OPEN THE PAGE HOLDS HAS THE SERVER'S NAME FOR IT (server _open_name: what every write to the task moves). A move says the name of
// the read it drew its row from (`have`), and the answer brings the open only where that is no longer its name (server _walk_answer `same`):
// every Next and Back onto a task read ahead was sent its whole open again, 1.6 MB of a long one, and waited for it to be built (the owner,
// 2026-12-14: "Instant is the goal for every freaking button"). Only the open read itself is held by name - a view's own read (keepTask) is not
export const heldName = (tid) => { const e = held.get(Number(tid)); return (fresh(e) && e.data && e.conv && e.name) || null; };
// ...AND WHAT NO WRITE NAMES (a file in its folder, a CLI installed) IS LOOKED AT BEHIND THE MOVE, never inside it: the answer says the read it
// stands on has gone old (server _walk_answer `look`), and the page asks for the look as a read of its own once nothing the screen asked for
// is on its way - drawn only where it comes back under another name, over the read the move drew from
export const lookAgain = (api, tid) => { const id = Number(tid), was = held.get(id)?.name;
  if (!id || !was) return;
  const go = () => api.get(`/api/tasks/${id}/open`, { params: { ahead: 1, look: 1 } })
    .then(({ data }) => { if (data?.task?.task && data.name !== was && held.get(id)?.name === was) keepOpen(data); }).catch(() => {});
  if (reading()) rested(go); else go(); };
// ...one task's write leaves every other task's read as it was, its session with it
export const forgetTasks = (tid = null) => {
  const paint = (e, id) => { if (e?.chatP || e?.conv) painted.set(id, { at: now(), rec: e }); };
  if (tid == null) { held.forEach(paint); held.clear(); reads.clear(); return; }
  paint(held.get(Number(tid)), Number(tid));
  held.delete(Number(tid));
};

// THE RAIL'S ROWS ARE READ BEFORE THEY ARE PRESSED, AND THE SOCKET KEEPS THEM (the owner, 2026-12-09: "we need the rail click around and task
// loading to be instant ... we got the all read next on fyi to be instant which is good but we need the rest of the app the same way"). A row
// was read when the pointer reached it, so its first open stood as a title over a spinner for the whole read - 1.4 s at the median of his live
// log, 11.9 s at worst. This is the one store a task's view draws from: `warmTasks` names the rail's rows, each is read once, one at a time
// and never faster than the server answers; a write to one (task-changed), or its chat moving (run-tail), lets its read go and it is read
// again once the writes have stopped for QUIET ms - at the latest CEIL ms into a burst. A press draws what is held, and awaits nothing.
const WARM = 40, QUIET = 1500, CEIL = 15000;
let fed = false, feedApi = null, want = [], pumping = false, later = 0, burst = 0;
const missed = new Set(), shown = new Map(), movedAt = new Map();   // rows whose read failed; tasks on screen (they read themselves); tid -> its last write
let allMoved = 0;
const pump = () => {
  later = 0; burst = 0;
  if (pumping || !feedApi) return;
  // ...AND NEVER BESIDE A READ THE SCREEN ASKED FOR (the load walk, 2026-12-10: the first rows were read ahead in the same beat as the rail, the
  // chat and the bar, each answer 350 ms where alone it is 20): a row nobody pressed is read once nothing he is looking at is on its way
  if (reading()) return rested(pump);
  const id = want.find((t) => !held.has(t) && !missed.has(t) && !shown.get(t));
  if (!id) return;
  pumping = true;
  const at = now();
  // ...a read that failed is asked again only once the socket speaks (the server back, a write to it), and the rows after it wait with it
  Promise.resolve(prefetchTask(feedApi, id, true)).then((d) => { if (!d) missed.add(id); return !!d; })
    .then((ok) => { setTimeout(() => { pumping = false; if (ok && !later) pump(); }, Math.min(2000, now() - at)); });
};
const soon = () => { clearTimeout(later); burst ||= now(); later = setTimeout(pump, now() - burst >= CEIL ? 0 : QUIET); };
export const warmTasks = (tids) => { want = [...new Set((tids || []).map(Number).filter(Boolean))].slice(0, WARM); if (!later) pump(); };
// ...a task on screen reads itself (TaskPage, its chat): the store asks nothing beside it, and reads it once it has left if a write let it go
export const showing = (tid) => { const id = Number(tid);
  if (!id) return () => {};
  shown.set(id, (shown.get(id) || 0) + 1);
  return () => { shown.set(id, shown.get(id) - 1); if (!later) pump(); }; };
// ...has nothing been written to the task since `at`, as far as the socket says: what a view read then is still the newest word (the chat's
// own list, GeneralWorkspace listOf). Never true with the socket down, or for a read older than the last wake-up that named no task
export const unmoved = (tid, at) => fed && liveUp() && !!at && at > allMoved && at > (movedAt.get(Number(tid)) || 0);
export const feedTasks = (api) => {
  feedApi = api; fed = true; allMoved = now();
  // ...a write lets the task's read go, all of them when it names none (a hello: the socket back, the window shown again); its chat moving
  // lets go of the read alone - the session it has is the one it had
  // ...AND A CHAT MOVING IS NEVER READ AHEAD AGAIN (his live app, 2026-12-15: a working task he had left was read whole every few seconds, its
  // 5 MB chat 0.2-0.5 s of the server each, while its agent streamed): the read is held as old - a press reads it anew - and the pump leaves
  // it; the write that ends the turn (task-changed) lets it go, and it is read ahead once then
  const off = onLive(["task-changed", "run-tail"], (ev) => {
    const ids = ev?.type === "hello" ? null : taskIdsOf(ev);
    if (!ids) { allMoved = now(); missed.clear(); if (ev?.type !== "run-tail") forgetTasks(null); }
    else for (const id of ids) { movedAt.set(id, now()); missed.delete(id); if (ev.type !== "run-tail") forgetTasks(id); else if (held.has(id)) held.get(id).stale = true; }
    soon();
  });
  return () => { off(); fed = false; feedApi = null; clearTimeout(later); later = 0; };
};

// EACH TASK'S LAST READ, stamped with the moment it was ASKED (what it reflects is no older than that): its recommended move, and its one
// status noted where the rail row and the header read it (railStatus.statusOf, newest by its `rev` - never by which read was asked last)
const reads = new Map();                // tid -> { at, state, rec }
const watchers = new Set(), recWatchers = new Set();
// ...AND THE LAST READ OF EVERY TASK THIS PAGE HAS HAD, kept whatever was written since (the owner, 2026-11-20: "revisits never wait"): what a
// view draws on its first frame when no fresh read is held - Back to a task closed a minute ago - and reads again under, in place
const last = new Map();
export const lastTask = (tid) => last.get(Number(tid)) || null;
export function noteRead(tid, data, at = now()) {
  const id = Number(tid), was = reads.get(id);
  if (id && data?.task?.TaskId === id) last.set(id, data);
  if (!id || data?.task?.TaskId !== id || (was && was.at > at)) return;
  // ...and THE TASK'S OWN RECOMMENDED MOVE rides the same read (the owner, 2026-11-09: "the agents while running should recommend actions, no
  // assistant"): the payload's `recommended` - the agent's turn and the task's facts, read by the server (rulebook.recommended)
  const r = { at, state: data.state || null, working: !!data.State?.working,
    rec: "recommended" in data ? data.recommended || null : was?.rec ?? null };
  reads.set(id, r);
  noteStatus(id, data.State);           // ...the task's one status, the rail row's and the header's (railStatus.statusOf)
  if (!was || was.state !== r.state || was.working !== r.working) watchers.forEach((f) => f(id));
  recWatchers.forEach((f) => f(id, r));
}
// ...AND ITS CHAT'S READ CARRIES IT TOO (the recorded re-walk, 2026-12-02: the chat drew a card waiting while the rail and the header, read apart,
// said "agent working" for 0.4 s): the status the server read with what the chat draws (chatlog.serve `State`) joins the task's one status
// (railStatus.statusOf, newest by its `rev`), and the rows drawing it draw again where it changed
export function noteState(tid, State) {
  const id = Number(tid), was = statusOf(id), s = noteStatus(id, State);
  if (s !== was && (s?.key !== was?.key || !!s?.working !== !!was?.working)) watchers.forEach((f) => f(id));
}
// a view drawing rail rows draws again when a task's read says something new
export const watchReads = (f) => { watchers.add(f); return () => { watchers.delete(f); }; };
// ...the newest read of a task as it was asked, and every read of one as it lands: the canvas fills its row's button from these, and asks nothing
export const recRead = (tid) => reads.get(Number(tid)) || null;
export const watchRecs = (f) => { recWatchers.add(f); return () => { recWatchers.delete(f); }; };
// ...AND WHAT AN OPEN SETS GOING WAITS FOR THE TASK'S OWN READ (the owner, 2026-12-03: "opening a task is just loading a transcript"): the rail read
// again behind a row opened (its +N read) was built on the server beside the task's own read and held it up seconds on a busy app - it goes
// once that read has landed, or `ms` after, whichever is first
export const afterRead = (tid, ms = 2500) => new Promise((done) => {
  const id = Number(tid);
  if (!id) { done(); return; }
  let t = 0;
  const off = watchRecs((i) => { if (i === id) { off(); clearTimeout(t); done(); } });
  t = setTimeout(() => { off(); done(); }, ms);
});
