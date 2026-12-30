// ONE CHAT FOR EVERY TASK'S AGENT (the owner, 2026-11-06: "maybe one shared chat object for coding and regular but for coding default tool call
// backs are high and low for general agents, just summary though the settings can be changed. and diff shows up if there is branch or checkout
// stuff available. But combine the code as much as possible"). One mapper (chatStream.js) both sources feed, one component (GeneralWorkspace.jsx),
// three detail levels - and every chat fix of the day held in it. Invented people and repos only.
import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { calmParts, chatSource, eventsOf, turnParts } from "../src/chatStream.js";
import { activityLabel, beside, helperLine, stumbled } from "../src/agentSteps.js";
import { SHIPPED, defaultDetail, detailFor, keepOwnDetail, ownDetail } from "../src/chatDetail.js";

const call = (id, name, args, extra = {}) => ({ type: "tool_call", name, detail: { tool_call_id: id, args, ...extra } });
const done = (id, result = "") => ({ type: "tool_result", name: id, detail: { tool_call_id: id, result } });
const words = (t) => ({ type: "progress", name: "text", detail: t });

test("a general agent that edits files gets its edit rows with diffs; a call that carries no diff stays a step", () => {
  // ...the diff the call's own row carries (conversation.acp_of_trace: a Write's content is its diff) - the page reads no arguments for one
  const parts = turnParts([call("w", "Write", { file_path: "portal/new.js" }, { file: "portal/new.js", edit: { whole: true, parts: [{ old: "", new: "x\ny\n" }] } }), done("w"),
    call("e", "Edit", { file_path: "portal/app.js" }), done("e")]);
  assert.deepEqual(parts.map((p) => p.type), ["edit", "work"]);
  assert.equal(parts[0].summary, "Wrote new.js (+2 −0)");
});

// ── 2. parallel work and helpers ────────────────────────────────────────────────────────────────
// the owner, 2026-11-06: "it's spinning but not the last thing … if it's still working why are we on next thing, shouldn't it be in order? unless
// it's in parallel"
test("a helper's own steps nest under its row, and the line under its name says what it is at, then what it did (run trace)", () => {
  const trace = [call("h", "Task", { description: "Check live portal pages" }),
    call("k1", "WebFetch", { url: "https://portal.example/status" }, { parent: "h" }), done("k1"),
    call("k2", "Grep", { pattern: "outage" }, { parent: "h" }), done("k2"),
    call("m", "Read", { file_path: "notes/status.md" }), done("m")];
  const [work] = turnParts(trace), [helper, main] = work.steps;
  assert.equal(work.steps.length, 2, "the helper's calls are not the main agent's");
  assert.equal(helper.status, "running"); assert.equal(activityLabel(helper), "Checking live portal pages", "the work it was given, never that work was handed on");
  assert.equal(helperLine(helper), "searched files for 'outage' · 2 steps");
  assert.deepEqual(helper.kids.map((s) => s.summary), ["Read portal.example/status", "Searched files for 'outage'"]);
  assert.equal(main.summary, "Read status.md");
  // ...and done, the spinner goes and the row says what it was and how much it did
  const [ended] = turnParts([...trace, done("h")]);
  assert.equal(activityLabel(ended.steps[0]), "Checked live portal pages"); assert.equal(helperLine(ended.steps[0]), "2 steps");
  const [told] = turnParts([...trace, { type: "tool_result", name: "h", detail: { tool_call_id: "h", result: "## Findings\n\n**One page** is down since Friday.\nThe rest load." } }]);
  assert.equal(helperLine(told.steps[0]), "One page is down since Friday. · 2 steps");
});

