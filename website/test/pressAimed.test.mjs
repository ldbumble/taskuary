// A PRESS ACTS ON THE ITEM IT WAS AIMED AT (2026-10-25): a double-click on Mark done closed two tasks - the close drew the next task up at
// its press and the second click ran the verb that now answered to "done", the next task's. browser/press-aimed.test.mjs drives it whole.
import test from "node:test";
import assert from "node:assert/strict";

import { ONE_PRESS_MS, aimed, heldToItem, press, put, rowNow } from "../src/actionRow.js";

test("a drawn button runs its own card's verb, and nothing once another card holds that id", () => {
  const ran = [];
  put("task:a", [{ id: "done", group: "more", label: "Mark done", run: () => ran.push("a") }], "TQ-0001");
  const drawn = rowNow().list.find((x) => x.id === "done");
  assert.equal(drawn.of, "task:a");
  press("done", null, null, drawn.of);
  put("task:a", null); put("task:b", [{ id: "done", group: "more", label: "Mark done", run: () => ran.push("b") }], "TQ-0002");
  press("done", null, null, drawn.of);                     // the button drawn for the first task, pressed again
  assert.deepEqual(ran, ["a"], "a press drawn for one task ran another's");
  press("done", null, null, rowNow().list.find((x) => x.id === "done").of);
  press("done");                                           // the code's own press (the Advisor's real button) names no card
  assert.deepEqual(ran, ["a", "b", "b"]);
  put("task:b", null);
});

test("one gesture is one press: a second click, or a press within one press, on another item does nothing", () => {
  let t = 1e9;
  assert.ok(aimed("A", { detail: 1 }, t));
  assert.ok(!aimed("B", { detail: 2 }, (t += 450)), "the second click of a double-click acted on the next item");
  assert.ok(aimed("A", { detail: 2 }, (t += 10)), "the same item may take its own second click");
  assert.ok(!aimed("B", { detail: 0 }, (t += ONE_PRESS_MS - 50)), "a press within one press acted on the next item");
  assert.ok(aimed("B", { detail: 1 }, (t += ONE_PRESS_MS + 1)), "a press after one press is the owner's next move");
  assert.ok(aimed("", { detail: 0 }, (t += ONE_PRESS_MS + 1)) && aimed("C", { detail: 0 }, (t += 50)), "a press on an empty table holds nothing");
  // ...and A PRESS ON NO ITEM soon after one on an item is the owner's (the overnight audit, 2026-11-10): Next at the walk's end drew the walk
  // again, and pressed 0.3 s later it did nothing under a lit button - only a double-click's second click is held there
  assert.ok(aimed("D", { detail: 1 }, (t += ONE_PRESS_MS + 1)) && aimed("", { detail: 1 }, (t += 250)), "the end's walk again, pressed soon after Next");
  assert.ok(aimed("D", { detail: 1 }, (t += ONE_PRESS_MS + 1)) && !aimed("", { detail: 2 }, (t += 100)), "a double-click on Next never starts the walk again");
});

// Next moved over the rail and out of the guard: a double-click on Next brought an FYI up, read it and went on to the end (2026-12-28)
test("Next over the rail is held to the item it was pressed on, as on the canvas; Back and a rail row never are", () => {
  const at = (...holds) => ({ closest: (sel) => (sel.split(",").some((s) => holds.includes(s.trim())) ? {} : null) });
  assert.equal(heldToItem(at(".tq-rail-walk")), true, "a double-click on Next went past the item it brought");
  assert.equal(heldToItem(at(".tq-asst-col")), true);
  assert.equal(heldToItem(at("[data-tq-rail]")), false);
  assert.equal(heldToItem(at(".tq-rail-walk", "[data-tq-walk-back]")), false, "Back reads nothing: several quick presses are several steps");
  assert.equal(heldToItem(at()), false);
  assert.equal(heldToItem(null), false);
});
