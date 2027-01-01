// The owner, 2026-12-30: old tasks and notices go together, counted before anything does.
import test from "node:test";
import assert from "node:assert/strict";
import { clearSays, hoursOf } from "../src/clearOld.js";

test("the line says what closes, what is marked read and what stays, and never a nought", () => {
  assert.equal(clearSays({ tasks: 12, notices: 22, stay: 3 }), "12 tasks closed, 22 items marked read. 3 stay: an agent or your answer is on them.");
  assert.equal(clearSays({ tasks: 1, notices: 0, stay: 1 }), "1 task closed. 1 stays: an agent or your answer is on it.");
  assert.equal(clearSays({ tasks: 0, notices: 0, stay: 0 }), "Nothing on your list is that old.");
});

test("how old is his to say: any number of hours, days or weeks, and nothing is counted until it is one", () => {
  assert.deepEqual([hoursOf("6", "hours"), hoursOf("1", "days"), hoursOf(" 3 ", "weeks")], [6, 24, 504]);
  for (const x of ["", "0", "-2", "1.5", "a day", "99999"]) assert.equal(hoursOf(x, "days"), 0, x);
});
