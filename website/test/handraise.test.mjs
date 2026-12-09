import test from "node:test";
import assert from "node:assert/strict";


import { advanceHandRaises, claimHandRaise, dismissHandRaise, enqueueHandRaise,
  handRaiseWhat, isWatchingTask, loadHandRaiseState, LOOK, LOOK_MOST, nextLook, nonOverlapping, pruneHandRaises,
  saveHandRaiseState } from "../src/handraiseState.js";

const session = (overrides = {}) => ({ TaskId: 247, AgentName: "coding", cli: "codex", kind: "session",
  StartedAt: "2026-08-30 00:00:00", phase: "working", waiting: false, idle: 2,
  Title: "Fix notifications", tail: ["working"], ...overrides });

test("a parked session raises once only after it was seen working", () => {
  let t = advanceHandRaises({}, [session()]);
  assert.deepEqual(t.raises, []);
  t = advanceHandRaises(t.state, [session({ phase: "parked", waiting: true, tail: ["Done.", ">"] })]);
  assert.equal(t.raises.length, 1);
  assert.equal(t.raises[0].ref, "TQ-0247");
  t = advanceHandRaises(t.state, [session({ phase: "parked", waiting: true })]);
  assert.deepEqual(t.raises, []);
});

test("a fast question already parked on the first poll raises immediately", () => {
  const t = advanceHandRaises({}, [session({ phase: "parked", waiting: true, asking: true })]);
  assert.equal(t.raises.length, 1);
  assert.equal(t.raises[0].asking, true);
  assert.equal(t.raises[0].eventId.endsWith(":1"), true);
});

test("an unknown idle screen must repeat, so one flaky poll cannot ring", () => {
  let t = advanceHandRaises({}, [session({ phase: "unknown" })]);
  t = advanceHandRaises(t.state, [session({ phase: "unknown", waiting: true, idle: 60 })]);
  assert.deepEqual(t.raises, []);
  t = advanceHandRaises(t.state, [session({ phase: "unknown", waiting: false, idle: 3 })]);
  assert.deepEqual(t.raises, []); // the glitch cleared and never became stable
  t = advanceHandRaises(t.state, [session({ phase: "unknown", waiting: true, idle: 60 })]);
  assert.deepEqual(t.raises, []);
  t = advanceHandRaises(t.state, [session({ phase: "unknown", waiting: true, idle: 68 })]);
  assert.equal(t.raises.length, 1);
});

test("a missed live-runs row preserves the working history", () => {
  let t = advanceHandRaises({}, [session()]);
  t = advanceHandRaises(t.state, []);
  assert.deepEqual(t.raises, []);
  t = advanceHandRaises(t.state, [session({ phase: "parked", waiting: true })]);
  assert.equal(t.raises.length, 1);
});

test("a process disappearing twice raises a finished event, but a parked session does not also finish", () => {
  let working = advanceHandRaises({}, [session()]);
  working = advanceHandRaises(working.state, []);
  assert.deepEqual(working.raises, []);
  working = advanceHandRaises(working.state, []);
  assert.equal(working.raises.length, 1);
  assert.equal(handRaiseWhat(working.raises[0]), "Agent finished");      // Agent, never its tool (2026-11-08)

  let parked = advanceHandRaises({}, [session({ phase: "parked", waiting: true })]);
  assert.equal(parked.raises.length, 1);
  parked = advanceHandRaises(parked.state, []);
  parked = advanceHandRaises(parked.state, []);
  assert.deepEqual(parked.raises, []);
});

test("a replacement session already asking raises independently", () => {
  let t = advanceHandRaises({}, [session()]);
  t = advanceHandRaises(t.state, [session({ StartedAt: "2026-08-30 00:01:00", phase: "parked", waiting: true })]);
  assert.equal(t.raises.length, 1);
});

test("an interactive session wins over a duplicate headless run row", () => {
  const run = { TaskId: 247, AgentName: "coding", kind: "run", RunId: 8, StartedAt: "2026-08-30 00:00:00" };
  let t = advanceHandRaises({}, [session(), run]);
  t = advanceHandRaises(t.state, [run, session({ phase: "parked", waiting: true })]);
  assert.equal(t.raises.length, 1);
});

test("browser windows claim an event once but allow the next waiting cycle", () => {
  const values = new Map(), storage = { getItem: (k) => values.get(k), setItem: (k, v) => values.set(k, v) };
  const raise = { tid: 247, identity: "session:now:codex", eventId: "session:now:codex:1" };
  assert.equal(claimHandRaise(storage, raise), true);
  assert.equal(claimHandRaise(storage, raise), false);
  assert.equal(claimHandRaise(storage, { ...raise, eventId: "session:now:codex:2" }), true);
});

