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

const label = (command, status) => activityLabel({ ...describeCall("Bash", { command }), ...(status ? { status } : {}) });

test("keep natural tool titles and URLs, leave raw command arguments beside the words", () => {
  const summary = "Show recent commits and branch status";
  assert.equal(activityLabel({ summary, code: summary, titled: true }), summary);
  assert.equal(activityLabel({ summary: "Read https://example.test/a/b" }), "Read https://example.test/a/b");
  assert.equal(activityLabel({ summary: "Ran git log --stat", code: "git log --stat" }), "Read the commit history");
});

test("describe the work after PowerShell setup, even when the trace ends mid-command", () => {
  const command = "Set-Location review34; $env:TOKEN='secret'; & 'C:/venv/python.exe' -m pytest -q tests/test_backups.py tests/test_restore.py::test_a…";
  const step = { ...describeCall("Bash", { command }), status: "done" };
  assert.equal(activityLabel(step), "Ran tests for backups and restore");
  assert.equal(activityLabel({ ...step, status: "running" }), "Running tests for backups and restore");
  assert.equal(activityLabel({ ...step, status: "held" }), "Run tests for backups and restore");
  assert.equal(step.code, command);
  const check = { ...describeCall("Bash", { command: "Set-Location review34; Get-Content .github/workflows/ci.yml | Select-Object -First 20; rg -n 'private' tests/test_backups.py; rg…" }), status: "done" };
  assert.equal(activityLabel(check), "Read ci.yml · Searched test_backups.py for 'private'");
  assert.equal(heading(step, check).action, "Ran tests · Read ci.yml · Searched test_backups.py for 'private'");
  assert.equal(heading({ ...step, status: "error" }, check).action, "Failed · Ran tests for backups and restore");
});

// THE OWNER, 2026-12-26, of "ran git, ran command" at the chat's full detail: "It's just too general. It's not saying what it's doing ... It's got to say
// more than that". Codex gives a command no words of its own, and a chain of any length read "Ran a command"
test("a command says what it did, never only that one ran", () => {
  const says = {
    "git status --short && git diff --stat": "Checked which files changed · Checked the code changes",
    "git log --oneline -10": "Read the last 10 commits",
    "git diff origin/master...HEAD --stat": "Compared the code with origin/master",
    "git show 2390715edd891371f7e86a19858a4a235e083605 --stat": "Read commit 2390715",
    "git show origin/master:ledger/totals.py | head -40": "Read totals.py as of origin/master",
    'git add -A && git commit -m "Fix the monthly totals" && git push origin fix-totals': "Staged every change · Committed 'Fix the monthly totals' · Pushed fix-totals to origin",
    "git commit -m \"$(cat <<'EOF'\nRound every line before the sum\n\nThe total was off by a cent.\nEOF\n)\"": "Committed 'Round every line before the sum'",
    "gh pr view 331": "Read pull request 331",
    "cd website && npm run build": "Built the project",
    "npm run check:types": "Ran the project's check:types script",
    "npx vitest run src/totals.test.ts": "Ran tests for totals",
    "python tools/check_totals.py --month 2026-11": "Ran check_totals.py",
    "python - <<'EOF'\nimport csv\nprint(len(open('sites.csv').readlines()))\nEOF": "Ran a Python script on sites.csv",
    "# Compare last month's totals\npython tools/compare.py nov dec": "Compare last month's totals",
    "sed -n '120,180p' ledger/totals.py": "Read lines 120 to 180 of totals.py",
    'rg -n "round_half|quantize\\(" ledger': "Searched ledger for 'round_half' and 'quantize'",
    "curl -s http://localhost:5173/health": "Checked this computer's own server at /health",
    "curl -X POST http://localhost:8000/api/orders -d '{}'": "Sent data to this computer's own server at /api/orders",
    'sqlite3 app.db "SELECT id FROM invoices"': "Looked up invoices in the database",
    "apply_patch <<'PATCH'\n*** Begin Patch\n*** Update File: ledger/totals.py\nPATCH": "Edited totals.py",
    "mytool deploy staging --token abc": "Ran mytool deploy",
    "cd ledger": "Went to the folder ledger",
  };
  for (const [command, words] of Object.entries(says)) assert.equal(label(command), words, command);
  for (const command of Object.keys(says)) for (const status of ["done", "running", "held", "error"])
    assert.doesNotMatch(label(command, status), /^R[au]n(ning)? (a (short )?command|git|commands?|python|npm)$/i, `${command} (${status})`);
});

