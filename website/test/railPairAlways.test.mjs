// THE RAIL ALWAYS HAS ITS TWO BUTTONS (the owner, 2026-12-23: "no buttons ever on top ... we should have walk me through my tasks on top of
// rail as well with it being grayed out. Don't move buttons"): with nothing waiting no card brings a Next, and Back stood alone there while New
// and Change my setup were drawn over the chat.
import test from "node:test";
import assert from "node:assert/strict";
import { BACK, WALK, railNavigation, rowOf, splitRow } from "../src/actionRow.js";

const v = (id, group, extra = {}) => ({ id, group, label: id, tone: "s", ...extra });
const back = v(BACK, "back", { disabled: true }), walk = v(WALK, "decide", { disabled: true });
const rail = (...list) => splitRow(rowOf(railNavigation({ ref: "", list: [back, ...list] })), null, true).row;

test("nothing waiting: Back and the greyed walk on the rail, and no other button in the row over the chat", () => {
  const r = rail(walk);
  assert.deepEqual([r.back.id, r.next.id, r.next.disabled], [BACK, WALK, true]);
  assert.deepEqual([...r.decide, ...r.agent, ...r.more], []);
});

test("the rail's own walk gives its place to a Next, the day's Walk or a walk's end - never a third button", () => {
  for (const [other, id] of [[v("next", "next"), "next"], [v("welcome:walk", "decide"), "welcome:walk"], [v("chat:walk", "decide"), "chat:walk"]]) {
    const r = rail(walk, other);
    assert.equal(r.next.id, id);
    assert.deepEqual([...r.decide, ...r.agent, ...r.more], []);
  }
});
