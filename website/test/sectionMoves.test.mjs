// LOCKED (tests/contract/LOCK, the owner, 2026-12-07: "the switching of tasks in the rail is still a little finicky ... the task does not expand to
// wider size right away. Make it instant please ... Then lock"). A task picked on the rail is drawn before its detail lands - laid on its first
// section - and homed on its chat when the detail comes; the chat's slot then slid wide over 220ms. ONLY HIS SWITCH MOVES: the page's own placing
// draws at once, a section he opens by hand slides. One rule (taskLayout.SLOT, read off sectionFade's `moved`), for a task and an item alike.
import test from "node:test";
import assert from "node:assert/strict";
import { SLOT, sectionFade } from "../src/taskLayout.js";

// the page's record over a run of renders: [open section, item, its home section once known] -> each render's slot for its open section
const run = (steps) => { let memo = null;
  return steps.map(([open, of, home]) => { memo = sectionFade(memo, open, of, home); return SLOT(true, 34, memo.moved).transition; }); };

test("a task picked on the rail is laid where it opens at once - drawn before its detail, then homed on its chat - never slid", () => {
  // ...task one, on its chat; then task two from the rail: drawn on Came from before its detail, then homed on its chat
  const got = run([["agent", "t1", "agent"], ["from", "t2", null], ["agent", "t2", "agent"], ["agent", "t2", "agent"]]);
  assert.deepEqual(got, ["none", "none", "none", "none"]);
});

test("an item from the rail (a report, an FYI) is laid at once as a task is", () => {
  assert.deepEqual(run([["about", "r1", null], ["from", "r2", null], ["about", "r2", "about"]]), ["none", "none", "none"]);
});

test("a section he opens by hand slides open - only his switch moves", () => {
  const got = run([["agent", "t1", "agent"], ["from", "t1", "agent"]]);
  assert.equal(got[0], "none"); assert.match(got[1], /flex-grow \d+ms/);
});

test("the closed slot is its tab's width, the open one takes the rest", () => {
  assert.equal(SLOT(false, 34, false).flex, "0 0 34px"); assert.equal(SLOT(true, 34, false).flex, "1 1 0px");
});