// the owner, 2026-12-29: "We need a better way of showing what's running, especially things running in parallel". A row of the chat goes by its key in
// the log and its call by the agent's own id: the helper's steps named the second and were looked up by the first, so each stood loose among the
// lead's - in the chat alone, where the rows come from the log (chatlog._item)
const logged = (ref, o = {}) => ({ k: "tool", id: `s:sid1:${ref}`, call: ref, name: "Bash", args: { command: `npm run ${ref}` }, status: "completed", ...o });
test("in the chat a helper's steps stand under it too, whatever its row is called", () => {
  const [work] = turnParts(eventsOf([logged("h", { name: "Agent", args: { description: "Compare the exports" }, status: "in_progress" }), logged("a", { parent: "h" }), logged("b")], true));
  assert.deepEqual(work.steps.map((s) => [s.call, s.kids?.length || 0]), [["h", 1], ["b", 0]]);
});
test("rows that ran side by side are one run, by when each began and ended - the same at work, after it and on replay", () => {
  const rows = (live, ...xs) => calmParts(turnParts(eventsOf(xs, live), { live }), live, true)[0].steps;
  const run = (steps) => beside(steps).map((r) => r && `${r.first ? "first" : r.last ? "last" : "mid"} ${r.done}/${r.n}`);
  const xs = [logged("read", { at: 10, end: 11 }), logged("test", { at: 20, status: "in_progress" }), logged("ci", { at: 20.4, end: 23 }), logged("lint", { at: 21, status: "in_progress" })];
  assert.deepEqual(run(rows(true, ...xs)), [null, "first 1/3", "mid 1/3", "last 1/3"]);
  const over = [xs[0], logged("test", { at: 20, end: 92 }), xs[2], logged("lint", { at: 21, end: 40 }), logged("push", { at: 92.05, end: 94 })];
  assert.deepEqual(run(rows(false, ...over)), [null, "first 3/3", "mid 3/3", "last 3/3", null], "one that began as the last one ended followed it");
  assert.equal(beside(rows(false, ...over))[1].end, 92);
  // ...and a log from before calls kept their end says nothing it does not know
  assert.deepEqual(run(rows(false, logged("a", { at: 1 }), logged("b", { at: 2 }))), [null, null]);
});
test("a command that did not work says what it was for, never that it was done", () => {
  const say = (o) => { const [s] = calmParts(turnParts(eventsOf([logged("x", { status: "failed", outcome: "failed", ...o })], false)), false, true)[0].steps; return [activityLabel(s), stumbled(s)]; };
  assert.deepEqual(say({ args: { command: "gh run view 52212516858 --json status,conclusion" } }), ["Tried to check how a GitHub run is going", false]);
  assert.deepEqual(say({ args: { command: "npm test" } }), ["Ran the project's tests", true], "it did run");
  assert.deepEqual(say({ title: "Build the website", args: { command: "npm run build", description: "Build the website" } }), ["Tried to build the website", false], "the agent's own words too");
});

test("a task's source is its sessions when it is coding or a coding CLI runs on it, else the general agent's conversation", () => {
  assert.equal(chatSource({ Kind: "coding" }, null), "coding");
  assert.equal(chatSource({ Kind: "general" }, { alive: true, mode: "pty" }), "coding");
  assert.equal(chatSource({ Kind: "general" }, { alive: true, mode: "assistant" }), "general");
  assert.equal(chatSource({ Kind: "reply" }, null), "general");
});

test("regression: strict arrival order - a later message draws below a step still running, and steps never reorder", () => {
  const parts = turnParts([words("Running the suite."), call("t", "Bash", { command: "pytest -q" }), words("Quick update: half of it passed.")]);
  assert.deepEqual(parts.map((p) => p.type), ["said", "work", "said"]);
  assert.equal(parts[1].steps[0].status, "running");
  // ...an edit between a call and its result leaves nothing it started spinning
  const cut = turnParts([call("t", "Bash", { command: "pytest -q" }), call("e", "Edit", { file_path: "a.py" }, { file: "a.py", edit: { parts: [{ old: "a", new: "b" }] } }), done("e"), done("t")]);
  assert.deepEqual(cut.map((p) => p.type), ["work", "edit"]); assert.equal(cut[0].steps[0].status, "done");
});

