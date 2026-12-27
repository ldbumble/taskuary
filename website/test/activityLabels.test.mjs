import test from "node:test";
import assert from "node:assert/strict";
import { activityLabel, describeCall, stepsOf } from "../src/agentSteps.js";
import { activityHeading } from "../src/chatStream.js";

const file = String.raw`C:\Users\Example\Project files\design.md`;
const read = { kind: "read", summary: "Read " + file, status: "done", titled: true };
const heading = (...steps) => activityHeading([{ type: "work", steps }]);

test("a successful write to a namesake leaves the original failure visible", () => {
  const replay = folder => stepsOf(["one", folder].flatMap((dir, i) => [
    { type: "tool_call", name: "Write", detail: { tool_call_id: String(i), args: { file_path: `/${dir}/a.md`, content: "x" } } },
    { type: "tool_result", name: String(i), detail: { tool_call_id: String(i), is_error: !i, result: i ? "ok" : "access denied" } },
  ]), { keepStart: false });
  assert.match(heading(...replay("two")).action, /^Failed/);
  assert.match(heading(...replay("one")).action, /^Retried successfully/);
});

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

test("a completed chain does not prove its conditional action ran", () => {
  for (const command of ["true || git push", "true || npm run build", "false && npm test || true",
    "cd . || npm run build", "Set-Location . || npm test",
    "cd missing && npm run build; true", "cd missing && npm test; echo done"]) {
    const step = { ...describeCall("Bash", { command }), status: "done" };
    assert.equal(activityLabel(step), "Ran a command");
    assert.equal(heading(step).action, "Ran a command");
    assert.equal(heading({ ...step, status: "held" }).action, "Awaiting approval · Run a command");
    assert.equal(heading({ ...step, status: "refused" }).action, "Not run");
    assert.equal(step.code, command);
  }
  assert.equal(activityLabel(describeCall("Bash", { command: 'npm run build -- "a || b"' })), "Ran the project build");
  assert.equal(activityLabel(describeCall("Bash", { command: "cd repo && pytest test_sample.py" })), "Ran tests for sample");
});

test("help, collection and optional scripts do not claim work ran", () => {
  for (const [command, runner] of [
    ["pytest --collect-only test_sample.py", "pytest"],
    ["python -m pytest --co test_sample.py", "pytest"],
    ["pytest --setup-only test_sample.py", "pytest"],
    ["python -m pytest --setuponly test_sample.py", "pytest"],
    ["pytest --setupplan test_sample.py", "pytest"],
    ["pytest --help", "pytest"],
    ["npm test --help", "npm"],
    ["npm run build -h", "npm"],
    ["npm run lint --help", "npm"],
    ["npm test --version", "npm"],
    ["npm test --version -- -v", "npm"],
    ["npm run build -v", "npm"],
    ["npm run lint --versions", "npm"],
    ["npm run build --if-present", "npm"],
    ["npm run lint --if-present=true", "npm"],
    ["python -m unittest -h", "unittest"],
  ]) {
    const step = { ...describeCall("Bash", { command }), status: "done" };
    assert.equal(activityLabel(step), "Ran " + runner);
    assert.equal(heading(step).action, "Ran " + runner);
    assert.equal(heading({ ...step, status: "held" }).action, "Awaiting approval · Run " + runner);
    assert.equal(step.code, command);
  }
  assert.equal(activityLabel(describeCall("Bash", { command: "pytest test_sample.py" })), "Ran tests for sample");
  assert.equal(activityLabel(describeCall("Bash", { command: "pytest --setup-show test_sample.py" })), "Ran tests for sample");
  assert.equal(activityLabel(describeCall("Bash", { command: "npm test -- -v" })), "Ran project tests");
  const forwarded = "npm test --" + " -v --version --versions".repeat(100);
  assert.equal(activityLabel(describeCall("Bash", { command: forwarded })), "Ran project tests");
});

test("Git previews and informational calls do not claim changes", () => {
  for (const [command, operation] of [
    ["git push --dry-run", "push"], ["git push -n", "push"], ["git push -h", "push"], ["git push", "push"],
    ["git fetch --dry-run", "fetch"], ["git -C sample fetch -h", "fetch"], ["git fetch", "fetch"],
    ["git archive --list", "archive"], ["git -C sample archive -l", "archive"], ["git archive -h", "archive"],
    ["git diff --help", "diff"], ["git -C sample status --help", "status"],
  ]) {
    const [step] = stepsOf(JSON.parse(JSON.stringify([
      { type: "tool_call", name: "Bash", detail: { tool_call_id: "1", args: { command } } },
      { type: "tool_result", name: "1", detail: { tool_call_id: "1", is_error: false, result: "ok" } },
    ])), { keepStart: false });
    assert.equal(activityLabel(step), `Ran git ${operation}`);
    assert.equal(heading(step).action, `Ran git ${operation}`);
    assert.equal(heading({ ...step, status: "held" }).action, `Awaiting approval · Run git ${operation}`);
    assert.equal(heading({ ...step, status: "refused" }).action, "Not run");
    assert.equal(step.code, command);
  }
});

test("short command labels leave arguments in the disclosure", () => {
  const label = command => activityLabel(describeCall("Bash", { command }));
  assert.equal(label("git -C $repo archive -o private.zip HEAD"), "Created a Git archive");
  assert.equal(label("npm run build"), "Ran the project build");
  assert.equal(label('python -c "print(123)"'), "Ran Python");
  assert.equal(label("unrecognized --secret private"), "Ran a command");
});
