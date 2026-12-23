// A move is timed from his press to the task being readable, and told with the next move (moveTiming.js)
import test from "node:test";
import assert from "node:assert/strict";
import { takeMove, watchMove } from "../src/moveTiming.js";

const desk = () => { let t = 0, up = null; const fs = [];
  return { at: { now: () => t, frame: (f) => fs.push(f), seen: (id) => id === up }, to: (ms, show) => { t = ms; if (show !== undefined) up = show; fs.splice(0).forEach((f) => f()); } }; };

test("the row drawn at the press is timed when it can be read, and told once", () => {
  const d = desk(), w = watchMove({ press: "p1", how: "next", pressed: 0, ahead: 4 }, d.at);
  d.to(50); d.to(120, 4); w.answered(4); d.to(900);
  assert.deepEqual(takeMove(), { press: "p1", how: "next", queued: 0, ahead: 4, landed: 4, answered: 120, drawn: 120 });
  assert.equal(takeMove(), null);
});
test("an answer that brings another row is waited for anew", () => {
  const d = desk(), w = watchMove({ press: "p2", how: "back", pressed: 0, ahead: 4 }, d.at);
  d.to(100, 4); d.to(300); w.answered(9); d.to(400); assert.equal(takeMove(), null);
  d.to(700, 9); const m = takeMove(); assert.deepEqual([m.ahead, m.landed, m.answered, m.drawn], [4, 9, 300, 700]);
});
test("a move that failed tells nothing, and one never readable ends", () => {
  const d = desk(), w = watchMove({ press: "p3", how: "next", pressed: 0 }, d.at); w.failed(); d.to(50); assert.equal(takeMove(), null);
  const e = desk(), v = watchMove({ press: "p4", how: "next", pressed: 0 }, e.at); v.answered(7); e.to(31000); assert.equal(takeMove().drawn, null);
});
