// LOCKED (tests/contract/LOCK, the owner, 2026-12-06: "all flaws fix like this and then lock"): ONE STEP LINE PER TOOL, FROM ITS OUTCOME.
// A step's line is chosen in one place (agentSteps.stepsOf, by the tool's own summary and what it answered) and every surface says that line:
// its row, the fold's one line over many rows, a stored step and a live trace alike. The tools judge, 2026-12-06: three mailbox reads folded
// to "searched your mail" while one read "Read your mailbox" (F10); "Looked at your calendar" over "Not done: no calendar is connected, so
// nothing was read" (F9). And a view shown mid-turn stands at its step, once, before the card raised after it (F8). Invented people.
import assert from "node:assert/strict";
import test from "node:test";

import { stepsOf } from "../src/agentSteps.js";
import { eventsOf, foldLine, turnParts, withCards, runsOf } from "../src/chatStream.js";
import { MARK } from "../src/viewSpec.js";
import marks from "../../taskuary/nextstep.json" with { type: "json" };

const call = (id, name, args = {}) => ({ type: "tool_call", name, detail: { tool_call_id: id, args } });
const done = (id, result = "", is_error = false) => ({ type: "tool_result", name: id, detail: { tool_call_id: id, result, is_error } });
const said = (t) => ({ type: "progress", name: "text", detail: t });
const lower = (t) => t.replace(/^[A-Z](?![A-Z])/, (c) => c.toLowerCase());
// ...Taskuary's own read tools, each as the agent calls it - by Claude's name and by the plain one an API road uses
const TOOLS = [["read_mailbox", { who: "Erin Blake" }], ["search_messages", { words: "invoice" }], ["calendar", {}], ["my_task", {}],
  ["person", { name: "Gail Moreno" }], ["search_tasks", { words: "Payworth" }], ["read_message", {}], ["owner_memory", {}], ["list_systems", {}]];
const NAMES = (t) => [`mcp__taskuary__${t}`, t];

test("each tool's step says one line - its own - however many times it was called, and whatever came between", () => {
  for (const [t, args] of TOOLS) for (const name of NAMES(t)) {
    const one = turnParts([call("a", name, args), done("a", "[]")]), [row] = one[0].steps;
    assert.ok(row.summary && !/mcp__|_/.test(row.summary), `${name}: its row is plain words`);
    assert.equal(foldLine(one), `1 step - ${lower(row.summary)}`, `${name}: the fold says its row`);
    // ...three calls cut apart by its words are three rows; the fold says the same line once, counted
    const three = turnParts([call("a", name, args), done("a", "[]"), said("Next one."), call("b", name, args), done("b", "[]"), said("And again."),
      call("c", name, args), done("c", "[]")]);
    const rows = three.filter((p) => p.type === "work").flatMap((p) => p.steps);
    assert.deepEqual([...new Set(rows.map((r) => r.summary))], [row.summary], `${name}: every row of it reads the line one call reads`);
    assert.equal(foldLine(three), `3 steps - ${lower(row.summary)}`, `${name}: the fold over three says that line, never a word of its kind`);
  }
});

const NOT = `${marks.not_done}no calendar is connected, so nothing was read\n${marks.next_step}go on without his busy times`;
const JSON_NOT = JSON.stringify({ not_done: "no calendar is connected, so nothing was read", next: "go on without his busy times" });
test("a step that answered it did nothing reads what it said, never the act it would have been - on every tool, every road", () => {
  for (const [t, args] of TOOLS) for (const name of NAMES(t)) {
    const was = stepsOf([call("a", name, args), done("a", "[]")])[0].summary;
    for (const out of [NOT, JSON_NOT]) {
      // ...a live trace, and the same step as the chat stores it (chatlog), read back
      const live = turnParts([call("a", name, args), done("a", out)]);
      const kept = turnParts(eventsOf([{ id: "s:a", k: "tool", name, args, status: "completed", output: out }], false));
      for (const parts of [live, kept]) {
        const [row] = parts[0].steps;
        assert.notEqual(row.status, "done", `${name}: a not-done answer is never drawn done`);
        assert.equal(row.summary, "No calendar is connected, so nothing was read", `${name}: its line is its outcome`);
        assert.ok(!foldLine(parts).includes(lower(was)), `${name}: the fold never says "${was}"`);
      }
      // ...and one that did nothing never folds into one that did: each says its own outcome
      const two = turnParts([call("a", name, args), done("a", "[]"), call("b", name, args), done("b", out)]);
      assert.deepEqual(two[0].steps.map((s) => s.status), ["done", "notdone"], `${name}: the two outcomes stay two rows`);
    }
    // ...what it did, with what it did not beside it, did something: drawn as done
    const part = stepsOf([call("a", name, args), done("a", `${marks.done}read 3 mails\n${marks.not_done}one was too large`)])[0];
    assert.equal(part.status, "done", `${name}: a "Done:" answer is done`);
  }
  // ...a program's own text is never read as Taskuary's answer
  assert.equal(stepsOf([call("x", "Bash", { command: "cat notes.txt" }), done("x", NOT)])[0].status, "done");
});

test("a view shown mid-turn stands at its step, once, before the card raised after it", () => {
  const view = { title: "Payworth runs", root: "t", elements: { t: { type: "table", props: { columns: ["Run", "Total"], rows: [["Nov", "$8,060"]] } } } };
  // ...Taskuary files its own step for the view (chatlog.shown); the agent's own call answers only what the view holds (agenttools show)
  const own = { id: "s:view", k: "tool", name: "show", status: "completed", output: `Shown in the owner's chat. ${MARK}${JSON.stringify(view)}` };
  const cli = { id: "s:call", k: "tool", name: "mcp__taskuary__show", args: view, status: "completed", output: "Shown in the owner's chat: a table of 1 row." };
  const ask = { id: "s:ask", k: "tool", name: "mcp__taskuary__propose", args: { kind: "reply", text: "Hi Erin" }, status: "completed", output: "" };
  const card = { id: "r:7", review: 7, status: "pending", after: "s:ask" };
  for (const order of [[own, cli], [cli, own]]) {
    const steps = [{ id: "s:m1", k: "said", text: "Here are the runs." }, ...order, { id: "s:m2", k: "said", text: "And the reply to Erin." }, ask];
    for (const running of [true, false]) {
      const parts = turnParts(eventsOf(withCards(steps, [card]), running), { live: running });
      const at = (t) => parts.findIndex((p) => p.type === t);
      assert.equal(parts.filter((p) => p.type === "view").length, 1, "the view is drawn once");
      assert.ok(at("view") > 0 && at("view") < parts.findIndex((p) => p.type === "said" && p.text === "And the reply to Erin."), "at its step, in the order of the turn");
      assert.ok(at("view") < at("card"), "above the card raised after it");
      assert.equal(runsOf(parts).at(-1).parts[0].type, "card", "nothing of the agent's after the card");
    }
  }
});
