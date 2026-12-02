import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";
import { forgetTasks, heldSteps, heldTask, keepTask, prefetchTask } from "../src/taskDetail.js";

const src = (f) => readFileSync(fileURLToPath(new URL(`../src/${f}`, import.meta.url)), "utf8");
const fake = (calls) => ({ get: async (url) => { calls.push(url); const id = Number(url.split("/")[3]);
  return url.endsWith("/steps") ? { data: { steps: [{ id: 1, text: "Book the room" }] } } : { data: { task: { TaskId: id, DoneWhen: id === 9 ? "booked" : "" } } }; } });

// SWAP, NEVER CLEAR (G8): the view on the table draws its task on the first frame when the read was asked for ahead of it
test("a task read ahead is held for its view, once per task, and a goal brings its steps", async () => {
  forgetTasks();
  const calls = [], api = fake(calls);
  assert.equal(heldTask(4), null);
  await prefetchTask(api, 4); await prefetchTask(api, 4); await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(calls.filter((u) => u === "/api/tasks/4"), ["/api/tasks/4"], "one read per task while it is fresh");
  assert.ok(calls.includes("/api/terminals"), "the sessions come with it");
  // ...and never its waiting room: the view no longer draws it, and its own 3 s poll read it in series behind every task read (2026-10-26)
  assert.ok(!calls.some((u) => u.endsWith("/waitroom")), "no waiting room read for a view that draws none");
  assert.equal(heldTask(4).task.TaskId, 4);
  await prefetchTask(api, 9); await new Promise((r) => setTimeout(r, 0));
  assert.equal(heldSteps(9)[0].text, "Book the room");
  keepTask(9, { task: { TaskId: 9, DoneWhen: "booked", Title: "newer" } });
  assert.equal(heldTask(9).task.Title, "newer");
  assert.ok(heldSteps(9), "a view's own read keeps the goal's steps");
  keepTask(9, { task: { TaskId: 8 } });                    // another task's answer is never held under this one
  assert.equal(heldTask(9).task.Title, "newer");
  forgetTasks();
  assert.equal(heldTask(4), null);
});

// ...AND A VIEW MOUNTED BEFORE IT LANDED DRAWS IT AS IT LANDS (recorded 2026-11-12 on the built app: a rail row clicked straight away drew
// its head and then 830 ms of spinner where the chat goes - the read asked at the press landed half-way through and was never drawn)
test("a chat read ahead is in hand only once its list has landed too", async () => {
  forgetTasks();
  const { aheadChat, heldConversation } = await import("../src/taskDetail.js");
  let land; const chat = { messages: [], providers: [] }, list = { rev: "r2", items: [{ id: "a:8", kind: "line" }], pending: [] };
  const api = { get: (url) => (url.endsWith("/conversation") ? new Promise((r) => { land = () => r({ data: list }); })
    : Promise.resolve({ data: url.endsWith("/assistant") ? chat : { task: { TaskId: 8 } } })) };
  prefetchTask(api, 8); await new Promise((r) => setTimeout(r, 0));
  const p = aheadChat(8); let got = "out";
  p.then((d) => { got = d; }); await new Promise((r) => setTimeout(r, 0));
  assert.equal(got, "out", "the agent's state alone is not the chat");
  land(); await p;
  assert.equal(got, chat); assert.equal(heldConversation(8).rev, "r2");
});

// ...AND A WRITE TO THE TASK DOES NOT TAKE ITS CHAT'S FIRST PAINT AWAY (the bug hunt, 2026-11-12): a job just made and started writes to its
// task over and over in its first seconds, and each write let the chat read ahead go - the view opened on its head over an empty chat and
// read it all again. The task's own read is let go (its buttons must never be drawn stale); its chat is drawn from what was read and read again
test("a write lets the task's read go, but its chat's first paint stays - still awaited, still drawn - for a few seconds", async () => {
  forgetTasks();
  const { aheadChat, heldChat, heldConversation } = await import("../src/taskDetail.js");
  let land; const chat = { messages: [], providers: [] }, list = { rev: "r3", items: [{ id: "a:5", kind: "line" }], pending: [] };
  const api = { get: (url) => (url.endsWith("/assistant") ? new Promise((r) => { land = () => r({ data: chat }); })
    : Promise.resolve({ data: url.endsWith("/conversation") ? list : { task: { TaskId: 5 } } })) };
  prefetchTask(api, 5); await new Promise((r) => setTimeout(r, 0));
  forgetTasks(5);                                                                       // the job's first write
  assert.equal(heldTask(5), null, "the task's own read is let go");
  assert.equal(heldConversation(5)?.rev, "r3", "its chat's list still paints first");
  const p = aheadChat(5); assert.ok(p, "...and the read on its way is still waited for");
  keepTask(5, { task: { TaskId: 5, Title: "read again" } });                           // the view's own read of the task, kept since
  assert.equal(heldConversation(5)?.rev, "r3", "a task read kept after the write does not hide it");
  land(); await p; assert.equal(heldChat(5), chat);
  // ...and a write that names no task (an act, a sync) the same: the chat's first paint stays, the task's read goes
  prefetchTask(api, 6); await new Promise((r) => setTimeout(r, 0)); forgetTasks();
  assert.equal(heldTask(6), null); assert.equal(heldConversation(6)?.rev, "r3");
});

