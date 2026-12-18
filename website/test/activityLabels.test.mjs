import test from "node:test";
import assert from "node:assert/strict";
import { activityLabel } from "../src/agentSteps.js";
import { activityHeading } from "../src/chatStream.js";

const file = String.raw`C:\Users\Example\Project files\design.md`;
const read = { kind: "read", summary: "Read " + file, status: "done", titled: true };
const heading = (...steps) => activityHeading([{ type: "work", steps }]);

test("one activity, with the full call count, preserves the original for details", () => {
  const search = { kind: "search", summary: "Find C:/Project files **/design.md", status: "done" };
  assert.deepEqual(heading(read, { ...search, n: 2 }), { count: "3 steps", action: "Searched files for “design.md”" });
  assert.equal(activityLabel(read), "Read design.md");
  assert.equal(read.summary, "Read " + file);
  assert.equal(activityLabel({ ...search, summary: "Find C:/My Documents/General *operation-approval*" }), "Searched files for “operation-approval”");
  assert.equal(activityLabel({ ...read, summary: "Read /srv/notes/My notes.md" }), "Read My notes.md");
});

test("live action, failure and refusal are distinguishable from successful steps", () => {
  assert.equal(heading({ ...read, status: "running", doing: read.summary }, read).action, "Reading design.md");
  assert.equal(heading({ ...read, status: "error" }, read).action, "Failed · Read design.md");
  assert.equal(heading({ ...read, status: "refused" }).action, "Not run");
  assert.equal(heading({ ...read, status: "held" }).action, "Awaiting approval · Read design.md");
});

test("keep natural tool titles and URLs, leave raw command arguments behind disclosure", () => {
  const summary = "Show recent commits and branch status";
  assert.equal(activityLabel({ summary, code: summary, titled: true }), summary);
  assert.equal(activityLabel({ summary: "Read https://example.test/a/b" }), "Read https://example.test/a/b");
  assert.equal(activityLabel({ summary: "Ran git log --stat", code: "git log --stat" }), "Ran git log");
});
