import test from "node:test";
import assert from "node:assert/strict";
import { listAtWork, startSeen, withPressedStart } from "../src/trustStart.js";

// The owner, 2026-12-03: he pressed Trust and the chat said "You trusted the sender", then nothing for about five seconds, then "Agent · working".
// His Trust draws the turn it starts from the press, as his typed line does, until the chat's own read has one at work.
const said = { id: "p:41", kind: "press", text: "You trusted the sender" };

test("the turn his Trust starts stands under it from the press, while the chat's read has none at work", () => {
  const got = withPressedStart({ items: [said], pending: [] }, 1_796_330_000_000);
  assert.deepEqual(got.items.map((x) => [x.kind, x.state || ""]), [["press", ""], ["turn", "starting"]]);
});

test("the chat's own turn takes its place, and with no press nothing is added", () => {
  const own = { items: [said, { id: "t:9", kind: "turn", state: "starting" }], pending: [] };
  assert.equal(withPressedStart(own, 1_796_330_000_000), own, "the server's turn, never a second");
  assert.ok(listAtWork(own));
  const rest = { items: [said], pending: [] };
  assert.equal(withPressedStart(rest, 0), rest);
  assert.ok(!listAtWork({ items: [said, { id: "t:9", kind: "turn", state: "done" }] }), "an ended turn is not at work");
});

test("a turn begun since the press that has ended already spends it: the drawn start never outlives the real one", () => {
  const at = 1_796_330_000_000, done = { items: [said, { id: "t:9", kind: "turn", state: "done", started: at / 1000 + 2 }], pending: [] };
  assert.ok(startSeen(done, at));
  assert.equal(withPressedStart(done, at), done);
  assert.ok(!startSeen({ items: [said, { id: "t:8", kind: "turn", state: "done", started: at / 1000 - 600 }] }, at), "an older turn is not its start");
});
