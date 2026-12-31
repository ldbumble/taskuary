// ONE STEP MODEL, WHATEVER THE BACKEND (the owner, 2026-10-21: "make the output on the general agent canvas more readable, not some
// greps and gets"). The traces are the ones tests/test_agent_steps_backends.py makes from each backend's recorded stream - one invented
// research turn - so what is asserted here is what that backend's real parser hands the canvas.
import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import { describeCall, isWork, stepsOf } from "../src/agentSteps.js";

test("read_message waits for the actual channel, including in the saved CLI trace", () => {
  const name = "mcp__taskuary__read_message";
  assert.equal(describeCall(name, { id: 3 }).summary, "Read a message");
  for (const [channel, expected] of [["whatsapp", "Read a WhatsApp message"], ["email", "Read an email"], ["other", "Read a message"]]) {
    const trace = [{ type: "tool_call", name, detail: { tool_call_id: "c", args: { id: 3 } } },
      { type: "tool_result", name: "c", detail: { tool_call_id: "c", result: 'Done: ' + JSON.stringify({ channel }) } }];
    assert.equal(stepsOf(trace, { keepStart: false })[0].summary, expected);
  }
});
import { eventsOf } from "../src/chatStream.js";

test("a heredoc written into a file reads as that file written, never 'Read <<EOF, and N more' (stress test 2026-11-02)", () => {
  const said = (command) => describeCall("Bash", { command }).summary;
  assert.equal(said(`cat > /work/outputs/TQ-0001/desk.svg <<'EOF'\n<svg width="10" a='b'></svg>\nEOF`), "Wrote desk.svg");
  assert.equal(said("mkdir -p out && cat <<EOF > out/notes.md\nhi\nEOF"), "Wrote notes.md");
  assert.equal(said("cat notes.md"), "Read notes.md");
  assert.doesNotMatch(said("cat notes.md > /dev/null"), /^Wrote/);
});

test("a folder the shell fills in ($d) is never shown as its name: the agent's own words for the step are (stress test 2026-11-03)", () => {
  const command = "$d=Join-Path $env:USERPROFILE 'Downloads'; $d; Get-ChildItem $d -Filter 'notes*' | Select Name; Get-ChildItem . -Recurse -Filter 'notes*'";
  assert.equal(describeCall("PowerShell", { command, description: "Locate the zip in Downloads" }).summary, "Located the zip in Downloads");
  assert.equal(describeCall("PowerShell", { command }).summary, "Looked for files named like 'notes'");
  assert.equal(describeCall("PowerShell", { command: "Get-ChildItem $d | Select Name" }).summary, "Listed the files");
  assert.equal(describeCall("Bash", { command: 'cat "$f"' }).summary, "Read a file");
  assert.equal(describeCall("Bash", { command: "type %TEMP%\\notes.txt" }).summary, "Read a file");
  assert.equal(describeCall("Bash", { command: "ls ~/Downloads" }).summary, "Listed the files in Downloads");
  // ...and a pattern it looked for is not a folder it listed
  const find = 'Get-ChildItem -Recurse -Filter "notes-missing*" -Path "$env:USERPROFILE\\Downloads" -ErrorAction SilentlyContinue | Select FullName';
  assert.equal(describeCall("PowerShell", { command: find, description: "Search for the named zip elsewhere" }).summary, "Searched for the named zip elsewhere");
  assert.equal(describeCall("PowerShell", { command: find }).summary, "Looked for files named like 'notes-missing'");
  assert.equal(describeCall("Bash", { command: "ls ~/Downloads/*.zip" }).summary, "Looked for .zip files");
  // ...nor a file it looked at a folder it listed
  assert.equal(describeCall("Bash", { command: "ls -la ~/Downloads/notes.zip 2>&1" }).summary, "Looked at notes.zip");
  assert.equal(describeCall("Bash", { command: "ls -la ~/Downloads/notes.zip", description: "Locate the zip in Downloads" }).summary, "Located the zip in Downloads");
});

test("browser looks the agent described in its own words never read as 'Read 2 pages ()' (the browser-agent walk, 2026-11-03)", () => {
  const call = (id, description) => ({ type: "tool_call", name: "Bash", detail: { tool_call_id: id, args: { command: "agent-browser snapshot -i", description } } });
  const said = stepsOf([call("b1", "Look at the sign-in page"), call("b2", "Check the page again")], { keepStart: false }).filter(isWork).map((s) => s.summary);
  assert.ok(said.length && said.every((s) => !/\(\s*\)/.test(s)), JSON.stringify(said));
});

const DIR = new URL("../../tests/fixtures/agent_steps/", import.meta.url);
const trace = (b) => JSON.parse(fs.readFileSync(new URL(`${b}.trace.json`, DIR), "utf8"));
const ANSWER = "The budget review is waiting on Gail Moreno's sign-off: TQ-1142 holds the thread, and the status board reads approvedTotal "
  + "before the review closes, so it shows last month's figure until then.";
const SAY = "I'll find the budget review thread first, then check the status board code.";
const CLIS = ["claude", "codex", "opencode", "gemini_acp", "claude_acp", "codex_acp"];
const APIS = ["openai_responses", "anthropic_api"];
const WORK = [
  "Searched your mail for 'budget review' (3 results)",
  "Opened TQ-1142",
  "Read StatusBoard.js and BudgetTable.js",
  "Searched src for 'approvedTotal'",
  "Searched the web for 'northwind budget review policy'",
  "Read docs.northwind.example/budget/review",
];
const work = (b) => stepsOf(trace(b), { answer: ANSWER, keepStart: false }).filter(isWork);
// what the canvas shows with every row closed: the summaries, and the agent's own words
const mainView = (steps) => steps.map((s) => s.summary).join("\n");

test("every CLI's recorded turn renders to the same plain steps", () => {
  for (const b of CLIS) assert.deepEqual(work(b).map((s) => s.summary), WORK, b);
  for (const b of CLIS) assert.ok(work(b).every((s) => s.status === "done"), b);
});

test("an API connector's own web searches read exactly like a CLI's", () => {
  for (const b of APIS) assert.deepEqual(work(b).map((s) => s.summary), WORK.slice(4), b);
});

// ...WHERE IT SAID THEM (the owner, 2026-11-23: words stay where they were said): the answer it streamed is its last row, and the filed answer's
// repeat of it is the server's to leave out (chatlog.read `tail`, tests/test_chatlog.py) - never taken out of the stream here
test("the agent's prose comes through as its own words, once each, in the order it said them", () => {
  const claude = stepsOf(trace("claude"), { keepStart: false });
  assert.deepEqual(claude.filter((s) => s.kind === "said").map((s) => s.summary), [SAY, ANSWER]);
  assert.equal(claude[0].kind, "said");                                   // in the order it happened: it said, then it worked
  assert.equal(claude.at(-1).summary, ANSWER, "its answer last, where it said it");
});

test("no raw script, token header, env name, JSON dump or key list reaches the main view", () => {
  for (const b of [...CLIS, ...APIS]) {
    const shown = mainView(stepsOf(trace(b), { answer: ANSWER }));
    for (const raw of ["X-Taskuary-Token", "TASKUARY_TOKEN", "TASKUARY_URL", "python -X", "json.load", "curl", "bash -lc", "sed -n",
      "'task', 'comments'", "{\"data\"", "C:\\Users", "/home/alex", "session started", "→ ", "claude-opus-5", "$"]) {
      assert.ok(!shown.includes(raw), `${b} shows ${raw}:\n${shown}`);
    }
  }
});

