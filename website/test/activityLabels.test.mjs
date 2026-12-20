import test from "node:test";
import assert from "node:assert/strict";
import { activityLabel, describeCall } from "../src/agentSteps.js";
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
  assert.equal(activityLabel({ summary: "Ran git log --stat", code: "git log --stat" }), "Read commit history");
});

test("describe the work after PowerShell setup, even when the trace ends mid-command", () => {
  const command = "Set-Location review34; $env:TOKEN='secret'; & 'C:/venv/python.exe' -m pytest -q tests/test_backups.py tests/test_restore.py::test_a…";
  const step = { ...describeCall("Bash", { command }), status: "done" };
  assert.equal(activityLabel(step), "Ran tests for backups and restore");
  assert.equal(activityLabel({ ...step, status: "running" }), "Running tests for backups and restore");
  assert.equal(activityLabel({ ...step, status: "held" }), "Run tests for backups and restore");
  assert.equal(step.code, command);
  const check = { ...describeCall("Bash", { command: "Set-Location review34; Get-Content .github/workflows/ci.yml | Select-Object -First 20; rg -n 'private' tests/test_backups.py; rg…" }), status: "done" };
  assert.equal(activityLabel(check), "Read ci.yml · Searched test_backups.py");
  assert.equal(heading(step, check).action, "Ran tests · Read ci.yml · Searched test_backups.py");
  assert.equal(heading({ ...step, status: "error" }, check).action, "Failed · Ran tests for backups and restore");
});

test("short command labels leave arguments in the disclosure", () => {
  const label = command => activityLabel(describeCall("Bash", { command }));
  assert.equal(label("git -C $repo archive -o private.zip HEAD"), "Created a Git archive");
  assert.equal(label("npm run build"), "Ran the project build");
  assert.equal(label('python -c "print(123)"'), "Ran Python");
  assert.equal(label("unrecognized --secret private"), "Ran a command");
});
