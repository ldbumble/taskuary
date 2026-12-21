import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";
import { forgetTasks, heldName, heldSteps, heldTask, keepOpen, keepTask, lookAgain, openRead, prefetchTask } from "../src/taskDetail.js";
import { chatOf, forget } from "../src/chatStore.js";
let N = 0;      // ...each answer of a chat later in the server's order than the one before (chatlog.nth)

const src = (f) => readFileSync(fileURLToPath(new URL(`../src/${f}`, import.meta.url)), "utf8");
// the server's one open read (server.task_open): {task: the task's own read, conversation: its chat's one list - with its agent's state, `chat`}
const CHAT = { messages: [], providers: [] };
const opened = (id, more = {}) => ({ data: { task: { task: { TaskId: id, DoneWhen: id === 9 ? "booked" : "" } }, conversation: { rev: `r${id}`, items: [], pending: [], chat: CHAT, n: [1, ++N] }, ...more } });
const fake = (calls) => ({ get: async (url) => { calls.push(url); const id = Number(url.split("/")[3]);
  return url.endsWith("/steps") ? { data: { steps: [{ id: 1, text: "Book the room" }] } } : url.endsWith("/open") ? opened(id) : { data: { data: [] } }; } });

// SWAP, NEVER CLEAR (G8): the view on the table draws its task on the first frame when the read was asked for ahead of it
// ...AND OPENING IT IS ONE READ (the owner, 2026-12-03: "opening a task is just loading a transcript. There should not be anything else"): the
// task, its chat's list and its agent's state were three reads side by side, queued on the server's store
test("opening a task is one read: its task, its chat and its agent's state held for its view, once per task, and a goal brings its steps", async () => {
  forgetTasks();
  const calls = [], api = fake(calls);
  assert.equal(heldTask(4), null);
  await prefetchTask(api, 4); await prefetchTask(api, 4); await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(calls.filter((u) => u.startsWith("/api/tasks/4")), ["/api/tasks/4/open"], "one read per task while it is fresh - nothing beside it");
  assert.ok(!calls.includes("/api/terminals"), "its session comes in that read too: no list of every session asked beside it");
  // ...and never its waiting room: the view no longer draws it, and its own 3 s poll read it in series behind every task read (2026-10-26)
  assert.ok(!calls.some((u) => u.endsWith("/waitroom")), "no waiting room read for a view that draws none");
  assert.equal(heldTask(4).task.TaskId, 4);
  assert.equal(openRead(4, "conv").rev, "r4", "its chat's list is in hand: the view asks it no second time");
  assert.deepEqual(openRead(4, "conv").chat.providers, [], "...and its agent's state, in the same list");
  await prefetchTask(api, 9); await new Promise((r) => setTimeout(r, 0));
  assert.equal(heldSteps(9)[0].text, "Book the room");
  keepTask(9, { task: { TaskId: 9, DoneWhen: "booked", Title: "newer" } });
  assert.equal(heldTask(9).task.Title, "newer");
  assert.ok(heldSteps(9), "a view's own read keeps the goal's steps");
  keepTask(9, { task: { TaskId: 8 } });                    // another task's answer is never held under this one
  assert.equal(heldTask(9).task.Title, "newer");
  forgetTasks();
  assert.equal(heldTask(4), null);
  assert.equal(openRead(4, "conv"), null, "a write let it go: the view reads its chat again");
});

// ...AND A VIEW MOUNTED BEFORE IT LANDED DRAWS IT AS IT LANDS (recorded 2026-11-12 on the built app: a rail row clicked straight away drew
// its head and then 830 ms of spinner where the chat goes - the read asked at the press landed half-way through and was never drawn)
test("a chat read ahead is in hand once the open read has landed, and is waited for till then", async () => {
  forgetTasks();
  const { aheadChat } = await import("../src/taskDetail.js");
  let land; const got = opened(8, { conversation: { rev: "r2", items: [{ id: "a:8", kind: "line" }], pending: [], chat: CHAT, n: [1, ++N] } });
  const api = { get: (url) => (url.endsWith("/open") ? new Promise((r) => { land = () => r(got); }) : Promise.resolve({ data: { data: [] } })) };
  prefetchTask(api, 8); await new Promise((r) => setTimeout(r, 0));
  const p = aheadChat(8); let chat = "out";
  p.then((d) => { chat = d; }); await new Promise((r) => setTimeout(r, 0));
  assert.equal(chat, "out", "on its way: waited for, never asked beside");
  land(); await p;
  assert.equal(chat, got.data.conversation); assert.equal(chatOf(8).rev, "r2");
});