test("a completed chain does not prove its conditional action ran", () => {
  for (const [command, words] of [["true || git push", "Ran git push, if needed"], ["true || npm run build", "Ran the project's build, if needed"],
    ["false && npm test || true", "Ran the project's tests, if it got that far"], ["cd . || npm run build", "Ran the project's build, if needed"],
    ["cd missing && npm run build; true", "Ran the project's build, if it got that far"], ["cd missing && npm test; echo done", "Ran the project's tests, if it got that far"]]) {
    const step = { ...describeCall("Bash", { command }), status: "done" };
    assert.equal(activityLabel(step), words);
    assert.equal(heading(step).action, words);
    assert.match(heading({ ...step, status: "held" }).action, /^Awaiting approval · (Run|Push|Build) /);
    assert.equal(heading({ ...step, status: "refused" }).action, "Not run");
    assert.equal(step.code, command);
  }
  assert.equal(label('npm run build -- "a || b"'), "Built the project");
  assert.equal(label("cd repo && pytest test_sample.py"), "Ran tests for sample");
  // ...a push whose answer went through a pipe ended as the pipe did, and one that failed did not push: neither says it did
  assert.equal(label("git push -u origin fix-totals 2>&1 | tail -3"), "Ran git push to origin, fix-totals");
  assert.equal(label("npm test && git push origin fix-totals", "error"), "Ran the project's tests · Ran git push to origin, fix-totals, if it got that far");
  assert.equal(label("git push origin fix-totals", "running"), "Pushing fix-totals to origin");
});

test("help, collection and optional scripts do not claim work ran", () => {
  for (const [command, words] of [
    ["pytest --collect-only test_sample.py", "Listed the tests for sample"], ["python -m pytest --co test_sample.py", "Listed the tests for sample"],
    ["pytest --setup-only test_sample.py", "Checked how the tests set up"], ["pytest --setupplan test_sample.py", "Checked how the tests set up"],
    ["pytest --help", "Read the help for pytest"], ["python -m unittest -h", "Read the help for unittest"],
    ["npm test --help", "Read the help for npm"], ["npm run build -h", "Read the help for npm"],
    ["npm test --version", "Checked the npm version"], ["npm test --version -- -v", "Checked the npm version"], ["npm run lint --versions", "Checked the npm version"],
    ["npm run build --if-present", "Ran npm run build, if the project has it"], ["npm run lint --if-present=true", "Ran npm run lint, if the project has it"],
  ]) {
    const step = { ...describeCall("Bash", { command }), status: "done" };
    assert.equal(activityLabel(step), words, command);
    assert.equal(heading(step).action, words);
    assert.equal(step.code, command);
  }
  assert.equal(label("pytest --setup-show test_sample.py"), "Ran tests for sample");
  assert.equal(label("npm test -- -v"), "Ran the project's tests");
  assert.equal(label("npm test --" + " -v --version --versions".repeat(100)), "Ran the project's tests");
});

test("Git previews and informational calls do not claim changes", () => {
  for (const [command, words] of [
    ["git push --dry-run", "Tried out a push without sending it"], ["git push -n", "Tried out a push without sending it"], ["git push -h", "Read the help for git push"],
    ["git fetch --dry-run", "Checked for new commits without fetching them"], ["git -C sample fetch -h", "Read the help for git fetch"],
    ["git archive --list", "Listed the archive formats"], ["git archive -h", "Read the help for git archive"], ["git diff --help", "Read the help for git diff"],
    ["git clean -n", "Checked for files Git does not track"], ["git commit --dry-run", "Checked what a commit would hold"],
  ]) {
    const [step] = stepsOf(JSON.parse(JSON.stringify([
      { type: "tool_call", name: "Bash", detail: { tool_call_id: "1", args: { command } } },
      { type: "tool_result", name: "1", detail: { tool_call_id: "1", is_error: false, result: "ok" } },
    ])), { keepStart: false });
    assert.equal(activityLabel(step), words, command);
    assert.equal(heading(step).action, words);
    assert.equal(heading({ ...step, status: "refused" }).action, "Not run");
    assert.equal(step.code, command);
  }
});

test("the words leave an option's value, a variable and a key out", () => {
  assert.equal(label("git -C $repo archive -o private.zip HEAD"), "Created an archive of the code");
  assert.equal(label('python -c "print(123)"'), "Ran a short Python script");
  assert.equal(label("unrecognized --secret private"), "Ran unrecognized");
  for (const c of ["mytool login --password hunter2hunter2", "curl -u dana:hunter2 https://vendor.example/a?token=abc123", 'git push https://dana:hunter2@git.example/x.git main', "TOKEN=hunter2 ./deploy.sh", "psql postgres://dana:hunter2@db.example/x -c 'select 1'"])
    assert.doesNotMatch(label(c), /hunter2|abc123/, c);
});
