// ONE STATUS, ON THE ROW'S LINE TOO (the design judge, 2026-12-07, a recorded walk: the header said "waiting for your input" over a delete card
// and the rail row under it "waiting for their input" - the rail's own `why`, written when a chaser had made the task theirs). Every state a
// task can be in x every lane its row can have been built in, a chat task and not: the words the row draws - its status word and its line -
// are the header chip's, never the words of the lane it was built in. Locked: tests/contract/LOCK. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import { chatOf, forgetStatuses, noteStatus, railStatus, rowWhy, taskStatus } from "../src/railStatus.js";

test("for every task state and every lane its row was built in, the row's words are the header chip's", async () => {
  const { LANE_META, STATE_META, KIND_META } = await import("../src/funnelPile.js");
  const metas = { ...STATE_META, ...KIND_META, ...LANE_META }, lanes = Object.keys(LANE_META);
  let tid = 9000;
  for (const [key, m] of Object.entries(metas)) for (const lane of lanes) for (const chat of [false, true]) {
    forgetStatuses();
    // ...the server's one status for the task (taskstate.status), on a row whose `why` is the sentence of the lane it was built in
    const State = { key, word: m.word, hint: m.hint, mark: m.mark, spins: key === "working", rev: 5 };
    const row = { tid: ++tid, lane, kind: "agent", chat, why: LANE_META[lane].word, State };
    const chip = taskStatus({ rail: row, chat: chatOf(row), state: key, server: State });
    assert.equal(railStatus(row).word, chip.word, `${key} on a ${lane} row: the row's status word`);
    assert.equal(rowWhy(row), chip.word, `${key} on a ${lane} row${chat ? " (chat)" : ""}: the row's line`);
  }
  forgetStatuses();
  // ...its own line where the status has one - what a watch waits for, a slow model - and never the lane's definition (walk 31)
  const watch = "back when Erin Blake answers on the thread";
  assert.equal(rowWhy({ tid: 1, lane: "theirs", why: "waiting for their input", State: { key: "watching", word: "watching", hint: watch, rev: 1 } }), watch);
  // ...and the page's newest word on the task wins over the row's read, on the line as on the mark (statusOf)
  forgetStatuses();
  noteStatus(77, { key: "blocked", word: "waiting for your input", rev: 9 });
  assert.equal(rowWhy({ tid: 77, lane: "theirs", why: "waiting for their input", State: { key: "theirs", word: "waiting for their input", rev: 3 } }), "waiting for your input");
  // ...a row that wears no State of its task's - an arrival's own words, an idea - keeps the rail's line
  assert.equal(rowWhy({ tid: 78, lane: "asked", why: "Gail Moreno asked for the Q3 budget" }), "Gail Moreno asked for the Q3 budget");
  forgetStatuses();
});
