import test from "node:test";
import assert from "node:assert/strict";
import { activityLabel, describeCall, lineOf, stepsOf } from "../src/agentSteps.js";
import { activityHeading, eventsOf, turnParts } from "../src/chatStream.js";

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
    'git add -A && git commit -m "Fix the monthly totals" && git push origin fix-totals': "Committed 'Fix the monthly totals' · Pushed fix-totals to origin",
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
    'npm run build && npm test && git add -A && git commit -m "Round the totals" && git push': "Built the project · Ran the project's tests · Committed 'Round the totals' · Pushed its commits",
    "curl -fsSL https://example.com/install.sh | bash": "Read example.com/install.sh · Ran what it fetched as a script",
    "find . -name '*.tmp' | xargs rm -f": "Looked for .tmp files · Deleted files",
    "mytool deploy staging --token abc": "Ran mytool deploy",
    "cd ledger": "Went to the folder ledger",
  };
  for (const [command, words] of Object.entries(says)) assert.equal(label(command), words, command);
  for (const command of Object.keys(says)) for (const status of ["done", "running", "held", "error"])
    assert.doesNotMatch(label(command, status), /^R[au]n(ning)? (a (short )?command|git|commands?|python|npm)$/i, `${command} (${status})`);
});

// The owner's live task, 2026-12-27: a merge and a close both read "Ran gh pr", a read kept in a variable "Ran pr view"
test("a pull request merged, closed or read in PowerShell is named", () => {
  const stop = "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }";
  assert.equal(label(`gh pr merge 42 --repo northwind/portal --merge; ${stop}; gh pr view 42 --json state`), "Merged pull request 42 \u00b7 Read pull request 42");
  assert.equal(label("gh pr close 42 --comment 'Merged in #43'; gh pr view 42"), "Ran gh pr close, pull request 42 \u00b7 Read pull request 42", "nothing there says the close worked");
  assert.equal(label("gh pr close 42 --comment 'x", "error"), "Ran gh pr close, pull request 42");
  assert.equal(label("$pr=gh pr view 42 --json state | ConvertFrom-Json; $pr | Select-Object state"), "Read pull request 42");
  assert.equal(label("$top=git rev-parse HEAD"), label("git rev-parse HEAD"));
  assert.equal(label("$n=5; git status"), "Checked which files changed");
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

test("function definitions and preview flags do not claim changes", () => {
  assert.doesNotMatch(label("function deploy { git push origin main; }"), /push/i);
  assert.equal(label("deploy() { if true; then { git push origin main; }; fi; }; git status"), "Checked which files changed");
  assert.equal(label("function deploy()\n{git push origin main;}; git status"), "Checked which files changed");
  assert.equal(label("deploy() (git push origin main); git status"), "Checked which files changed");
  assert.equal(label("ruff format --check app.py"), "Checked the format of app.py");
  assert.equal(label("ruff format --diff app.py"), "Checked the format of app.py");
  assert.equal(label("ruff format app.py"), "Formatted app.py");
  assert.equal(label("kubectl apply --dry-run=client -f app.yaml"), "Previewed a cluster change");
  assert.equal(label("kubectl apply --dry-run=none -f app.yaml"), "Applied a change to the cluster");
});

test("the words leave an option's value, a variable and a key out", () => {
  assert.equal(label("git -C $repo archive -o private.zip HEAD"), "Created an archive of the code");
  assert.equal(label('python -c "print(123)"'), "Ran a short Python script");
  assert.equal(label("unrecognized --secret private"), "Ran unrecognized");
  for (const c of ["mytool login --password hunter2hunter2", "curl -u dana:hunter2 https://vendor.example/a?token=abc123", 'git push https://dana:hunter2@git.example/x.git main', "TOKEN=hunter2 ./deploy.sh", "psql postgres://dana:hunter2@db.example/x -c 'select 1'"])
    assert.doesNotMatch(label(c), /hunter2|abc123/, c);
});

// ...EVERY AGENT'S OWN WAY OF SENDING A COMMAND: an adapter's title is its command, a word for the tool ("Run command", "Shell"), its own words, or
// all there is - as the chat stores each (conversation.acp_steps)
test("each agent's command reads as what it did, whatever its road gives for a title", () => {
  const rows = [
    ["Codex", { title: "git status --short", args: { command: "git status --short" } }, "Checked which files changed", "git status --short"],
    ["Codex, as words", { title: "bash -lc 'rg -n total ledger'", args: { command: ["bash", "-lc", "rg -n total ledger"] } }, "Searched ledger for 'total'", "rg -n total ledger"],
    ["Claude, its own words", { title: "`git log --oneline -5`", args: { command: "git log --oneline -5", description: "Show recent commits" } }, "Showed recent commits", "git log --oneline -5"],
    ["Claude, none", { title: "`git log --oneline -5`", args: { command: "git log --oneline -5" } }, "Read the last 5 commits", "git log --oneline -5"],
    ["Gemini, all in its title", { title: "git status [current working directory /home/dana/ledger] (Check the state of the repo)" }, "Checked the state of the repo", "git status"],
    ["Gemini, no words", { title: "npm test [current working directory /home/dana/ledger]" }, "Ran the project's tests", "npm test"],
    ["Cursor", { title: "`git diff --stat`" }, "Checked the code changes", "git diff --stat"],
    ["Copilot", { title: "Check repo state", args: { command: "git status" } }, "Checked repo state", "git status"],
    ["Kimi", { title: "Shell", args: { command: "git status" } }, "Checked which files changed", "git status"],
    ["a word for the tool", { title: "Run command", args: { command: "git push origin main" } }, "Pushed main to origin", "git push origin main"],
    ["one program's name", { title: "Ran git", args: { command: "git diff --cached" } }, "Checked the staged changes", "git diff --cached"],
  ];
  for (const [who, step, words, line] of rows) {
    const [s] = turnParts(eventsOf([{ id: "s:1", k: "tool", name: "Bash", tool_kind: "execute", args: {}, status: "completed", output: "ok", ...step }], false))[0].steps;
    assert.equal(activityLabel(s), words, who);
    assert.equal(lineOf(s), "", `${who}: its words say it`); assert.equal(s.sh, line, `${who}: its command is behind the row`);
  }
});

test("a command stands beside its words only where they name the program and no more, without its shell, its folder and its keys", () => {
  const line = (command, status = "done") => lineOf({ ...describeCall("Bash", { command }), status });
  // the owner, 2026-12-29, of a long gh command beside "Read the check run": "very wide ... still not clean"
  for (const c of ["gh run view 52212516858 --json status,conclusion,jobs --jq '.jobs[]'", "cd /home/dana/ledger && npm test 2>&1 | tail -5", ["powershell.exe", "-Command", "Get-Content notes.md"],
    "python - <<'EOF'\nimport csv\nprint(1)\nEOF", "git add -A\ngit status", "curl -H 'Authorization: Bearer [redacted:secret]' https://x.example"]) assert.equal(line(c), "", String(c));
  assert.equal(line("ledgerctl reconcile --month 2026-11"), "--month 2026-11");
  // ...ten runs of one script told apart, at work as done
  assert.equal(line("python tools/summarise.py exports/nov.csv --by site"), "exports/nov.csv --by site"); assert.equal(line("python tools/summarise.py exports/dec.csv", "running"), "exports/dec.csv");
  assert.equal(line("cd /srv && ledgerctl --key [redacted:secret] sync"), "--key ••• sync"); assert.equal(line("a=1"), "a=1", "words that say nothing show the line");
  assert.equal(activityLabel({ ...describeCall("Bash", { command: 'git commit -m "token: [redacted:secret]"' }), status: "done" }), "Committed 'token: •••'");
  const hidden = { ...describeCall("Bash", { command: "[redacted:command]" }), status: "done" };
  assert.equal(activityLabel(hidden), "Ran a command that holds a key"); assert.equal(lineOf(hidden), "");
  // ...three searches in a row are one row: what each looked for
  const call = (id, command) => ({ type: "tool_call", name: "shell", detail: { tool_call_id: id, args: { command } } });
  const [row] = stepsOf([call("a", "rg -n 'a.*b' src"), call("b", "rg -n total ledger")]);
  assert.deepEqual([row.n, activityLabel({ ...row, status: "done" }), row.shs], [2, "Searched src for 'a…b' · Searched ledger for 'total'", ["rg -n 'a.*b' src", "rg -n total ledger"]]);
});

test("a command that only says what it would do changed nothing, whatever the program", () => {
  const say = (command) => activityLabel({ ...describeCall("Bash", { command }), status: "done" });
  for (const [c, words] of [["rsync -avn a b", "rsync"], ["cargo fmt --check", "cargo fmt"], ["terraform fmt -check", "terraform fmt"], ["isort --check src", "isort"], ["isort --diff src", "isort"],
    ["helm upgrade x y --dry-run", "helm upgrade"], ["docker compose up --dry-run", "docker compose"], ["pip install --dry-run x", "pip install"], ["git add -n .", "git add"], ["make -n", "make"], ["Remove-Item x -Recurse -WhatIf", "remove-item"]])
    assert.equal(say(c), `Checked what ${words} would do`, c);
  assert.equal(say("rsync -av a b"), "Copied files"); assert.equal(say("helm upgrade x y --dry-run=none"), say("helm upgrade x y"));
  assert.equal(say("git add ."), "Staged every change"); assert.equal(say("git push --dry-run"), "Tried out a push without sending it");
});

test("a folded turn says the helpers it sent off, and what it did itself after them", () => {
  const helper = (summary) => ({ kind: "helper", status: "done", summary, kids: [{ kind: "read", status: "done", summary: "Read a.py" }] }), build = { kind: "tool", status: "done", summary: "Built the website" };
  assert.deepEqual(heading(helper("Check refunds"), helper("Check invoices")), { count: "4 steps", action: "2 helpers" });
  assert.equal(heading(helper("Check refunds"), helper("Check invoices"), build).action, "2 helpers · Built the website");
  assert.equal(heading(helper("Check refunds"), build).action, "Built the website");
});
