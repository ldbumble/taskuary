// The real loop, round 4: two replays "did not start", and neither was the app's. One CLI names an MCP tool `mcp__server.tool`, the other
// `mcp__server__tool`; the proof turn read only the second, so a walled agent listing Taskuary's tools alone was stopped as carrying one
// outside them. And a walk's record was written when its task ended: one ended from outside in the middle of a move left no record and no
// server log, and was judged as never run.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { keeper, mcpTools, outside } from "../browser/walk-record.mjs";

const OWN = "functions.exec_command\nmcp__taskuary.ask_owner\nmcp__taskuary.end_turn\nmcp__taskuary__propose\nmcp__taskuary.ask_owner\nimage_gen.imagegen";

test("an agent's tools are read in either CLI's spelling, each once, and only another server's are outside Taskuary's", () => {
  const own = mcpTools(OWN);
  assert.deepEqual(own.map((t) => t.name), ["mcp__taskuary.ask_owner", "mcp__taskuary.end_turn", "mcp__taskuary__propose"]);
  assert.deepEqual(outside(own), []);
  assert.deepEqual(outside(mcpTools(`${OWN}\nmcp__vendor.send_mail\nmcp__vendor_docs__read\nmcp__taskuary_x__read`)), ["mcp__vendor.send_mail", "mcp__vendor_docs__read", "mcp__taskuary_x__read"]);
});

test("a walk's record and its server's log are on disk from the first step, whole at every write", async () => {
  const dir = mkdtempSync(path.join(os.tmpdir(), "walk-record-")), read = (n) => readFileSync(path.join(dir, n), "utf8");
  try {
    let said = "started";
    const result = { tasks: [] }, save = keeper(dir, result, () => said);
    await save();
    assert.deepEqual(JSON.parse(read("walk.json")), { tasks: [] });          // ...before any task is opened
    result.tasks.push({ task: 7, rounds: [{ round: 1 }] }); said = "started\nturn 1";
    save(); await save();                                                    // ...two at once: one after the other, never one over the other
    assert.equal(JSON.parse(read("walk.json")).tasks[0].task, 7);
    assert.equal(read("server.log"), "started\nturn 1");
    assert.deepEqual(readdirSync(dir).sort(), ["server.log", "walk.json"]);  // ...nothing half-written left beside them
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("the walk has one reading of a tool's server and saves at each step", () => {
  const walk = readFileSync(new URL("../browser/real-walk.mjs", import.meta.url), "utf8");
  assert.ok(!walk.includes('startsWith("mcp__taskuary__")'));
  assert.ok(walk.split("await save()").length - 1 >= 6);
});
