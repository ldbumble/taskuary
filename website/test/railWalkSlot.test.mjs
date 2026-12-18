import test from "node:test";
import assert from "node:assert/strict";
import { railNavigation, rowOf } from "../src/actionRow.js";

const back = { id: "nav:back", group: "back", label: "Back" };
const day = { id: "welcome:walk", group: "decide", label: "Walk me through my tasks" };
const restart = { ...day, id: "chat:walk" };
const next = { id: "next", group: "next", label: "Next" };

test("day, item, final FYI and restart have one navigation pair on the rail", () => {
  for (const [items, right] of [[[day], day], [[day, next], next], [[next, restart], next], [[day, restart], restart], [[restart], restart]]) {
    const verbs = { list: [back, ...items] };
    const row = rowOf(railNavigation(verbs));
    assert.equal(row.back.id, back.id);
    assert.equal(row.next.id, right.id);
    assert.equal(row.decide.length + row.more.length + row.agent.length, 0);
    assert.equal(items[0].group, verbs.list[1].group);
  }
});

test("rail retains the disabled start, handler and owner without modifying the phone row", () => {
  const start = { ...restart, disabled: true, of: "chat", run: () => 42 };
  const verbs = { list: [back, start] };
  const { next } = rowOf(railNavigation(verbs));
  assert.equal(next.disabled, true);
  assert.equal(next.of, "chat");
  assert.equal(next.run(), 42);
  assert.equal(rowOf(verbs).next, null);
});
