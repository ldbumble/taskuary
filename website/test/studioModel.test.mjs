import test from "node:test";
import assert from "node:assert/strict";

import { studioSeats, studioTaskWaits } from "../src/studioModel.js";

test("the office seats live work first and keeps waiting work visible", () => {
  const tasks = [
    { TaskId: 1, Status: "open", Title: "queued" },
    { TaskId: 2, Status: "waiting", Title: "needs owner" },
    { TaskId: 3, Status: "in_progress", RunStatus: "running", Title: "live" },
  ];
  assert.deepEqual(studioSeats(tasks, 2).map((task) => task.TaskId), [3, 2]);
  assert.equal(studioSeats(tasks, 99).length, 8);
});

test("an agent the Board lists as waiting on you is waiting here too, not working (B20)", () => {
  const quiet = { Status: "in_progress", Kind: "general", RunStatus: "running", RunAgent: "atlas", RunStartedAt: "2026-09-10 12:00:00" };
  assert.ok(studioTaskWaits(quiet, { kind: "session", waiting: true }));
  assert.ok(studioTaskWaits(quiet, { kind: "session", idle: 60 }));
  assert.ok(studioTaskWaits({ ...quiet, State: { key: "blocked" } }));
  assert.ok(studioTaskWaits({ ...quiet, Session: { alive: true, waiting: true } }));
  assert.ok(!studioTaskWaits(quiet, { kind: "session", waiting: false }));
});