// ...AND A WRITE TO THE TASK DOES NOT TAKE ITS CHAT'S FIRST PAINT AWAY (the bug hunt, 2026-11-12): a job just made and started writes to its
// task over and over in its first seconds, and each write let the chat read ahead go - the view opened on its head over an empty chat and
// read it all again. The task's own read is let go (its buttons must never be drawn stale); its chat is drawn from what was read and read again
test("a write lets the task's read go, but its chat's first paint stays - still awaited, still drawn - for a few seconds", async () => {
  forgetTasks();
  const { aheadChat } = await import("../src/taskDetail.js");
  let land; const got = (id) => opened(id, { conversation: { rev: "r3", items: [{ id: "a:5", kind: "line" }], pending: [], chat: CHAT, n: [1, ++N] } });
  const api = { get: (url) => (url === "/api/tasks/5/open" ? new Promise((r) => { land = () => r(got(5)); })
    : Promise.resolve(url.endsWith("/open") ? got(Number(url.split("/")[3])) : { data: { data: [] } })) };
  prefetchTask(api, 5); await new Promise((r) => setTimeout(r, 0));
  forgetTasks(5);                                                                       // the job's first write
  assert.equal(heldTask(5), null, "the task's own read is let go");
  const p = aheadChat(5); assert.ok(p, "...and the read on its way is still waited for");
  land(); await p;
  assert.equal(chatOf(5)?.rev, "r3", "its chat's list still paints first");
  assert.equal(openRead(5, "conv"), null, "...but is no newest word: the view reads it again");
  keepTask(5, { task: { TaskId: 5, Title: "read again" } });                           // the view's own read of the task, kept since
  assert.equal(chatOf(5)?.rev, "r3", "a task read kept after the write does not hide it");
  assert.equal(chatOf(5).chat.providers.length, 0);
  // ...and a write that names no task (an act, a sync) the same: the chat's first paint stays, the task's read goes
  prefetchTask(api, 6); await new Promise((r) => setTimeout(r, 0)); forgetTasks();
  assert.equal(heldTask(6), null); assert.equal(chatOf(6)?.rev, "r3");
});

// A SLOW READ IS STILL THE READ (the walk of 2026-12-10, twenty arrivals and several agents at work, opens at 3-12 s): the windows a read was
// judged by were counted from when it was ASKED, so an open slower than them was thrown away as it landed and its chat read again behind it -
// a rail row pressed drew nothing for 20 s; and each write to a task whose read was on its way started another open beside it
test("an open the server took long over is drawn as it lands and asked no second time; a write meanwhile starts no read beside it", async () => {
  forgetTasks();
  const { aheadChat } = await import("../src/taskDetail.js");
  const clock = Date.now; let t = clock(); Date.now = () => t;
  try {
    const lands = [], calls = [], got = (id) => opened(id, { conversation: { rev: "r7", items: [{ id: `a:${id}`, kind: "line" }], pending: [], chat: CHAT, n: [1, ++N] } });
    const api = { get: (url) => { calls.push(url); return url.endsWith("/open") ? new Promise((r) => { lands.push(() => r(got(Number(url.split("/")[3])))); }) : Promise.resolve({ data: { data: [] } }); } };
    const opens = () => calls.filter((u) => u.endsWith("/open"));
    const p = prefetchTask(api, 7); t += 9000; lands[0](); await p; await aheadChat(7); await new Promise((r) => setTimeout(r, 0));
    assert.equal(openRead(7, "conv")?.rev, "r7", "nine seconds on its way: still the open's own read, its chat asked no second time");
    prefetchTask(api, 3); await new Promise((r) => setTimeout(r, 0));
    forgetTasks(3); t += 9000;                                                    // ...a write to it, and the read still out long after
    prefetchTask(api, 3); prefetchTask(api, 3, true);                             // the pointer, the press, the rail's own read
    assert.deepEqual(opens(), ["/api/tasks/7/open", "/api/tasks/3/open"], "one read of it on its way, never a second beside it");
    const c = aheadChat(3); assert.ok(c, "...waited for, however long it takes");
    lands[1](); await c;
    assert.equal(chatOf(3)?.rev, "r7", "its chat paints as it lands");
    assert.equal(openRead(3, "conv"), null, "...and is no newest word: something was written since it was asked");
    prefetchTask(api, 3); assert.equal(opens().length, 3, "landed: the write is one read more");
    lands[2]();
  } finally { Date.now = clock; forgetTasks(); }
});

