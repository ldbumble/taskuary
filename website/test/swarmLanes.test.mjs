// The swarm at work (SwarmStrip.jsx): each helper a lane on one clock, what it does now in the chat's own words - never a row of the chat
import test from "node:test";
import assert from "node:assert/strict";
import { clock, doingOf, stepsIn, firstLine, headOf, lanesOf, nameOf } from "../src/swarmLanes.js";

const step = (id, at, command, status = "completed") => ({ id, at, status, name: "Bash", args: { command } });
const DATA = { now: 160, helpers: [
  { id: "a", name: "qa", state: "working", at: 100, ended: 0, said: "", steps: [step("1", 110, "rg -n setup src"), step("2", 150, "npm test", "in_progress")] },
  { id: "b", name: "security", state: "done", at: 100, ended: 130, said: "## Found\n**No secret** is shown.", steps: [step("3", 115, "npm run build", "failed")] },
  { id: "c", name: "product_strategy", state: "working", at: 120, ended: 0, said: "", steps: [] }] };

test("older calls count toward the total without expanding the visible history", () => {
  const { lanes: [lane] } = lanesOf({ now: DATA.now, helpers: [{ ...DATA.helpers[0], cut: 2 }] });
  assert.equal(lane.n, 4);
  assert.equal(lane.steps.length, 2);
});

test("each helper is a lane that says who it is, where it is and what it does now", () => {
  const { lanes, working, took } = lanesOf(DATA);
  assert.deepEqual(lanes.map((l) => [l.name, l.word, l.n, l.took]), [["QA", "Working", 2, 60], ["Security", "Finished", 1, 30], ["Product strategy", "Working", 0, 40]]);
  assert.equal(working, 2); assert.equal(took, 60);
  assert.match(lanes[0].doing, /test/i); assert.equal(lanes[1].doing, "No secret is shown."); assert.equal(lanes[2].doing, "Reading its part of the job");
  assert.equal(lanes[1].ticks[0].bad, true); assert.equal(lanes[0].ticks[1].bad, false);
  for (const l of lanes) for (const t of l.ticks) assert.ok(t.x >= 0 && t.x <= 100 && t.color.light);
});
test("a finished swarm's clock stands still, however long ago it was", () => {
  const done = { now: 99999, helpers: DATA.helpers.map((h) => ({ ...h, state: "done", ended: h.ended || 170 })) };
  assert.equal(lanesOf(done).took, 70); assert.equal(headOf(lanesOf(done)), "3 helpers finished");
});
test("a step that failed is never said as done", () => {
  const say = (name, args, status) => doingOf(stepsIn({ steps: [{ id: "1", at: 1, name, args, status }] })[0]), f = { file_path: "C:/w/ab.txt", content: "x" };
  assert.deepEqual([say("Write", f, "failed"), say("Write", f, "completed"), say("Write", f, "in_progress")], ["Writing ab.txt did not work", "Wrote ab.txt", "Writing ab.txt"]);
});
test("its words", () => {
  assert.equal(headOf(lanesOf(DATA)), "2 of 3 helpers at work"); assert.equal(headOf(lanesOf({ now: 1, helpers: [{ ...DATA.helpers[0], state: "stopped" }] })), "1 helper, 1 stopped");
  assert.deepEqual([clock(9), clock(75), nameOf("ui-review"), firstLine("\n- **One** `two`\nthree")], ["9s", "1m 15s", "Ui review", "One two"]);
  assert.deepEqual(lanesOf({ helpers: [] }).lanes, []); assert.deepEqual(lanesOf(null).lanes, []);
});