// THE RAIL WALK (2026-11-12): a coding task has no chat read - the server answers 422 - and that answer left its read "still on the way" for
// the whole two minutes it is held, so Next onto a stopped coding task drew the loading frame first, then the page faded in
test("a chat read that answered with nothing is no longer ahead: the view draws the task at once", async () => {
  forgetTasks();
  const { aheadChat } = await import("../src/taskDetail.js");
  const api = { get: (url) => (url.endsWith("/assistant") ? Promise.reject(Object.assign(new Error("422"), { response: { status: 422 } }))
    : Promise.resolve({ data: url.endsWith("/conversation") ? { items: [] } : { task: { TaskId: 9, Kind: "coding" } } })) };
  await prefetchTask(api, 9); await new Promise((r) => setTimeout(r, 0));
  assert.equal(aheadChat(9), null, "answered, even with no chat: nothing to wait for");
  assert.equal(heldTask(9).task.TaskId, 9, "...and the task's own read is drawn from its first frame");
});

test("a failed read ahead holds nothing, so the view reads it itself", async () => {
  forgetTasks();
  await prefetchTask({ get: async () => { throw new Error("down"); } }, 5);
  assert.equal(heldTask(5), null);
});

test("a task's session is held with it: unknown until read, null for a task no agent holds", async () => {
  const { heldTerm, keepTerms } = await import("../src/taskDetail.js");
  forgetTasks();
  assert.equal(heldTerm(3), undefined, "not read yet - the view looks for itself");
  keepTerms([{ taskId: 3, sid: "s1", alive: false }, { taskId: 3, sid: "s2", alive: true }]);
  assert.equal(heldTerm(3).sid, "s2", "the live one first, as findTerm picks");
  assert.equal(heldTerm(7), null);
  forgetTasks(7);
  assert.equal(heldTerm(3).sid, "s2", "another task's write leaves this one's session as it was");
  assert.equal(heldTerm(7), undefined, "...and its own is unknown again");
  forgetTasks();
  assert.equal(heldTerm(3), undefined, "a write that names no task lets the whole list go");
});

// WHICH READ IS NEWER (the owner, 2026-10-23: "this shows agent working but it's not working"): the rail was built under the server's lock
// for minutes, and its "agent working" stood over a task whose own read said the agent had finished - a task read asked after the rail's
// is the newer word on that task, for its rail row and its header pill alike
test("a task read speaks over the rail only when it was asked after the rail's, and the rail draws again when one says something new", async () => {
  const { notePile, noteRead, pageRead, watchReads } = await import("../src/taskDetail.js");
  forgetTasks();
  const seen = [], stop = watchReads((tid) => seen.push(tid));
  notePile(1000);
  noteRead(7, { task: { TaskId: 7 }, state: "approve", session: null }, 900);
  assert.equal(pageRead(7), null, "a read asked before the rail's is older than it");
  noteRead(7, { task: { TaskId: 7 }, state: "approve", session: { alive: false } }, 1100);
  assert.deepEqual(pageRead(7), { at: 1100, state: "approve", status: null, working: false, rec: null });
  noteRead(7, { task: { TaskId: 7 }, state: "working", session: { alive: true } }, 1050);
  assert.equal(pageRead(7).state, "approve", "a read asked earlier never overwrites a later one, whenever it lands");
  noteRead(7, { task: { TaskId: 8 } }, 1200);
  assert.equal(pageRead(7).at, 1100, "another task's answer is never kept under this one");
  notePile(1300);
  assert.equal(pageRead(7), null, "a newer rail stands again");
  keepTask(7, { task: { TaskId: 7 }, state: "agentdone" }, undefined, 1400);
  assert.equal(pageRead(7).state, "agentdone", "the page's own read is kept with the moment it was asked");
  assert.deepEqual(seen, [7, 7], "a read that says the same thing again draws nothing");
  stop(); forgetTasks();
  assert.equal(pageRead(7), null);
});