// THE RAIL WALK (2026-11-12): a read that answered with no chat left it "still on the way" for the whole two minutes it is held, so Next onto a
// stopped coding task drew the loading frame first, then the page faded in
test("an open read that answered with no chat is no longer ahead: the view draws the task at once", async () => {
  forgetTasks();
  const { aheadChat } = await import("../src/taskDetail.js");
  const api = { get: (url) => Promise.resolve(url.endsWith("/open") ? { data: { task: { task: { TaskId: 9, Kind: "coding" } }, conversation: null } } : { data: { data: [] } }) };
  await prefetchTask(api, 9); await new Promise((r) => setTimeout(r, 0));
  assert.equal(aheadChat(9), null, "answered, even with no chat: nothing to wait for");
  assert.equal(heldTask(9).task.TaskId, 9, "...and the task's own read is drawn from its first frame");
});

test("a failed read ahead holds nothing, so the view reads it itself", async () => {
  forgetTasks();
  await prefetchTask({ get: async () => { throw new Error("down"); } }, 5);
  assert.equal(heldTask(5), null);
});

// ...ITS SESSION RIDES THE TASK'S OWN READ (server _task_detail `term`: the live one, else the one that ended and is still listed): every open
// asked the list of every session beside its task - twice, where the view mounted before the first had landed
test("a task's session comes with its read: unknown until read, null for a task no agent holds, and only its own write lets it go", async () => {
  const { heldTerm } = await import("../src/taskDetail.js");
  forgetTasks();
  const calls = [], term = { 3: { taskId: 3, sid: "s2", alive: true }, 7: null };
  const api = { get: async (url) => { calls.push(url); const id = Number(url.split("/")[3]); return opened(id, { task: { task: { TaskId: id }, term: term[id] } }); } };
  assert.equal(heldTerm(3), undefined, "not read yet - the view waits for its read");
  await prefetchTask(api, 3); await prefetchTask(api, 7);
  assert.equal(heldTerm(3).sid, "s2"); assert.equal(heldTerm(7), null);
  assert.deepEqual(calls, ["/api/tasks/3/open", "/api/tasks/7/open"], "nothing asked beside the two reads");
  forgetTasks(7);
  assert.equal(heldTerm(3).sid, "s2", "another task's write leaves this one's session as it was");
  assert.equal(heldTerm(7), undefined, "...and its own is unknown again");
  keepTask(9, { task: { TaskId: 9 } });
  assert.equal(heldTerm(9), undefined, "a read that says nothing of a session (an older server) is no word on it: the view looks for itself");
  forgetTasks();
});

