// The real loop, round 4: two replays "did not start", and neither was the app's. One CLI names an MCP tool `mcp__server.tool`, the other
// `mcp__server__tool`; the proof turn read only the second, so a walled agent listing Taskuary's tools alone was stopped as carrying one
// outside them. And a walk's record was written when its task ended: one ended from outside in the middle of a move left no record and no
// server log, and was judged as never run.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { keeper, mcpTools, outside, pressFor } from "../browser/walk-record.mjs";

const OWN = "functions.exec_command\nmcp__taskuary.ask_owner\nmcp__taskuary.show\nmcp__taskuary__propose\nmcp__taskuary.ask_owner\nimage_gen.imagegen";

test("an agent's tools are read in either CLI's spelling, each once, and only another server's are outside Taskuary's", () => {
  const own = mcpTools(OWN);
  assert.deepEqual(own.map((t) => t.name), ["mcp__taskuary.ask_owner", "mcp__taskuary.show", "mcp__taskuary__propose"]);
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

// The real loop, round 6: a replay asked the agent to read a connected system and set up what needed doing. Its agent took 9-15 s to open,
// and a turn at work that has drawn nothing yet is its dots alone - no head, so no Stop on it. The walks read "at work" off that Stop: they
// saw a calm chat five seconds in, pressed a card that was not there yet, and judged a turn still reading as one that raised nothing.
// "At work" is the turn's own state, drawn on every turn at work, headed or not.
import { JSDOM } from "jsdom";
import { AT_WORK } from "../browser/walk-record.mjs";

test("a turn at work is at work before it draws anything, and a turn that ended is not", () => {
  const at = (html) => !!new JSDOM(`<div data-tq-task-page="7"><div class="tq-aui-viewport">${html}</div></div>`).window.document.querySelector(`[data-tq-task-page="7"] :is(${AT_WORK})`);
  const his = `<div class="tq-aui-user" data-tq-item="a:7">Look at what my connection shows and set up anything that needs doing.</div>`;
  for (const s of ["starting", "working"]) assert.ok(at(`${his}<div data-tq-item="t:1" data-tq-turn="${s}" data-tq-turn-unborn style="display:contents"><div data-tq-working><i></i></div></div>`), s);
  assert.ok(at(`${his}<div class="tq-aui-agent" data-tq-turn="working"><div class="tq-aui-role">Agent<button data-tq-stop-run></button></div></div>`));
  assert.ok(!at(`${his}<div class="tq-aui-agent" data-tq-turn="done">Nothing in it needs you this week.</div>`));
  assert.ok(!at(his));
  // ...and every turn the chat draws says its state there, the unborn one too
  const src = readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf8");
  assert.equal([...src.matchAll(/data-tq-chat-line=\{key\} data-tq-turn=\{t\.state\}/g)].length, 2);
});

// The walk of 2026-12-10: his recorded yes met a bulk card (items) where his history had a single card; matched by kind it was dismissed, found
// no Dismiss and was "left waiting, nothing pressed". His move's intent picks the press by its role on whatever card waits.
test("his yes presses the card's yes - a bulk card's do-them-all too - and his no its Dismiss, never a kind match", () => {
  const card = (...ids) => ({ buttons: ids.map((id) => ({ id: id.replace("~", ""), off: id.startsWith("~") })) });
  assert.equal(pressFor(card("edit", "dismiss", "approve"), true).id, "approve");
  assert.equal(pressFor(card("dismiss", "approve"), false).id, "dismiss");
  assert.equal(pressFor(card("run"), true).id, "run");                       // ...a bulk card: one press does every item
  assert.equal(pressFor(card("run"), false), null);                          // ...and has no Dismiss: said, never a yes in its place
  assert.equal(pressFor(card("~approve", "connect", "reject"), true), null);
  assert.equal(pressFor(card("~approve", "reject"), false).id, "reject");
});