test("...and the raw call stays one disclosure away, for debugging", () => {
  const [mail] = work("claude");
  assert.match(mail.detail, /^\$ cd \/c\/Users\/alex\/\.taskuary\/scratch && H=/);
  assert.match(mail.detail, /→ \{"data"/);
});

test("no step is drawn twice: a structured backend's echo lines are not a second copy", () => {
  for (const b of CLIS) {
    const steps = stepsOf(trace(b), { keepStart: false });
    const seen = steps.map((s) => s.summary);
    assert.equal(new Set(seen).size, seen.length, `${b}: ${seen.join(" | ")}`);
    // ...and one line of its own words before the work, on every road: ACP traced none until its chunks were joined (2026-11-06)
    assert.equal(steps.filter(isWork).length, WORK.length, `${b}: ${seen.join(" | ")}`);
    assert.equal(steps[0].summary, SAY, `${b}: ${seen.join(" | ")}`);
  }
  // the echo lines are really there in the claude trace - they used to land in "Agent progress"
  assert.ok(trace("claude").some((e) => e.type === "live" && String(e.detail).startsWith("→ Bash:")));
});

test("a CLI that streams only lines is read off its lines, as one block of prose", () => {
  const steps = stepsOf([{ type: "live", name: "muse", detail: "Looking at the thread." }, { type: "live", name: "muse", detail: "It needs a sign-off." }]);
  assert.deepEqual(steps.map((s) => [s.kind, s.summary]), [["said", "Looking at the thread.\nIt needs a sign-off."]]);
});

test("summaries come from the call's own arguments", () => {
  assert.equal(describeCall("Bash", { command: "git status" }).summary, "Ran git status");
  assert.equal(describeCall("Bash", { command: "ls -la", description: "List the scratch folder" }).summary, "Listed the files here");
  assert.equal(describeCall("Bash", { command: "./build.sh --fast", description: "Build the report" }).summary, "Built the report");
  assert.equal(describeCall("Glob", { pattern: "**/*.js" }).summary, "Looked for .js files");
  assert.equal(describeCall("Edit", { file_path: "/srv/northwind/ledger/app.py" }).summary, "Edited app.py");
  assert.equal(describeCall("file change", { changes: [{ path: "a.py" }, { path: "b.py" }] }).summary, "Edited a.py and b.py");
  assert.equal(describeCall("TodoWrite", { todos: [{}, {}, {}] }).summary, "Updated its plan (3 steps)");
  assert.equal(describeCall("mcp__github__search_issues", { query: "budget" }).summary, "Searched issues in GitHub for 'budget'");
  assert.equal(describeCall("shell", { command: 'curl -s -X POST "$TASKUARY_URL/api/tools/run" -d \'{"type": "mssql"}\'' }).summary,
    "Looked up data in Microsoft SQL Server");
  assert.equal(describeCall("sync_messages", { new: 2 }).summary, "Found 2 new messages on the thread");
  assert.doesNotMatch(describeCall("sync_messages", {}).summary, /mail/, "not every task came by mail");
});

test("a failed or still-running call says so on its row", () => {
  const steps = stepsOf([
    { type: "tool_call", name: "Read", detail: { tool_call_id: "a", args: { file_path: "/x/notes.md" } } },
    { type: "tool_result", name: "a", detail: { result: "no such file", is_error: true } },
    { type: "tool_call", name: "WebSearch", detail: { tool_call_id: "b", args: { query: "northwind" } } },
  ]);
  assert.deepEqual(steps.map((s) => s.status), ["error", "running"]);
});

// A REFUSED CALL KEEPS ITS ROW, QUIETLY (locked rule 10; the design judge, 2026-12-07: a refused `propose` was taken out of the rows after it was
// drawn, and the card under it moved up): "not run", in the present - never "could not ...", never the act as done (the hold probe, 2026-12-01;
// walk 3, 2026-12-03). The refusal's words and its fix are the agent's, whichever tool and whichever way it came back
test("a call of Taskuary's own it refused keeps its row as not run, never as done; what was done reads done", () => {
  const call = (id, name, args) => ({ type: "tool_call", name, detail: { tool_call_id: id, args } });
  const steps = stepsOf([
    call("a", "mcp__taskuary__propose", { kind: "system", type: "run_tool" }),
    { type: "tool_result", name: "a", detail: { result: JSON.stringify({ ok: false, not_done: "run_tool needs type" }), is_error: false } },
    call("b", "mcp__taskuary__ask_owner", { question: "" }), { type: "error", name: "mcp__taskuary__ask_owner", error: "a question needs words" },
    call("c", "mcp__taskuary__propose", { kind: "system", type: "sql" }),
    { type: "tool_result", name: "c", detail: { result: JSON.stringify({ ok: true, review: 7 }) } },
    call("d", "mcp__taskuary__show", { title: "Payworth payroll schedule", root: "t", elements: { t: { type: "table" } } }),
    { type: "tool_result", name: "d", detail: { result: "elements.t.props.rows must be a list", is_error: true } },
    call("e", "mcp__taskuary__keep_card", { review: 7 }), { type: "tool_result", name: "e", detail: { result: JSON.stringify({ ok: false, why: "no such card" }) } },
  ]);
  assert.deepEqual(steps.map((s) => [s.summary, s.status]), [["Asking for your yes", "refused"], ["Asking you a question", "refused"], ["Asked for your yes", "done"],
    ["Showing you 'Payworth payroll schedule'", "refused"], ["Bringing back a card as it was", "refused"]]);
});

// A RETRY THAT WORKED IS NO FAILURE (the stress test, 2026-11-02): the agent's own retried steps wore red "failed" though it recovered
test("a failed step the agent retried with success reads as recovered; one never retried stays failed", () => {
  const call = (id, name, args) => ({ type: "tool_call", name, detail: { tool_call_id: id, args } });
  const res = (id, bad) => ({ type: "tool_result", name: id, detail: { result: bad ? "exit 1" : "ok", is_error: bad } });
  const steps = stepsOf([
    call("a", "Bash", { command: "npm test" }), res("a", true),
    call("b", "Read", { file_path: "/x/notes.md" }), res("b", false),
    call("c", "Bash", { command: "npm test" }), res("c", false),
    call("d", "Bash", { command: "git push" }), res("d", true),
  ]);
  assert.deepEqual(steps.map((s) => [s.summary, s.status]), [["Ran npm test", "recovered"], ["Read notes.md", "done"], ["Ran npm test", "done"], ["Ran git push", "error"]]);
  // ...and back to back, folded into one row: the row is the retry that worked
  const twice = stepsOf([call("a", "Bash", { command: "npm test" }), res("a", true), call("b", "Bash", { command: "npm test" }), res("b", false)]);
  assert.deepEqual(twice.map((s) => s.status), ["recovered"]);
  // ...but the last try failing is a failure, whatever came before
  const last = stepsOf([call("a", "Bash", { command: "npm test" }), res("a", false), call("b", "Bash", { command: "npm test" }), res("b", true)]);
  assert.deepEqual(last.map((s) => s.status), ["error"]);
  // Both scripts have the same two-line label, but only the second succeeded.
  const first = call("a", "Bash", { command: "echo a\necho b" });
  const second = call("b", "Bash", { command: "echo a\necho c" });
  const distinct = [first, res("a", true), second, res("b", false)];
  assert.deepEqual(stepsOf(distinct).map(s => s.status), ["error", "done"]);
  const retries = [first, res("a", true), second, res("b", true),
    call("c", "Bash", first.detail.args), res("c", false),
    call("d", "Bash", second.detail.args), res("d", true)];
  assert.deepEqual(stepsOf(retries).map(s => s.status), ["recovered", "error", "done", "error"]);
  // Page labels omit the query. Only a successful retry of the original page clears its failure.
  const page = (id, n) => call(id, "WebFetch", { url: `https://docs.example/list?page=${n}` });
  const pages = [page("a", 1), res("a", true), page("b", 2), res("b", false)];
  assert.equal(stepsOf(pages)[0].status, "error");
  assert.equal(stepsOf([...pages, page("c", 1), res("c", false)])[0].status, "recovered");
  for (const name of ["Grep", "Glob"]) {
    const lookup = (id, path) => call(id, name, { pattern: name === "Grep" ? "needle" : "*.txt", path });
    const denied = { type: "tool_result", name: "a", detail: { result: "Permission denied", is_error: true } };
    const trace = [lookup("a", "first"), denied, lookup("b", "second"), res("b", false)];
    assert.equal(stepsOf(trace)[0].status, "error", name);
    assert.equal(stepsOf([...trace, lookup("c", "first"), res("c", false)])[0].status, "recovered", name);
  }
});

// A HELD STEP WAITS, IT DID NOT FAIL (the desktop stress test, 2026-11-03): a delete Taskuary held for the owner wore red "failed"
test("a step Taskuary held for the owner's yes reads as held, never failed", () => {
  const call = (id, command, description) => ({ type: "tool_call", name: id, detail: { tool_call_id: id, args: { command, description } } });
  const res = (id, result) => ({ type: "tool_result", name: id, detail: { result, is_error: true } });
  const steps = stepsOf([
    { ...call("a", 'Remove-Item "C:/Users/alex/Downloads/notes" -Recurse', "Delete the extracted folder"), name: "PowerShell" },
    res("a", "PreToolUse:PowerShell hook error: Taskuary held this for the owner: delete notes in Downloads (it can't be undone). It is on the task"),
    { ...call("b", "npm test"), name: "Bash" }, res("b", "exit 1"),
  ]);
  assert.deepEqual(steps.map((s) => s.status), ["held", "error"]);
});

// A LOOK THAT FOUND NOTHING ANSWERED (the desktop stress test, 2026-11-03): `ls notes*` with no match is no failure
test("a look whose non-zero exit is its answer reads 'found none'; a look that broke, or any other step, still fails", () => {
  const call = (name, command, description) => ({ type: "tool_call", name, detail: { tool_call_id: "a", args: { command, description } } });
  const res = (result) => ({ type: "tool_result", name: "a", detail: { result, is_error: true } });
  const st = (name, command, result, description) => stepsOf([call(name, command, description), res(result)])[0].status;
  assert.equal(st("Bash", "ls notes*", "Exit code 2\nls: cannot access 'notes*': No such file or directory"), "none");
  assert.equal(st("Bash", "cd ~/Downloads && ls notes*", "Exit code 2\nls: cannot access 'notes*': No such file or directory", "Look for the notes"), "none");
  assert.equal(st("Bash", "grep -r invoice-4471 docs", "Exit code 1"), "none");
  assert.equal(st("PowerShell", "Get-ChildItem C:/Users/alex/Downloads/notes", "Get-ChildItem : Cannot find path 'C:\\Users\\alex\\Downloads\\notes' because it does not exist."), "none");
  assert.equal(st("Bash", "ls --frobnicate notes*", "Exit code 2\nls: unrecognized option '--frobnicate'\nTry 'ls --help' for more information."), "error");
  assert.equal(st("Bash", "npm test", "Exit code 1"), "error");
  // ...and a refusal on the very path it was asked for is an error, never "found none" (the owner, 2026-11-03)
  assert.equal(st("Bash", "ls /srv/notes", "Exit code 2\nls: cannot open directory '/srv/notes': Permission denied"), "error");
  assert.equal(st("PowerShell", "Get-ChildItem C:/Users/alex/Downloads/notes", "Get-ChildItem : Access to the path 'C:\\Users\\alex\\Downloads\\notes' is denied."), "error");
  assert.equal(st("Bash", "grep -r invoice-4471 docs", "Exit code 2\ngrep: docs: Permission denied"), "error");
});

test("words the agent wrote as an object stand as it wrote them (the owner, 2026-12-10: never change the agent output)", () => {
  const raw = "```json\n" + JSON.stringify({ report: "Gail Moreno asks what it costs.", question: null });
  assert.equal(stepsOf([{ type: "progress", name: "text", detail: raw }], { keepStart: false }).find((s) => s.kind === "said").summary, raw);
});

test("Claude's retries while it cannot reach its servers are one line, the newest try's", () => {
  // the desktop run, 2026-11-04: seven "Can't reach Claude's servers ... (n of 10)" ran together under Taskuary with the network down
  const live = (n) => ({ type: "live", detail: `Can't reach Claude's servers right now - trying again (${n} of 10)` });
  const steps = stepsOf([live(1), live(2), live(3), { type: "live", detail: "Reading the folder now." }], { keepStart: false });
  assert.deepEqual(steps.map((s) => s.summary), ["Can't reach Claude's servers right now - trying again (3 of 10)", "Reading the folder now."]);
  assert.equal(steps[0].retry, undefined);
});

// EVERY ACP TOOL KIND IN PLAIN WORDS (the owner, 2026-11-06: "make sure what displays on the screen when the agent is running the call
// backs still make sense"). kinds_acp.trace.json is tests/test_agent_steps_backends.py's trace of one call of each kind as a native
// ACP CLI sends it - named by kind and title only. Each must read as the same act does from claude's stream-json, where the tool has
// its own name.
test("each ACP tool kind reads as one plain step, the way the same act reads from stream-json", () => {
  const steps = stepsOf(trace("kinds_acp"), { keepStart: false });
  const said = steps.map((s) => [s.kind, s.summary, s.status]);
  assert.deepEqual(said, [
    ["plan", "Updated its plan (2 steps)", "done"],
    ["read", "Read store.py", "done"],
    ["edit", "Edited budget.py", "done"],
    ["delete", "Deleted notes.txt", "done"],
    ["move", "Moved README.md to docs/", "done"],
    ["search", "Searched src for 'approvedTotal'", "done"],
    ["run", "Ran git status", "done"],
    ["plan", "Planning the budget summary", "done"],
    ["page", "Read docs.northwind.example/budget/review", "done"],
    ["web", "Searched the web for 'northwind budget review policy'", "done"],
    ["tool", "Looked up Payworth invoice", "done"],
    ["run", "Ran pytest tests/test_budget.py", "error"],
    ["run", "Held for your press", "held"],               // ...never "Ran" over what has not run
    ["said", "The total is fixed; the push waits for your Approve.", "done"],
    ["run", "Ran npm test", "done"],
  ]);
  // the turn is over: nothing spins, and nothing raw - no ids, no JSON, no query string a token rides in
  assert.ok(steps.every((s) => s.status !== "running"));
  for (const s of steps) assert.doesNotMatch(s.summary, /k-\w+|[{}]|token=|\/home\/alex/, s.summary);
  // ...the same acts, named the way claude's stream-json names them
  const claude = [["Read", { file_path: "/home/alex/northwind/ledger/store.py" }], ["Edit", { file_path: "/home/alex/northwind/ledger/budget.py" }],
    ["Bash", { command: "rm /home/alex/northwind/ledger/notes.txt" }], ["Bash", { command: "mv README.md docs/README.md" }],
    ["Grep", { pattern: "approvedTotal", path: "src" }], ["Bash", { command: "git status" }],
    ["WebFetch", { url: "https://docs.northwind.example/budget/review?token=abc" }], ["WebSearch", { query: "northwind budget review policy" }]];
  const acp = ["Read store.py", "Edited budget.py", "Deleted notes.txt", "Moved README.md to docs/", "Searched src for 'approvedTotal'",
    "Ran git status", "Read docs.northwind.example/budget/review", "Searched the web for 'northwind budget review policy'"];
  assert.deepEqual(claude.map(([n, a]) => describeCall(n, a).summary), acp);
});

test("a file command reads as what it did, in bash or PowerShell, and stays a lesser step beside real work", () => {
  const said = (command) => describeCall("Bash", { command }).summary;
  assert.equal(said("Remove-Item -LiteralPath notes.txt"), "Deleted notes.txt");
  assert.equal(said("rm a.txt b.txt"), "Deleted 2 files");
  assert.equal(said("Rename-Item -LiteralPath README.md -NewName README2.md"), "Renamed README.md to README2.md");
  assert.equal(said("mv build/out.zip dist/out.zip"), "Moved out.zip to dist/");
  assert.equal(said("Copy-Item budget.py budget.bak"), "Copied budget.py to budget.bak");
  assert.equal(said("Add-Content -LiteralPath budget.py -Value '# ok'"), "Edited budget.py");
  assert.equal(said("(Get-ChildItem -Force -File | Measure-Object).Count"), "Listed the files here");
  assert.equal(said("mkdir -p out && cp a.txt out && python build.py"), "Ran mkdir -p out && cp a.txt out && python build.py");
  assert.equal(said("rm -rf $d"), "Deleted a file");
});

test("the agent's pick of a checkout is one line in the chat: Working in <repo> - <why> (repochoice.py)", () => {
  const said = (a) => describeCall("mcp__taskuary__use_repo", a).summary;
  assert.equal(said({ path_or_name: "northwind/ledger", why: "the export lives here" }), "Working in northwind/ledger - the export lives here");
  assert.equal(said({ path_or_name: "C:\\code\\portal", why: "the login page" }), "Working in portal - the login page");
  assert.equal(describeCall("mcp__taskuary__find_repos", { query: "portal" }).summary, "Looked for the code on this computer for 'portal'");
});

// THE WORKING LINE NAMES THE WORK, NEVER THE MACHINERY (the walk, 2026-11-17: "Reading TQ-0006.stranger.md", "Writing n @pa…", "Showing you a
// view", "Running a command" for an email draft) - every label from parsed arguments, Taskuary's own tools by what they are for
test("a step says what it did: a seeded file by what is in it, a view by its title, a draft as a draft, string arguments parsed", () => {
  const said = (n, a) => describeCall(n, a).summary;
  assert.equal(said("Read", { file_path: "C:/tq/stranger/6/TQ-0006.stranger.md" }), "Read what the sender wrote");
  assert.equal(said("Bash", { command: "cat /tmp/tq/TQ-0006.stranger.md" }), "Read what the sender wrote");
  assert.equal(said("mcp__taskuary__show", { title: "Run sheet", root: "t", elements: { t: { type: "table" } } }), "Showed you 'Run sheet'");
  assert.equal(said("show", { root: "t", elements: { t: { type: "table", props: {} } } }), "Showed you a table");
  assert.equal(said("taskuary__show", { files: ["/work/out/budget.pdf"] }), "Showed you budget.pdf");
  // ...a draft whose arguments were kept without its words reads as a draft, never as a command made of its one line of text
  assert.equal(said("mcp__taskuary__propose_email", { command: "erin@northwind.example", file_path: "erin@northwind.example" }), "Drafted an email");
  assert.equal(said("taskuary__propose_email", JSON.stringify({ to: "erin@northwind.example", subject: "Run sheet" })), "Drafted an email");
  assert.equal(said("write_file", JSON.stringify({ path: "/work/run-sheet.md", content: "see n @path" })), "Wrote run-sheet.md");
  // ...a post by its network's own card title
  assert.equal(said("mcp__taskuary__propose_post", { network: "linkedin", text: "We shipped." }), "Drafted a post for LinkedIn");
  assert.equal(said("propose_post", JSON.stringify({ network: "x", text: "We shipped." })), "Drafted a post for X");
  // ...the one review tool reads as what its kind is
  assert.equal(said("mcp__taskuary__propose", { kind: "post", network: "reddit", text: "We shipped." }), "Drafted a post for Reddit");
  assert.equal(said("propose", JSON.stringify({ kind: "email", to: "erin@northwind.example" })), "Drafted an email");
  assert.equal(said("mcp__taskuary__propose", { kind: "reply", text: "Hi" }), "Drafted a reply");
  assert.equal(said("mcp__taskuary__propose", { kind: "command", text: "make deploy" }), "Asked for your yes");
});

// A REPLY IS NO YES (the owner, 2026-12-09: a reply card's step read "Asked for your yes"): every kind of propose's one registry is said as
// itself, and only a card that asks his yes to an act says "yes"
test("every kind propose takes reads as its own step line; only an act asking his yes says yes", () => {
  const reg = JSON.parse(fs.readFileSync(new URL("../../taskuary/proposekinds.json", import.meta.url), "utf8")).kinds;
  const drafts = ["reply", "email", "post"], mayRun = ["break_out"];      // ...mayRun: may go with no press, so its line promises none
  for (const [k, v] of Object.entries(reg)) {
    const s = describeCall("mcp__taskuary__propose", { kind: k, text: "Hi" }).summary;
    assert.equal(s, v.step, `${k} reads its own line`);
    if (drafts.includes(k)) { assert.doesNotMatch(s, /yes/i, `${k} is no approval: ${s}`); assert.match(s, new RegExp(`^Drafted an? ${k}$`), `${k} says what it drafted`); }
    else if (mayRun.includes(k)) assert.doesNotMatch(s, /yes/i, `${k} may have run with no press: ${s}`);
    else assert.equal(s, "Asked for your yes", `${k} asks his yes to an act`);
  }
  assert.equal(describeCall("mcp__taskuary__propose", { kind: "git", how: "pr" }).summary, "Asked for a pull request");
  assert.equal(describeCall("mcp__taskuary__propose", { kind: "git", how: "push" }).summary, "Asked for your yes");
  assert.equal(describeCall("mcp__taskuary__propose", { kind: "reply", text: "Thanks, Erin" }).summary, "Drafted a reply");
  assert.equal(describeCall("mcp__taskuary__ask_owner", { question: "Which day?" }).summary, "Asked you a question");
});

// "Running taskuary, and 4 more" stood in the steps on the 2026-11-18 walk: the app's own command is said by what it was asked
test("Taskuary's own command reads as what was asked of it, never its name", async () => {
  const { describeCall } = await import("../src/agentSteps.js");
  assert.equal(describeCall("Bash", { command: 'taskuary --search "ledger sync" --since 2026-11-01' }).summary, "Searched your mail for 'ledger sync'");
  assert.equal(describeCall("Bash", { command: "taskuary --message m1073" }).summary, "Read a message in full");
  assert.equal(describeCall("Bash", { command: "taskuary --board" }).summary, "Read what earlier agents left on the wall");
  assert.doesNotMatch(describeCall("Bash", { command: "taskuary --memory" }).summary, /taskuary/i);
});

// "Searching your mail for '$q', and 1 more" (design round 6, D3): a loop's `taskuary --search "$q"` - the shell fills the value as it runs, so
// the step has none to say; a price in the words ("$519") is a value all the same
test("a value the shell fills in as it runs is never shown as the step's words", async () => {
  const { describeCall } = await import("../src/agentSteps.js");
  const loop = 'for q in "board" "data asks"; do taskuary --search "$q" | head -20; done';
  assert.equal(describeCall("Bash", { command: loop }).summary, "Searched your mail");
  assert.equal(describeCall("Bash", { command: 'taskuary --search "${TERM}"' }).summary, "Searched your mail");
  assert.equal(describeCall("Bash", { command: 'taskuary --search "%Q%"' }).summary, "Searched your mail");
  assert.equal(describeCall("Bash", { command: 'taskuary --search "print run $519"' }).summary, "Searched your mail for 'print run $519'");
});

// THE OWNER'S CODING TURN ON CODEX OVER ACP (2026-11-18: "ran git is not feedback??"): its shell calls carry no words of their own - the step is
// what the call did, read off its grammar, or the agent's own words where the call carries them (a wall note); never a bare program's name
test("a wordless shell call says what it did, never a bare program, a number for a file, nor 'Used <its title>'", () => {
  const said = (command, name = "Bash") => describeCall(name, { command }).summary;
  // ...the agent's own note on the wall is its words for the whole line
  assert.equal(said('taskuary --board\ntaskuary --note "Looking into the history of the ledger totals." --kind working\ngit -C ledger status --short'),
    "Looking into the history of the ledger totals.");
  assert.equal(said("taskuary --board"), "Read what earlier agents left on the wall");
  // ...a command with no words of its own is itself, cut at its width
  assert.equal(said("git -c safe.directory=C:/work/ledger -C ledger fetch --no-tags origin master"), "Ran git -c safe.directory=C:/work/ledger -C ledger fetch --no-tags origin master");
  assert.equal(said("git -C .wt-ledger -c safe.directory=C:/work/ledger push origin feat:refs/heads/deploy"), "Ran git -C .wt-ledger -c safe.directory=C:/work/ledger push origin feat:refs/heads/deploy");
  // ...a line count is no file
  assert.equal(said("Get-Content ledger/totals.py -TotalCount 290"), "Read totals.py");
  assert.equal(said("Get-Content ledger/totals.py -TotalCount 290\nGet-Content ledger/sql/notes.sql -TotalCount 60"), "Read totals.py and notes.sql");
  // ...a shell named by its whole path runs what it was handed
  assert.equal(said("\"C:\\\\WINDOWS\\\\system32\\\\cmd.exe\" /c 'git -C ledger worktree add -b feat/x ../x origin/master'"), "Ran git -C ledger worktree add -b feat/x ../x origin/master");
  // ...a script handed to python, by a PowerShell here-string or a heredoc, is a script it ran - its lines are not commands
  assert.equal(said("@'\nfrom pathlib import Path\nimport json\nprint(1)\n'@ | python -", "PowerShell"), "Ran a Python script (3 lines)");
  assert.equal(said("python - <<'EOF'\nimport json\nprint(1)\nEOF"), "Ran a Python script (2 lines)");
  assert.equal(said("..\\venv\\Scripts\\python.exe -u -m scripts.ledger.import_totals 'C:\\work\\totals.xlsx' --apply"), "Ran ..\\venv\\Scripts\\python.exe -u -m scripts.ledger.import_totals 'C:\\work\\totals.xlsx' --apply");
  assert.equal(said("python -u tools/check_totals.py --all"), "Ran python -u tools/check_totals.py --all");
  for (const c of ["git -c a=b -C x status", "python -u x.py", "git --no-pager log -5"]) assert.doesNotMatch(said(c), /^Ran (git|python)$/);
  // ...an ACP call named only by its title is the agent's own words; a helper it started, by its name
  assert.equal(describeCall("Start subagent history_probe", { agentPath: "/root/history_probe" }).summary, "Handed part of the work to a helper: history probe");
  assert.equal(describeCall("Checking the build output", {}).summary, "Checked the build output");
  assert.equal(describeCall("other", { title: "Checking the build output" }).summary, "Checked the build output");
  assert.equal(describeCall("other", { title: "Start subagent history_probe", agentPath: "/root/history_probe" }).summary, "Handed part of the work to a helper: history probe");
});

// THE OWNER, 2026-11-23: "it has to say what is actually going on" - a turn's rows read "Opening X home", "Locating account menu", "Awaiting final
// approval" in italics with a bulb among what it did: the model's reasoning headers, drawn as steps. A thought is never a row; what it did is
test("a model's reasoning is never a step row, finished or still being written - what it did and said is", () => {
  const steps = stepsOf([
    { type: "progress", name: "thinking", detail: "\n\n**Opening the portal home**\n\n**Locating account menu**" },
    { type: "tool_call", name: "Read", detail: { tool_call_id: "r", args: { file_path: "/x/notes.md" } } },
    { type: "progress", name: "reasoning", detail: "**Checking Taskuary state**" },
    { type: "progress", name: "text", detail: "I'll check whether the post went up." },
    { type: "live", name: "thinking", detail: "**Awaiting final approval**" },
  ], { keepStart: false });
  assert.deepEqual(steps.map((s) => [s.kind, s.summary]), [["read", "Read notes.md"], ["said", "I'll check whether the post went up."]]);
  // ...and a log's thought step, the server's or an older one kept, reads as nothing on the chat's road (chatStream.eventsOf)
  assert.deepEqual(eventsOf([{ k: "thought", text: "Locating account menu" }], false), []);
});

// ...AND A BROWSER STEP SAYS WHAT IT ACTED ON (the owner, 2026-11-23: "Clicked on the page, and 1 more", "Looked at the page"): the words the gate
// wrote where it read the page ride on the step (`did`, browsergate.did) and are its row, whatever the command's text reads as here
test("a browser step's row is what the gate saw it do - the control by the page's name, the page an open landed on", () => {
  const step = (id, command, did, status = "completed") => ({ k: "tool", id, name: "Bash", args: { command }, status, did });
  const rows = stepsOf(eventsOf([step("a", "agent-browser open https://x.example/alexdoyle", 'Opened "Alex Doyle (@alexdoyle) / X" on x.example'),
    step("b", "agent-browser snapshot -i", "Looked at the page on x.example"),
    step("c", "agent-browser click @e9 && agent-browser press Enter", 'Clicked the "Account menu" button on x.example, then pressed Enter on x.example'),
    step("d", "agent-browser press Enter", "Tried to press Enter on x.example", "failed")], false), { keepStart: false });
  assert.deepEqual(rows.map((s) => [s.summary, s.status]), [['Opened "Alex Doyle (@alexdoyle) / X" on x.example', "done"], ["Looked at the page on x.example", "done"],
    ['Clicked the "Account menu" button on x.example, then pressed Enter on x.example', "done"], ["Tried to press Enter on x.example", "error"]]);
  // ...and one the gate said nothing of (a log kept before it did) still reads off its command
  assert.equal(stepsOf(eventsOf([step("e", "agent-browser snapshot -i")], false))[0].summary, "Looked at the page");
});

// WHAT HE SEES (design round 4, 2026-11-19, three walks): a failed command's PATH dump stood as a red note under its step; Taskuary's own tool
// list read "Used find tools (taskuary) on 'propose_reply'"; a code search read "Searched files for 'import.*spawn|def run\(|...'"
test("a failed call is its own step, failed, its output folded - never a note with the output whole", () => {
  const dump = `Exit code 127\nwhich: no python3 in (${"/c/Program Files/Tool/bin:".repeat(20)})`;
  const steps = stepsOf([{ type: "tool_call", name: "Bash", detail: { tool_call_id: "a", args: { command: "which python3" } } },
    { type: "tool_result", name: "a", detail: { tool_call_id: "a", result: "" } }, { type: "error", name: "Bash", detail: { result: dump } }]);
  assert.deepEqual(steps.map((s) => [s.summary, s.status]), [["Ran which python3", "error"]]);
  assert.match(steps[0].detail, /Program Files/, "the output is behind the row, for debugging");
  // ...one no call names is still said, as before
  assert.equal(stepsOf([{ type: "error", detail: { result: "The provider refused." } }])[0].kind, "error");
});

test("every one of Taskuary's own tools reads as what it did, and nothing an agent does is hidden", async () => {
  const own = JSON.parse(fs.readFileSync(new URL("../../taskuary/owntools.json", import.meta.url), "utf8")).tools;
  for (const n of own) {
    const s = describeCall(`mcp__taskuary__${n}`, {}).summary;
    assert.doesNotMatch(s, /^Used |taskuary|_/, `${n} reads ${s}`);
  }
  assert.deepEqual(stepsOf([{ type: "tool_call", name: "mcp__taskuary__find_tools", detail: { tool_call_id: "f", args: { query: "propose_reply" } } }]).map((s) => s.summary), ["Read how the propose reply tool works"]);
  // ...any AI's own calls too (the owner, 2026-12-31: "we should not hide anything the model is doing")
  assert.deepEqual([["ToolSearch", { query: "select:WebSearch" }], ["Skill", { skill: "dataviz" }], ["wait", {}], ["mcp__taskuary__tick", { item: "4" }], ["Bash", { command: "taskuary --tick 4" }]]
    .map(([name, args]) => stepsOf([{ type: "tool_call", name, detail: { tool_call_id: "x", args } }]).map((s) => s.summary).join()),
    ["Looked for tools for 'WebSearch'", "Read the skill 'dataviz'", "Waited for its helpers", "Ticked a to-do", "Ticked a to-do"]);
});

// The owner, 2026-12-31, over "5 steps - Not run ... Read 2 web pages": "why don't i see it trying that?"
test("a look for tools shows what it was for and found, a connection is named by the tool it ran, and a step handed over is never a page read", () => {
  const call = (name, id, detail, out) => [{ type: "tool_call", name: `mcp__taskuary__${name}`, detail: { tool_call_id: id, args: {}, ...detail } }, { type: "tool_result", name: id, detail: { tool_call_id: id, result: out } }];
  const steps = stepsOf([...call("find_tools", "a", { args: { query: "LinkedIn connections" }, did: "Looked for tools for “LinkedIn connections” - found LinkedIn" }, "Done: LinkedIn (connector_id 91)"),
    ...call("run_system", "b", { title: "mcp.taskuary.linkedin_me" }, "Done: 1 row"),
    ...call("hand_over", "c", { args: { url: "https://www.linkedin.com" } }, JSON.stringify({ not_done: "rv7 was never answered (set aside) - nothing of it went", review: 7 })),
    ...call("hand_over", "d", { args: { url: "https://www.linkedin.com" } }, JSON.stringify({ done: "He did it." }))]);
  assert.deepEqual(steps.map((s) => s.summary), ["Looked for tools for “LinkedIn connections” - found LinkedIn", "Looked up data in LinkedIn", "Handed you a step on linkedin.com", "Handed you a step on linkedin.com"]);
  assert.deepEqual(steps.map((s) => s.status), ["done", "done", "notdone", "done"]);
  assert.equal(describeCall("mcp__taskuary__find_tools", { query: "SEO people" }).summary, "Looked for tools for 'SEO people'");
});

test("a search by a pattern in its own syntax reads as a search, never the pattern", () => {
  assert.equal(describeCall("Grep", { pattern: "import.*spawn|def run\(|capture_output" }).summary, "Searched files for 'import…spawn', 'def run' and 1 more");      // ...the words in it, its signs off
  assert.equal(describeCall("Grep", { pattern: "rounding" }).summary, "Searched files for 'rounding'");
  assert.equal(describeCall("Bash", { command: "rg -n 'def run\(' taskuary" }).summary, "Searched taskuary for 'def run'");
});

test("...and so it stays when the chat hands its result in after it", async () => {
  const { eventsOf, turnParts } = await import("../src/chatStream.js");
  const parts = turnParts(eventsOf([{ k: "tool", id: "t1", name: "Bash", args: { command: "which python3" }, status: "completed" },
    { k: "error", name: "Bash", text: "Exit code 127\nwhich: no python3" }], false), { answer: "x" });
  assert.deepEqual(parts.flatMap((p) => p.steps || []).map((s) => [s.summary, s.status]), [["Ran which python3", "error"]]);
});

// WHAT HE SEES (design round 5, 2026-11-19, three walks): after a press "⚠ ``` \`item\` was not given Next: call tick again ... The input schema is:
// {...} select:mcp__taskuary__tick"; rows "Running function Inspect-VendorForm", "Ran foreach (2 times)", "Using Load skill: dataviz", "Looked for
// files matching '**/*sync*'"
test("a tool's refusal reaches the agent only: its row says not run, never the refusal's words", () => {
  const schema = `\`\`\`
\`item\` was not given
Next: call tick again with it
\`\`\`
The input schema is: {"type":"object"}`;
  const steps = stepsOf([{ type: "tool_call", name: "mcp__taskuary__tick", detail: { tool_call_id: "t1", args: {} } },
    { type: "error", name: "mcp__taskuary__tick", detail: { result: schema } },
    { type: "tool_call", name: "mcp__taskuary__tick", detail: { tool_call_id: "t2", args: { item: "1" } } },
    { type: "tool_call", name: "Bash", detail: { tool_call_id: "b", args: { command: "git status" } } },
    { type: "error", name: "Bash", detail: { result: "fatal: not a git repository" } },
    { type: "error", name: "Bash", detail: { result: "fatal: not a git repository" } }]);
  assert.deepEqual(steps.map((s) => [s.summary, s.status]), [["Updating the to-do list", "refused"], ["Ticked a to-do", "running"], ["Ran git status", "error"]]);
  // ...a turn's own failure, named by no call, is still said
  assert.equal(stepsOf([{ type: "error", name: "assistant", detail: { result: "the CLI exited" } }])[0].kind, "error");
});

test("a shell's own grammar round a command is no step: its blocks, its functions, its assignments", () => {
  const fn = `function Inspect-VendorForm {
  $landing = agent-browser snapshot -i -c
  $landing | Write-Output
}
`
    + `foreach ($t in @('t2','t3')) {
  agent-browser tab $t
  if ($LASTEXITCODE -eq 0) { Inspect-VendorForm }
}`;
  assert.equal(describeCall("PowerShell", { command: fn }).summary, "Looked at the page");
  assert.equal(describeCall("PowerShell", { command: '$refs = 3..5; foreach ($r in $refs) { agent-browser click "@e$r" }' }).summary, "Clicked on the page");
  assert.equal(describeCall("Bash", { command: "for f in *.py; do { python -m pytest $f; } done" }).summary, "Ran for f in *.py; do { python -m pytest $f; } done");
  assert.equal(describeCall("Bash", { command: 'cat "${d}/notes.md"' }).summary, "Read a file", "a ${var} is no block");
  assert.equal(describeCall("Glob", { pattern: "**/*sync*" }).summary, "Looked for files named like 'sync'");
  assert.deepEqual(stepsOf([{ type: "tool_call", name: "Skill", detail: { tool_call_id: "s", args: { skill: "dataviz" } } }]).map((s) => s.summary), ["Read the skill 'dataviz'"]);
});

// THE API CARD'S OWN HANDS, IN THE WORDS THE CLI'S TAKE (design round 5, 2026-11-19: the API walk's steps read "Used file write", "Used browser open")
test("an AI card's file, browser and tool-finder calls read as the CLI road's steps do", () => {
  const said = (n, a) => describeCall(n, a).summary;
  assert.equal(said("file_write", { path: "out/caterers.xlsx", text: "a | b" }), "Wrote caterers.xlsx");
  assert.equal(said("file_edit", { path: "Invoice.docx", old: "x", new: "y" }), "Edited Invoice.docx");
  assert.equal(said("file_read", { path: "spend.pdf" }), describeCall("Read", { file_path: "spend.pdf" }).summary);
  assert.equal(said("browser_open", { url: "https://vendors.example/signup" }), "Opened vendors.example in the browser");
  assert.equal(said("browser_click", { ref: "@e4" }), "Clicked on the page");
  assert.equal(said("browser_signup", {}), "Sent the sign-up form");
  assert.equal(said("find_tools", { query: "pdf" }), "Looked for tools for 'pdf'");
  for (const n of ["file_write", "file_read", "files_list", "browser_open", "browser_look", "browser_fill", "browser_signup", "find_tools"])
    assert.doesNotMatch(said(n, {}), /^Used /, n);
});

// A WORDLESS COMMAND IS SHOWN AS ITSELF (the owner, 2026-11-19, of "Ran a command", "Ran git", "Ran foreach, and 1 more": "If not exact detail show
// what it's doing? other chats do this description thing much better"): where the agent gave no words of its own - Codex's shell calls above all -
// the row is the command, first line, short; a script by its language and length, its text behind the fold. Codex-shaped: no description
test("a command with no words of its own reads as the command itself, a script by its language and length", () => {
  const ps = (c) => `"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -Command "${c}"`;
  const step = (command, name = "shell") => describeCall(name, { command });
  assert.deepEqual([step("git log --oneline -10").summary, step("git log --oneline -10").code], ["Ran git log --oneline -10", "git log --oneline -10"]);
  assert.equal(step(ps("git log --oneline -10")).code, "git log --oneline -10", "the shell it was handed to is no part of it");
  assert.equal(step(["bash", "-lc", "pytest tests/test_totals.py -q"]).code, "pytest tests/test_totals.py -q");
  assert.equal(step("python -u tools/check_totals.py --all").summary, "Ran python -u tools/check_totals.py --all");
  const block = ["$rows = Import-Csv totals.csv", ...Array.from({ length: 10 }, (_, i) => `$rows[${i}].Total = [decimal]$rows[${i}].Total`), "$rows | Export-Csv out.csv"].join("\n");
  assert.equal(step(["powershell.exe", "-Command", block]).summary, "Ran a PowerShell script (12 lines)");
  assert.equal(step(block, "PowerShell").summary, "Ran a PowerShell script (12 lines)");
  assert.equal(step("python - <<'EOF'\nimport json\nprint(1)\nEOF").summary, "Ran a Python script (2 lines)");
  assert.equal(step("@'\nfrom pathlib import Path\nimport json\nprint(1)\n'@ | python -", "PowerShell").summary, "Ran a Python script (3 lines)");
  const each = "foreach ($f in Get-ChildItem *.csv) { $n = (Import-Csv $f).Count; \"$($f.Name) $n\" }";
  assert.equal(step(ps(each)).code, each, "a long line, whole: its row clamps it");
  const snip = `python -c "import json; print(json.load(open('t.json'))['total'])"`;
  assert.equal(step(snip).code, snip);
  // ...never a bare program, never "a command"; the agent's own words still lead; Taskuary's own command keeps its done-wording
  for (const c of ["git log --oneline -10", block, each, snip, "cd ledger", ps(each)]) assert.doesNotMatch(step(c).summary, /^Ran (a command|git|python|foreach)\b(,|$)/);
  assert.equal(describeCall("Bash", { command: "git log --oneline -10", description: "Show recent commits" }).summary, "Showed recent commits");
  assert.equal(step("taskuary --board").summary, "Read what earlier agents left on the wall");
  assert.equal(step("Get-Content ledger/totals.py -TotalCount 290").summary, "Read totals.py");
  // ...the same command twice is one row "(2 times)"; two scripts of one length are two rows
  const call = (id, command) => ({ type: "tool_call", name: "shell", detail: { tool_call_id: id, args: { command } } });
  assert.deepEqual(stepsOf([call("a", "git status"), call("b", "git status")]).map((s) => s.summary), ["Ran git status (2 times)"]);
  assert.equal(stepsOf([call("a", "python - <<'EOF'\nprint(1)\nEOF"), call("b", "python - <<'EOF'\nprint(2)\nEOF")]).length, 2);
});

// WALK 21 (S11): "1 step - could not show you 'Monthly Vendor Spend (Jan–Oct 2026)'" stood over the chart the agent's next show drew, titled
// a little differently. A view that failed and was then drawn is made good, as a write is: the chart is the turn's outcome
test("a show that failed and then drew a view under another title is made good", async () => {
  const { turnParts } = await import("../src/chatStream.js");
  const { MARK } = await import("../src/viewSpec.js");
  const view = (title) => ({ title, root: "c", elements: { c: { type: "chart", props: { kind: "line", points: [{ label: "Jan", value: 1 }, { label: "Feb", value: 2 }] } } } });
  const call = (id, args) => ({ type: "tool_call", name: "mcp__taskuary__show", detail: { tool_call_id: id, args } });
  const done = (id, result, is_error = false) => ({ type: "tool_result", name: id, detail: { tool_call_id: id, result, is_error } });
  const parts = turnParts([call("v1", view("Monthly Vendor Spend")), done("v1", "elements.c.props.data must be rows", true),
    call("v2", view("Total Monthly Vendor Spend")), done("v2", `Shown in the owner's chat. ${MARK}${JSON.stringify(view("Total Monthly Vendor Spend"))}`)]);
  assert.equal(parts.filter((p) => p.type === "view").length, 1, "the chart is drawn");
  assert.deepEqual(parts.flatMap((p) => (p.type === "work" ? p.steps : [])).map((s) => [s.status, s.summary]), [["refused", "Showing you 'Monthly Vendor Spend'"]], "its refused try stays, not run");
  const { foldLine } = await import("../src/chatStream.js");
  assert.equal(foldLine(parts), "1 step - not run", "and the fold's line never says it showed");
});

// WALK 18 (Codex): a turn whose one step was a PowerShell line read "1 step - ran $p = '..\..\..\attachments\…'; Add-Type -Assem…" on its fold -
// the command quoted as the turn's summary. The row keeps its command; the fold's line counts it, as it counts two
test("a fold's line counts a command row and never quotes its code", async () => {
  const { eventsOf, turnParts, foldLine } = await import("../src/chatStream.js");
  const run = (id, command, title) => ({ k: "tool", id, name: "Bash", ...(title ? { title, tool_kind: "execute" } : {}), args: { command }, status: "completed" });
  const one = turnParts(eventsOf([run("c1", ["powershell.exe", "-Command", "$p = '..\\attachments\\3\\spend.xlsx'; Add-Type -AssemblyName System.IO.Compression"])], false));
  assert.equal(foldLine(one), "1 step - ran 1 command");
  assert.match(one.flatMap((p) => (p.type === "work" ? p.steps : []))[0].summary, /^Ran \$p = /, "the row itself still shows the command");
  const titled = turnParts(eventsOf([run("c2", "Get-Command taskuary | Select-Object Source", "Get-Command taskuary | Select-Object Source")], false));
  assert.equal(foldLine(titled), "1 step - ran 1 command");
});

test("the agent's own words for a shell line are its step - never a reading of a script cut short for the chat (walk 8, 2026-11-20)", () => {
  // ...the chat keeps a command cut at 300 characters (sessionrecord.ARG_N): the edit below, cut, read as 'Read f"Headcount {hc} (…'
  const command = `W=/work/scratch; sed -i -e 's/rev, cost, hc = 4820000, 3910000, 212/rev, cost, hc = 4820000, 3910000, 214/' \\n -e 's/f"Headcount {hc} (provisional - may be revised)"/f"Headcount {hc}"/' \\n -e 's/Headcount was {hc} (provisional - this figure may be revised)\./Headcount was {hc}./' $W/build.py`.slice(0, 299) + "…";
  assert.equal(describeCall("Bash", { command, description: "Change headcount to 214 and rebuild all files" }).summary, "Changed headcount to 214 and rebuilt all files");
  assert.equal(describeCall("Bash", { command: "taskuary --guide browser 2>&1 | head -80" }).summary, "Read the browser guide");
  const read = (id, file_path) => ({ type: "tool_call", name: "Read", detail: { tool_call_id: id, args: { file_path } } });
  const [s] = stepsOf([read("a", "/s/outputs/TQ-0001/chart-2.png"), read("b", "/s/outputs/TQ-0001/Q3-board-report.pdf")], { keepStart: false });
  assert.equal(s.summary, "Read chart-2.png and Q3-board-report.pdf");
});

// THE WALK, 2026-11-21 (Claude over ACP): "5 steps - ran 3 commands, showed you 'show', showed you 'mcp__taskuary__show'" - the adapter's title
// for a call is the tool's own name, and read as the view's title, so a failed bare `show` and the one that worked never folded together;
// "searched your mail for , searched your documents". Its words between calls stay where it said them (the owner, 2026-11-23)
test("a step line is plain words: no tool name as a title, no empty query, and words stay where they were said", async () => {
  const { turnParts, foldLine } = await import("../src/chatStream.js");
  assert.equal(describeCall("mcp__taskuary__show", { title: "mcp__taskuary__show", files: ["C:/out/TQ-0002/forecast.png"] }).summary, "Showed you forecast.png");
  assert.equal(describeCall("show", { title: "show" }).summary, "Laid it out for you");
  assert.equal(describeCall("mcp__taskuary__show", { title: "Q4 forecast" }).summary, "Showed you 'Q4 forecast'");
  const call = (id, name, args) => ({ type: "tool_call", name, detail: { tool_call_id: id, args } });
  const done = (id, result = "", is_error = false) => ({ type: "tool_result", name: id, detail: { tool_call_id: id, result, is_error } });
  const said = (t) => ({ type: "progress", name: "text", detail: t });
  const trace = [call("m1", "mcp__taskuary__search_messages", { words: "" }), done("m1", "[]"),
    call("m2", "mcp__taskuary__search_messages", { sender: "" }), done("m2", "[]"),
    said("Python 3.10 exists under the user path; check libraries."),
    call("b1", "Bash", { command: "py -c \"import openpyxl\"" }), done("b1"),
    call("s1", "show", { title: "show" }), done("s1", "No such tool available: show", true),
    call("s2", "mcp__taskuary__show", { title: "mcp__taskuary__show" }), done("s2", "Shown in the owner's chat."),
    said("Good. Now the reply with both files attached."),
    call("r1", "mcp__taskuary__propose_reply", { text: "Hi Gail" }), done("r1", "{}"),
    said("The forecast is ready and the reply to Gail waits for your Send.")];
  const parts = turnParts(trace);
  assert.deepEqual(parts.map((p) => p.type), ["work", "said", "work", "said", "work", "said"], "filed as it was at work: every word where it was said");
  assert.deepEqual(turnParts(trace, { live: true }).map((p) => p.id), parts.map((p) => p.id), "the same parts, live and filed");
  const steps = parts.flatMap((p) => (p.type === "work" ? p.steps : []));
  assert.deepEqual(steps.filter((s) => /show/.test(s.tool)).map((s) => s.status), ["refused", "done"], "the try that was refused stays, not run; the show that worked is done");
  assert.doesNotMatch(foldLine(parts), /show'|mcp__|for ,|for $/);
  assert.match(foldLine(parts), /^\d+ steps - searched your mail/);
});

test("a step's line is written from what it gave back: a refused show never reads 'Showed you' (HIPAA walk 6)", () => {
  const steps = stepsOf([
    { type: "tool_call", name: "mcp__taskuary__show", detail: { tool_call_id: "v", args: { title: "Print Run Cost Comparison", root: "t", elements: { t: { type: "table" } } } } },
    { type: "tool_result", name: "v", detail: { result: "elements.type must be an object", is_error: true } },
    { type: "tool_call", name: "mcp__taskuary__reply_not_needed", detail: { tool_call_id: "n", args: { why: "answered" } } },
    { type: "tool_result", name: "n", detail: { result: '{"ok": false, "why": "not marked: no reply is waiting"}' } },
    { type: "tool_call", name: "mcp__taskuary__show", detail: { tool_call_id: "w", args: { title: "Run sheet", root: "t", elements: { t: { type: "table" } } } } },
    { type: "tool_result", name: "w", detail: { result: "shown" } },
  ]);
  assert.deepEqual(steps.map((s) => [s.status, s.summary]), [["refused", "Showing you 'Print Run Cost Comparison'"], ["refused", "Marking the reply as not needed"],
    ["done", "Showed you 'Run sheet'"]], "a refused call never reads as done: only the show that worked reads 'Showed you'");
});

// A COMMAND AT WORK IS THE ROW IT WILL BE (the owner, 2026-11-23: "on everything mode on agent it flashes black for the commands then closes
// quickly"): its output stood open in a dark block under its row while it ran and went as it ended - every quick command a flash. It waits
// behind the row's own disclosure all its life: one <details>, shut until he opens it, so its ending opens, shuts and swaps nothing
test("a running command's output waits behind its row, and its ending never opens, shuts or swaps that row", async () => {
  const { build } = await import("esbuild"), resolveDir = new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
  const out = await build({ stdin: { resolveDir, loader: "jsx", contents: `
    import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import { StepRow } from "./src/AgentStepRows.jsx";
    export const html = (step) => renderToStaticMarkup(<StepRow step={step} />);` }, loader: { ".css": "empty" },
    // ...the answer's markdown (md.jsx) and MUI's styled spinner and marks need a page's document; a row's shape needs neither
    plugins: [{ name: "stubs", setup: (b) => {
      b.onResolve({ filter: /\/md\.jsx$|^@mui\// }, (a) => ({ path: a.path, namespace: "stub" }));
      b.onLoad({ filter: /.*/, namespace: "stub" }, (a) => ({ loader: "js", contents: a.path.endsWith("md.jsx") ? "export const Md = () => null;"
        : `import React from "react"; const I = () => React.createElement("i"); export default I; export const CircularProgress = I;`, resolveDir })); } }],
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "browser", logLevel: "silent", define: { "process.env.NODE_ENV": '"production"' } });
  const { html } = await import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString("base64")}`);
  const call = { type: "tool_call", name: "Bash", detail: { tool_call_id: "c1", args: { command: "pytest -q" } } };
  const lines = Array.from({ length: 12 }, (_, i) => `test_${i} PASSED`).join("\n");
  const row = (events) => stepsOf(events).find((s) => s.id === "c1");
  const fresh = row([call]), working = row([{ ...call, detail: { ...call.detail, output: lines } }]);
  const ended = row([call, { type: "tool_result", name: "c1", detail: { tool_call_id: "c1", result: lines } }]);
  assert.deepEqual([fresh.status, working.status, ended.status], ["running", "running", "done"]);
  // ...the markup's shape, its words, classes and the spinner's own spans aside: a row, and its output inside it
  const shape = (h) => h.replace(/>[^<]*</g, "><").replace(/ (class|style|role|aria-[a-z]+|viewBox|data-tq-step-tail)="[^"]*"/g, "")
    .replace(/<summary>[\s\S]*<\/summary>/, "<summary></summary>");
  for (const [h, was] of [[html(fresh), "fresh"], [html(working), "working"], [html(ended), "ended"]]) {
    assert.match(h, /^<details class="tq-aui-step tq-aui-step-run [^"]*"><summary>/, `${was}: one disclosure row`);
    assert.doesNotMatch(h, /<details[^>]*\bopen\b/, `${was}: shut until he opens it`);
    assert.equal(shape(h), "<details><summary></summary><pre></pre></details>", `${was}: its output inside the row, nothing beside it`);
  }
  assert.match(html(working), /<pre data-tq-step-tail="">[^<]*test_11 PASSED<\/pre>/, "opened, a running row shows its newest output");
  assert.doesNotMatch(html(working), /test_3 PASSED/, "its newest lines, as a terminal shows them");
  assert.match(html(ended), /test_0 PASSED[\s\S]*test_11 PASSED/, "ended, the whole of it");
});

// A STEP ROW IS NO BUILDER WORDS (walk 11): a Codex call titled by its own command read "agent-browser click '@e79'", a base64 page script,
// and a PowerShell line with the whole local path in it
test("a browser call reads by what it did, and a command is drawn as it ran - its path, its flags and what it carries, whole", async () => {
  const { turnParts } = await import("../src/chatStream.js");
  const rows = (steps) => turnParts(eventsOf(steps, false)).flatMap((p) => p.steps || []);
  const blob = "QXJyYXkuZnJvbShkb2N1bWVudC5xdWVyeVNlbGVjdG9yQWxsKCdhJykp";
  const path = "$vendorFile = 'C:\\Users\\alex\\AppData\\Local\\Temp\\walk\\vendor-spend-2026.csv'";
  const [click, ev, ps] = rows([
    { id: "s:x:c1", k: "tool", name: "Bash", title: "agent-browser click '@e79'", tool_kind: "execute", args: { command: "agent-browser click '@e79'" }, status: "completed" },
    { id: "s:x:c2", k: "tool", name: "Bash", title: `agent-browser eval -b ${blob}`, tool_kind: "execute", args: { command: `agent-browser eval -b ${blob}` }, status: "completed" },
    { id: "s:x:c3", k: "tool", name: "Bash", title: path, tool_kind: "execute", args: { command: path }, status: "completed" }]);
  assert.equal(click.summary, "Clicked on the page");
  assert.equal(ev.summary, "Ran a script on the page");
  assert.equal(ps.summary, `Ran ${path}`);
  // ...and a Codex script titled by its own text reads by what it is (walk 16: rows read "$reply = @' Hi Erin ...", "@' from reportlab ...")
  const [here, py, said] = rows([
    { id: "s:x:c4", k: "tool", name: "Bash", title: "$reply = @' Hi Erin, thanks '@ taskuary --reply $reply", tool_kind: "execute", args: { command: "$reply = @'\nHi Erin,\nthanks\n'@\ntaskuary --reply $reply" }, status: "completed" },
    { id: "s:x:c5", k: "tool", name: "Bash", title: "@' from reportlab.lib import colors print(1) '@ | python -", tool_kind: "execute", args: { command: "@'\nfrom reportlab.lib import colors\nprint(1)\n'@ | python -" }, status: "completed" },
    { id: "s:x:c6", k: "tool", name: "Bash", title: "taskuary --reply-not-needed 'She already answered'", tool_kind: "execute", args: { command: "taskuary --reply-not-needed 'She already answered'" }, status: "completed" }]);
  assert.deepEqual([here.summary, py.summary, said.summary], ["Drafted the reply", "Ran a Python script (2 lines)", "Said no reply is needed"]);
  for (const r of [here, py, said]) assert.doesNotMatch(r.summary, /@'|taskuary --/);
  assert.equal(describeCall("Bash", { command: `node -e ${blob}` }).summary, `Ran node -e ${blob}`);
  // THE ROW'S TEXT IS THE COMMAND AS RUN (core-strip, 2026-12-10): a long path and its flags stand as typed - the row clamps it, never rewrites it
  const long = "/home/alex/work/northwind/ledger/.venv/bin/python -u -m scripts.ledger.import_totals /home/alex/work/northwind/ledger/data/2026/totals-q4.xlsx --sheet Totals --dry-run --verbose";
  const ran = describeCall("Bash", { command: long });
  assert.equal(ran.summary, `Ran ${long}`); assert.equal(ran.code, long);
  assert.equal(describeCall("Bash", { command: "curl https://shop.example/home/plans" }).summary, "Read shop.example/home/plans", "an address is no local path");
});

test("a withdrawn question reads as taken back, never as asked (walk 19, S7)", () => {
  assert.equal(describeCall("mcp__taskuary__ask_owner", { withdraw: true }).summary, "Took back its question");
  assert.equal(describeCall("mcp__taskuary__ask_owner", { question: "Does 2 pm work?" }).summary, "Asked you a question");
});

// WALK 25 (2026-11-26): "skills come from two worlds and the agent names either, or none" - one AI named its own tool's skills beside his, the
// other two read his "website" skill and never said so, and the turn's one line read "4 steps - read 3 files, ..." with the skill counted as a
// file. Which skill a turn used is drawn from its own call, on every road the same: a row of its own, named, first on the turn's line
test("the skill a turn read is named on its row and leads the turn's one line, whichever AI ran it", async () => {
  const { turnParts, foldLine } = await import("../src/chatStream.js");
  const call = (id, name, args) => ({ type: "tool_call", name, detail: { tool_call_id: id, args } }), done = (id) => ({ type: "tool_result", name: id, detail: { tool_call_id: id, result: "ok" } });
  const work = (skill) => [call("m1", "mcp__taskuary__search_messages", { words: "bakery" }), done("m1"),
    call("r1", "Read", { file_path: "C:/work/menu.md" }), done("r1"), call("r2", "Read", { file_path: "C:/work/hours.md" }), done("r2"),
    call("w1", "WebSearch", { query: "bakery sites" }), done("w1"), skill, done("k1")];
  for (const name of ["mcp__taskuary__skills", "skills", "taskuary__skills"]) {          // ...as a CLI, an API road and Codex each name the one tool
    const parts = turnParts(work(call("k1", name, { name: "website" })));
    const row = parts.flatMap((p) => p.steps || []).find((s) => /skill/.test(s.summary));
    assert.equal(row.summary, "Read your skill 'website'", name); assert.equal(row.kind, "skill", "never counted as a file read");
    assert.match(foldLine(parts), /^5 steps - read your skill 'website', /, name);
    assert.doesNotMatch(foldLine(parts), /read 3 files/, "the skill is no file");
  }
  // ...the list alone names no skill: it chose none
  const listed = turnParts(work(call("k1", "mcp__taskuary__skills", {})));
  assert.doesNotMatch(foldLine(listed), /^5 steps - read your skill/);
  assert.equal(describeCall("mcp__taskuary__skills", {}).summary, "Read your skills");
});

// A FINISHED TURN'S LONG OUTPUTS ARE LEFT OUT OF ITS CHAT (chatlog._cut - the owner, 2026-12-04: "loading of tasks still is not instant") and
// fetched when he opens a row (AgentStepRows, the turn's `more`): the shut row reads exactly as it did with them - its words, its mark, its
// count - and once they come its detail is what it was. Invented people.
test("a finished turn's left-out outputs draw the same row, and its detail once fetched is the whole one", async () => {
  const { turnSteps, turnParts } = await import("../src/chatStream.js");
  const { withOutputs } = await import("../src/agentSteps.js");
  const log = "12 passed in 0.4s\n".repeat(40), mail = JSON.stringify({ messages: [{ from: "erin@vendor.example" }, { from: "gail@vendor.example" }] });
  const whole = [{ id: "s:1:c1", k: "tool", name: "Bash", args: { command: "pytest tests" }, output: log, outcome: "12 passed", status: "completed" },
    { id: "s:1:c2", k: "tool", name: "mcp__taskuary__mail", args: { query: "renewal" }, output: mail, status: "completed" },
    { id: "s:1:c3", k: "said", text: "Two letters from Erin and Gail; the tests pass." }];
  const cut = whole.map((s) => (s.output ? { ...Object.fromEntries(Object.entries(s).filter(([k]) => k !== "output")), cut: s.output.length,
    ...(s.output === mail ? { count: 2 } : {}) } : s));
  const rows = (t) => turnParts(eventsOf(turnSteps(t), false)).flatMap((p) => p.steps || [{ kind: "said", summary: p.text }]);
  const was = rows({ kind: "turn", steps: whole }), now = rows({ kind: "turn", steps: cut, more: "/api/tasks/7/turns/40/outputs" });
  const drawn = (rs) => rs.map((r) => [r.id, r.summary, r.status, r.kind]);
  assert.deepEqual(drawn(now), drawn(was), "the shut rows read the same, the mail's count included");
  const shut = now.find((r) => r.id === "s:1:c1");
  assert.equal(shut.more, "/api/tasks/7/turns/40/outputs", "it knows where its output is fetched");
  assert.ok(!shut.detail.includes("12 passed in"), "its output is not in the answer");
  const got = { "s:1:c1": log, "s:1:c2": mail };
  for (const r of now.filter((x) => x.more)) assert.equal(withOutputs(r.outs, got), was.find((x) => x.id === r.id).detail, "opened, it is the whole detail");
  assert.ok(!was.some((r) => r.more), "a turn whose outputs ride whole fetches nothing");
});

test("a connection a step used is named by its card and opens from the row", () => {
  const sql = describeCall("mcp__taskuary__run_system", { type: "mssql", connector_id: 7, query: "select 1" });
  assert.equal(sql.summary, "Looked up data in Microsoft SQL Server");
  assert.deepEqual(sql.link, { words: "Microsoft SQL Server", href: "#connector=7" }, "the one connection it read opens");
  assert.equal(describeCall("run_system", { type: "mssql" }).link.href, "#connector=mssql", "no id: the system's card");
  assert.equal(describeCall("list_systems", {}).link.href, "#connections");
  const mcp = describeCall("mcp__linear__list_issues", {});
  assert.ok(mcp.link && mcp.summary === `Listed issues in ${mcp.link.words}` && mcp.link.href === "#connector=linear", JSON.stringify(mcp));
  assert.equal(describeCall("mcp__somethingelse__do_it", {}).link, undefined, "a server with no card is plain words");
});

test("an item's report is named as one, never by its words (the owner's live chat, 2026-12-27: \"Running You approved PR #12 ...\")", () => {
  const said = { k: "tool", name: "mcp__taskuary__report_item", text: "You approved PR #12, and GitHub merged it.", status: "completed", id: "c1", tool_kind: "execute" };
  const [row] = stepsOf([{ type: "assistant", blocks: [said] }].flatMap((m) => m.blocks));
  assert.equal(describeCall(said.name, {}).summary, "Noted what it found on an item");
  assert.equal(describeCall(said.name, { item: 2 }).summary, "Noted what it found on item 2");
  assert.ok(!row || !/You approved/.test(row.summary || row.label || ""));
});