// A TASK'S READS ARE KEPT BY WHEN THEY WERE ASKED, never by when they landed; which status is drawn is the server's one object, newest by its
// rev (railStatus.statusOf) - no read of the page's own takes a rail row's lane back (the owner's 'centralize everything', 2026-12-02)
test("a task read is kept by the moment it was asked, and the rail draws again when one says something new", async () => {
  const { noteRead, recRead, watchReads } = await import("../src/taskDetail.js");
  forgetTasks();
  const seen = [], stop = watchReads((tid) => seen.push(tid));
  noteRead(7, { task: { TaskId: 7 }, state: "approve", session: { alive: false } }, 1100);
  assert.deepEqual(recRead(7), { at: 1100, state: "approve", working: false, rec: null });
  noteRead(7, { task: { TaskId: 7 }, state: "working", session: { alive: true } }, 1050);
  assert.equal(recRead(7).state, "approve", "a read asked earlier never overwrites a later one, whenever it lands");
  noteRead(7, { task: { TaskId: 8 } }, 1200);
  assert.equal(recRead(7).at, 1100, "another task's answer is never kept under this one");
  keepTask(7, { task: { TaskId: 7 }, state: "agentdone" }, undefined, 1400);
  assert.equal(recRead(7).state, "agentdone", "the page's own read is kept with the moment it was asked");
  assert.deepEqual(seen, [7, 7], "a read that says the same thing again draws nothing");
  stop(); forgetTasks();
  assert.equal(recRead(7), null);
});

// THE RAIL'S ROWS ARE HELD BEFORE THEY ARE PRESSED, AND THE SOCKET KEEPS THEM (the owner, 2026-12-09: "we need the rail click around and task
// loading to be instant"): a row's first open stood as a title over a spinner for the whole read - 1.4 s at the median of his live log. The
// rows the rail names are read ahead, one at a time; a press draws from what is held and awaits nothing; a write lets one go and it is read again
test("a rail row pressed draws from the store with no read awaited, however long it was held; a write to it is one read more, never beside a task on screen nor at a step streamed", async () => {
  const { __testFanout, __testReset } = await import("../src/live.js");
  const { feedTasks, showing, touched, unmoved, warmTasks } = await import("../src/taskDetail.js");
  const prev = globalThis.WebSocket, clock = Date.now;
  globalThis.WebSocket = class { static CONNECTING = 0; static OPEN = 1; readyState = 1; close() {} };
  const until = async (ok) => { for (let i = 0; i < 400 && !ok(); i += 1) await new Promise((r) => setTimeout(r, 10)); assert.ok(ok(), "it never came"); };
  forgetTasks(); forget();      // ...a page that holds no chat yet
  const calls = [], asks = [], api = fake(calls), get = api.get;
  api.get = (url, opts) => { asks.push([url, opts?.params || null]); return get(url); };
  const off = feedTasks(api);
  try {
    warmTasks([4, 5, 6, 5, null]);
    await until(() => heldTask(4) && heldTask(5) && heldTask(6));
    const opens = () => calls.filter((u) => u.endsWith("/open"));
    assert.deepEqual(opens(), ["/api/tasks/4/open", "/api/tasks/5/open", "/api/tasks/6/open"], "each row once, in the rail's order");
    assert.ok(asks.filter(([u]) => u.endsWith("/open")).every(([, p]) => p?.ahead === 1), "read ahead: nothing on the server is touched for a row nobody opened");
    // ...ten minutes on, nothing written: the press - the pointer's own ask, then the view's first frame - reads nothing and waits for nothing
    Date.now = () => clock() + 600000;
    const n = calls.length;
    prefetchTask(api, 5);
    assert.equal(heldTask(5).task.TaskId, 5, "its task, on the first frame");
    assert.equal(chatOf(5).rev, "r5", "...and its chat");
    assert.deepEqual(calls.slice(n), [], "nothing is asked at the press: no read of the task, no list of sessions");
    assert.equal(openRead(5, "conv")?.rev, "r5", "...nor by its view on mount: no write has let the read go, so it is the newest word on its chat");
    assert.equal(openRead(5, "data")?.task.TaskId, 5, "...and on its task");
    assert.equal(touched(5), false, "what a row read ahead never did is the touch that keeps its agent's CLI open: that is the press's (the walk's move)");
    // ...a write to it lets it go at once, and it is read again once the writes stop; a task on screen reads itself, and the store asks nothing beside it
    Date.now = clock;
    const shown = showing(6);
    // Capture the read before dispatch. A busy runner can spend several
    // milliseconds in the two handlers, so subtracting 1 ms afterwards races.
    const beforeWrite = clock();
    __testFanout({ type: "task-changed", task_id: 5 }); __testFanout({ type: "run-tail", task_id: 6 });
    assert.equal(heldTask(5), null); assert.equal(heldTask(6), null); assert.ok(heldTask(4), "another task's read stands");
    assert.equal(unmoved(5, beforeWrite), false, "what a view read before the write is not the newest word");
    await until(() => heldTask(5));
    assert.equal(opens().length, 4, "one read for the write, and none for the task on screen");
    assert.equal(unmoved(5, clock() + 1), true);
    // ...AND A TASK WHOSE AGENT STREAMS IS NOT READ AHEAD AGAIN AT EACH STEP (his live app, 2026-12-15: one he had left was read whole every few
    // seconds while its agent worked, a 5 MB chat each time): left, it waits for the write that ends its turn, and a press reads it anew
    shown(); await new Promise((r) => setTimeout(r, 100));
    assert.equal(opens().length, 4, "left while its chat moves, it is not read ahead");
    assert.equal(heldTask(6), null, "...and what is held of it is old: a press reads it anew");
    __testFanout({ type: "task-changed", task_id: 6 });
    await until(() => heldTask(6));
    assert.equal(opens().length, 5, "the write that ends its turn: read once");
    for (let i = 0; i < 3; i += 1) __testFanout({ type: "run-tail", task_id: 6 });
    assert.equal(heldTask(6), null, "a step streamed: the read held is old");
    await new Promise((r) => setTimeout(r, 1800));
    assert.equal(opens().length, 5, "...and three steps streamed read nothing ahead");
  } finally { off(); __testReset(); globalThis.WebSocket = prev; Date.now = clock; forgetTasks(); }
});

