// A ROUTINE'S CHAT STARTS OVER EACH RUN (the owner, 2026-11-30: "it should clear the chat and start over every day no?"): the runs before the
// newest are one fold over it - kept, opened by his press - and the newest run is drawn open. Invented content.
import assert from "node:assert/strict";
import test from "node:test";

import { runFold } from "../src/chatStream.js";

const opener = { id: "s:7", kind: "arrival" }, run = (day) => ({ id: `s:7:2026-11-${day} 08:01:00`, kind: "arrival" });
const turn = (id) => ({ id, kind: "turn", state: "done" });

test("the newest run is drawn open, every earlier run folded above it", () => {
  assert.equal(runFold([opener, turn("t:a:0")]), null, "one run: nothing folds");
  assert.deepEqual(runFold([opener, turn("t:a:0"), run(29), turn("t:b:0")]), { at: 2, n: 1 });
  assert.deepEqual(runFold([opener, turn("t:a:0"), run(29), turn("t:b:0"), { id: "l-1", kind: "line" }, run(30), turn("t:c:0")]), { at: 5, n: 2 });
});

test("a turn's own step key is never a run's start", () => {
  assert.equal(runFold([opener, turn("t:a:0"), { id: "s:abc123:log:4", kind: "step" }]), null);
});