test("tracker state survives a reload so an existing wait is not replayed", () => {
  const values = new Map(), storage = { getItem: (k) => values.get(k), setItem: (k, v) => values.set(k, v) };
  const first = advanceHandRaises({}, [session({ phase: "parked", waiting: true })]);
  assert.equal(first.raises.length, 1);
  saveHandRaiseState(storage, first.state);
  const afterReload = advanceHandRaises(loadHandRaiseState(storage), [session({ phase: "parked", waiting: true })]);
  assert.deepEqual(afterReload.raises, []);
});

test("watching suppression follows the selected task exactly", () => {
  assert.equal(isWatchingTask("Tasks", 247, 247), true);
  assert.equal(isWatchingTask("Tasks", 246, 247), false);
  assert.equal(isWatchingTask("Board", 247, 247), false);
});

test("simultaneous agents queue in arrival order instead of overwriting each other", () => {
  let queue = enqueueHandRaise([], { tid: 246 });
  queue = enqueueHandRaise(queue, { tid: 247 });
  assert.deepEqual(queue.map((r) => r.tid), [246, 247]);
  assert.deepEqual(dismissHandRaise(queue).map((r) => r.tid), [247]);
});

test("a slow poll cannot overlap and land out of order", async () => {
  let finish, calls = 0;
  const poll = nonOverlapping(() => { calls += 1; return new Promise((resolve) => { finish = resolve; }); });
  const first = poll();
  assert.equal(await poll(), false);
  assert.equal(calls, 1);
  finish();
  assert.equal(await first, true);
  const third = poll();
  assert.equal(calls, 2);
  finish();
  assert.equal(await third, true);
});

test("a queued hand whose session has gone is let go - a task deleted while its agent asked (email walk 2026-10-29)", () => {
  const asked = { tid: 4, asking: true, finished: false }, done = { tid: 9, finished: true }, other = { tid: 247, asking: true };
  const q = [asked, done, other];
  assert.deepEqual(pruneHandRaises(q, [session()]), [done, other]);
  assert.equal(pruneHandRaises(q, [session(), session({ TaskId: 4 })]), q, "nothing gone: the same queue, no re-render");
  assert.deepEqual(pruneHandRaises([], []), []);
});

// THE HAND-RAISE WATCH ASKS NOTHING WHILE NOTHING CAN CHANGE (the owner, 2026-12-09: "if code is running for no reason it should be fixed"):
// /api/runs/live was read every 8 s for as long as any agent was live - 4069 reads in his log, most over sessions parked on him. What moves
// is pushed; it looks by itself only while a session is at work, or a change it saw is not yet confirmed
test("the hand-raise watch looks by itself only while a session is at work or a change is unconfirmed, and calms while nothing is pushed", () => {
  const parked = { kind: "session", TaskId: 1, waiting: true }, asking = { kind: "session", TaskId: 2, waiting: true, asking: true };
  const atWork = { kind: "session", TaskId: 3, waiting: false, phase: "working", idle: 2 }, run = { kind: "run", TaskId: 4, idle: 0 };
  assert.equal(nextLook({}, [], 0), null, "no agent live: nothing to look for");
  assert.equal(nextLook({}, [parked, asking], 5), null, "every session waiting on him: its next move is his, and is pushed");
  assert.equal(nextLook({}, [run], 0), null, "a headless run's end is a write, pushed");
  assert.equal(nextLook({}, [parked, atWork], 0), LOOK, "a session at work can go quiet with no event: looked at");
  assert.deepEqual([1, 2, 3, 9].map((q) => nextLook({}, [atWork], q)), [2 * LOOK, 4 * LOOK, 8 * LOOK, LOOK_MOST], "...more slowly while nothing is pushed");
  let reads = 0; for (let at = 0, q = 0; at < 600000; at += nextLook({}, [atWork], q++)) reads += 1;
  assert.ok(reads <= 13, `${reads} reads in ten silent minutes of one session at work (it was 75)`);
  // ...and a screen Taskuary cannot read parks by its quiet alone: looked at as its 45 s come due, never later
  assert.equal(nextLook({}, [{ kind: "session", TaskId: 5, waiting: false, idle: 30 }], 4), 16000);
  assert.equal(nextLook({}, [{ kind: "session", TaskId: 5, waiting: false, idle: 50 }], 4), 2000, "past due and not yet said: confirmed two seconds on");
  assert.equal(nextLook({ 3: { candidate: "waiting", count: 1 } }, [parked], 9), LOOK, "an unknown quiet screen seen once is confirmed by the next look");
  assert.equal(nextLook({ 4: { missing: 1 } }, [], 9), LOOK, "...and a row gone once");
  assert.equal(nextLook({ 4: { missing: 2, ended: true } }, [], 0), null, "an ended one is over");
});