// A TASK OPEN IS ONE READ, COUNTED (the owner, 2026-12-03: "opening a task is just loading a transcript. There should not be anything else";
// 2026-12-10: "clicking on rail into other tasks and it's instant"). The walk of 2026-12-10 counted 5-8 requests a cold open: the open, the
// task read again by its view, the list of every session (twice), the chat read again, a touch posted beside the open's own, then the rail
// and the Assistant's chat behind them - and a real open, its agent's CLI touched, for every row the pointer crossed. Every request is
// counted here through the functions the views call: the row's pointer (prefetchTask, ahead), the press, the view's mount (openRead,
// heldTerm, touched)
test("counted: the pointer over five rows is five reads ahead and no open; a press on one of them asks nothing; a cold press is one read", async () => {
  const { __testReset } = await import("../src/live.js");
  const { feedTasks, heldTerm, touchTask, touched } = await import("../src/taskDetail.js");
  const prev = globalThis.WebSocket;
  globalThis.WebSocket = class { static CONNECTING = 0; static OPEN = 1; readyState = 1; close() {} };
  forgetTasks();
  const asks = [], api = { post: async (url) => { asks.push(`POST ${url}`); return { data: {} }; },
    get: async (url, opts) => { asks.push(`GET ${url}${opts?.params?.ahead ? "?ahead" : ""}`); const id = Number(url.split("/")[3]);
      return opened(id, { task: { task: { TaskId: id }, term: null } }); } };
  const off = feedTasks(api);
  // what a task's view asks as it mounts, by the store's own word: its task and its chat where no newest read holds them, the list of
  // sessions where the read said nothing of one, the touch where nothing touched its CLI for this open
  const mount = (id) => { if (!openRead(id, "data")) api.get(`/api/tasks/${id}`); if (!openRead(id, "conv")) api.get(`/api/tasks/${id}/conversation`);
    if (heldTerm(id) === undefined) api.get("/api/terminals"); if (!touched(id)) { touchTask(id); api.post(`/api/tasks/${id}/assistant/seen`); } };
  try {
    for (const id of [11, 12, 13, 14, 15]) prefetchTask(api, id, true);                 // the pointer crosses five rows
    await new Promise((r) => setTimeout(r, 0));
    assert.deepEqual(asks, [11, 12, 13, 14, 15].map((id) => `GET /api/tasks/${id}/open?ahead`), "a row under the pointer is read ahead - never opened: no CLI is touched for it");
    assert.equal(touched(13), false);
    // ...the press on one of them: the pointer down, the walk's move (its POST is the press's own, the server's touch riding it), the mount
    let n = asks.length;
    prefetchTask(api, 13, true); touchTask(13); mount(13);
    assert.deepEqual(asks.slice(n), [], "a row already read is opened with no request but the press's own");
    // ...and a cold one - a link, a search hit, a row never under the pointer: one read, the touch riding it
    n = asks.length;
    await prefetchTask(api, 21); mount(21);
    assert.deepEqual(asks.slice(n), ["GET /api/tasks/21/open"], "a cold open is one read: its task, its chat, its session and the touch in one answer");
    // ...and a row read ahead, then opened with no walk move (a link to it): the one thing left is the touch, posted once
    n = asks.length;
    prefetchTask(api, 15); mount(15); mount(15);
    assert.deepEqual(asks.slice(n), ["POST /api/tasks/15/assistant/seen"]);
  } finally { off(); __testReset(); globalThis.WebSocket = prev; forgetTasks(); }
});

// ...AND THE VIEWS ASK BY THOSE WORDS, AND A RAIL READ IS THE RAIL'S ALONE (the same count, on the page's own source): the row's pointer reads
// ahead; the task's view takes the open's read as its own, its session from it; the touch is posted only where nothing made it; and a rail
// read a write woke (reloadFor: every agent's every write, and the read behind each open) reads the rail - the Assistant's chat was read
// again behind every one of them, waiting out the rail's build first
test("the views open a task by the store's one read, and a rail read a write woke reads no chat behind it", () => {
  const rail = src("AssistantView.jsx"), page = src("TaskPage.jsx"), chat = src("GeneralWorkspace.jsx"), search = src("SearchEverything.jsx");
  assert.ok(rail.includes("onPointerEnter={() => { if (!isCur && i.tid) prefetchTask(api, i.tid, true); }}"), "a row under the pointer is read ahead");
  assert.ok(rail.includes("onPointerDown={() => { if (!isCur && i.tid) prefetchTask(api, i.tid, true); }}"), "...and at a touch's press: the open is the walk's move");
  assert.ok(rail.includes("warmTasks([nextTid, backTid, ...items") && !rail.includes("prefetchTask(api, nextTid"), "the row Next will bring is read ahead first, Back's second, by the rows' one road (warmTasks reads ahead only), each time the rail is drawn");
  assert.ok(search.includes("if (aheadTid) prefetchTask(api, aheadTid, true)"), "a search hit highlighted is read ahead");
  assert.ok(page.includes('if (first && ahead && openRead(id, "data")) return;'), "the view's first load is the open's read while that is the newest word");
  assert.ok(!/keepTerms|readTerms/.test(page + src("taskDetail.js")), "no list of every session is kept beside the tasks' reads");
  assert.ok(chat.includes("if (!touched(task.TaskId)) seen();"), "the touch is posted only where the open did not make it");
  assert.match(rail, /const reloadFor = useCallback\(\(meta\) => \{[^]*?loadPile\(true, false, false\)[^]*?\}, \[loadPile\]\);/, "a wake's rail read asks for no chat");
  // ...nor waits behind the rail's build (the server's `force`): it is answered with the rail last built, and that build's end wakes it again
  assert.ok(!/loadPile\(true, false\)/.test(rail.match(/const reloadFor = useCallback[^]*?\}, \[loadPile\]\);/)[0]), "no read a wake starts asks to wait");
  assert.ok(rail.includes("...(force && wait ? { force: 1 } : {}),"), "...and only a read that must hold his own write is sent as one that waits");
  assert.ok(rail.includes("if (chat && !(await readChat(epoch))) return;"), "...and the rail read chains the chat only where its caller asks");
});

// THE LOAD WALK (2026-12-10): the first rows were read ahead in the same beat as the rail, the chat and the bar - each answer 350 ms where
// alone it is 20, on a home whose first screen took 5.7 s. A row nobody pressed is read once nothing the screen asked for is on its way
test("no row is read ahead beside a read the screen asked for: the read-ahead starts as the last of them lands", async () => {
  const { __testReset } = await import("../src/live.js");
  const { feedTasks, warmTasks } = await import("../src/taskDetail.js");
  const { asked, answered } = await import("../src/wrote.js");
  const prev = globalThis.WebSocket;
  globalThis.WebSocket = class { static CONNECTING = 0; static OPEN = 1; readyState = 1; close() {} };
  forgetTasks();
  const calls = [], api = fake(calls), off = feedTasks(api);
  try {
    asked(); asked();                              // the rail and the chat, on their way
    warmTasks([4, 5]);
    await new Promise((r) => setTimeout(r, 30));
    assert.deepEqual(calls, [], "nothing beside them");
    answered();
    assert.deepEqual(calls, [], "one is still out");
    answered();
    assert.deepEqual(calls, ["/api/tasks/4/open"], "the last one back: the first row, at once");
  } finally { off(); forgetTasks(); __testReset(); globalThis.WebSocket = prev; }
});

// INSTANT IS THE GOAL FOR EVERY BUTTON (the owner, 2026-12-14): every Next and Back onto a task read ahead was sent its whole open again - 1.6 MB of
// a long one, built inside the press. The open has the server's name for it (server _open_name); a move says the name of the read it drew its row
// from, and the answer brings the open only where that is no longer its name
test("the open the page holds has the server's name for it: said on a move, gone with the read a write let go, never a view's own read", async () => {
  forgetTasks();
  const api = { get: async (url) => opened(Number(url.split("/")[3]), { name: "4.7.2..0.0" }) };
  assert.equal(heldName(4), null, "nothing held, nothing named");
  await prefetchTask(api, 4, true); await new Promise((r) => setTimeout(r, 0));
  assert.equal(heldName(4), "4.7.2..0.0", "a read ahead is held under the name the server gave it");
  keepOpen({ ...opened(4).data, name: "4.8.2..0.0" });
  assert.equal(heldName(4), "4.8.2..0.0", "the open a move brought is held under its own name");
  keepOpen(opened(4).data);
  assert.equal(heldName(4), null, "an open with no name (a task with a turn at work) is held under none: its move brings it again");
  keepOpen({ ...opened(4).data, name: "4.9.2..0.0" }); keepTask(4, { task: { TaskId: 4, Title: "newer" } });
  assert.equal(heldName(4), null, "a view's own read of the task is not that open");
  keepOpen({ ...opened(4).data, name: "4.9.2..0.0" }); forgetTasks(4);
  assert.equal(heldName(4), null, "a write let the read go, and its name with it");
  // ...and what no write names is looked at behind the move: asked once nothing is on its way, drawn only where it comes back under another name
  keepOpen({ ...opened(4).data, name: "4.9.2..0.0" });
  const asked = [], looks = (name, more = {}) => ({ get: async (url, o) => { asked.push([url, o?.params]); return { data: { ...opened(4).data, name, task: { task: { TaskId: 4, ...more } } } }; } });
  lookAgain(looks("4.9.2..0.0", { Title: "the same read" }), 4); await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(asked, [["/api/tasks/4/open", { ahead: 1, look: 1 }]], "the look is one read, ahead: it touches no CLI");
  assert.equal(heldTask(4).task.Title, undefined, "a look that came back under the same name draws nothing");
  lookAgain(looks("4.9.2..1.0", { Title: "moved on disk" }), 4); await new Promise((r) => setTimeout(r, 0));
  assert.equal(heldTask(4).task.Title, "moved on disk"); assert.equal(heldName(4), "4.9.2..1.0", "one under another name is the read held from then on");
  const view = src("AssistantView.jsx");
  assert.match(view, /if \(data\.look\) lookAgain\(api, data\.look\);/, "the answer of a move says a read gone old, and the page looks behind it");
  assert.match(view, /have: \{ \[drew\.tid\]: heldName\(drew\.tid\) \}/, "the move says the name of the read its press drew the row from");
  assert.match(view, /if \(data\.open\?\.same\) \{ if \(data\.item\?\.tid && !heldTask\(data\.item\.tid\)\) prefetchTask\(api, data\.item\.tid\); \}\s*else if \(data\.open\) keepOpen\(data\.open\);/,
    "an answer that says `same` keeps the read in hand - and reads the task where a write let it go meanwhile");
});
