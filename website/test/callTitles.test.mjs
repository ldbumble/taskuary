// THE WORDS OF EACH STEP (the owner, 2026-12-29: "the actual words of the ACP on the canvas? I need that to be perfect"; "make sure that it's very clear
// exactly what the agent's doing at all times"). Each row below is a title a real adapter sends (claude-agent-acp, codex-acp, Gemini CLI, OpenCode,
// Cursor, Copilot): six ways to write one act, most of them a program's syntax, none of them ever changing as the call ran, ended or failed.
import assert from "node:assert/strict";
import test from "node:test";

import { activityLabel } from "../src/agentSteps.js";
import { activityHeading, eventsOf, nowDoing, turnParts } from "../src/chatStream.js";
import { madeOf } from "../src/callTitles.js";
import { spoken } from "../src/commandWords.js";

const NAME = { read: "Read", edit: "Edit", search: "Grep", execute: "Bash", fetch: "WebFetch", think: "Think" };
const row = (step, live = false, o = {}) => turnParts(eventsOf([{ id: "s:1", k: "tool", name: o.name || NAME[step.tool_kind] || step.title, args: {}, output: "ok", ...step }], live), { live, ...o })[0].steps[0];
const says = (title, tool_kind, args = {}, o = {}) => [["in_progress", true], ["completed", false]].map(([status, live]) => activityLabel(row({ title, tool_kind, args, status, ...o }, live, o)));

test("one act reads one way, whichever agent did it, and in the tense of the step", () => {
  const read = ["Reading totals.py", "Read totals.py"], look = ["Searching src for 'round'", "Searched src for 'round'"], page = ["Reading docs.northwind.example/tax", "Read docs.northwind.example/tax"];
  for (const [title, kind, args, words] of [
    ["Read src/totals.py", "read", { file_path: "src/totals.py" }, read], ["Read File", "read", { file_path: "src/totals.py" }, read], ["read", "read", { filePath: "src/totals.py" }, read],
    ["src/totals.py", "read", {}, read], ["Viewing /home/alex/ledger/src/totals.py", "read", {}, read], ["Read totals.py", "read", { command: "cat src/totals.py" }, read],
    ["Read src/totals.py (1 - 200)", "read", { file_path: "src/totals.py" }, ["Reading lines 1 to 200 of totals.py", "Read lines 1 to 200 of totals.py"]],
    ['grep -n "round" src', "search", { pattern: "round", path: "src" }, look], ["Search round in src", "search", { command: "rg -n round src" }, look], ["'round' within src", "search", {}, look], ["round", "search", { pattern: "round", path: "src" }, look],
    ["Fetch https://docs.northwind.example/tax?token=abc", "fetch", { url: "https://docs.northwind.example/tax?token=abc" }, page], ["Opening: https://docs.northwind.example/tax?session=1", "fetch", {}, page], ["https://docs.northwind.example/tax (text/html)", "fetch", {}, page],
    ["Find `**/*.csv`", "search", { pattern: "**/*.csv" }, ["Looking for .csv files", "Looked for .csv files"]], ["'**/*.csv'", "search", {}, ["Looking for .csv files", "Looked for .csv files"]],
    ['"sales tax"', "fetch", { query: "sales tax" }, ["Searching the web for 'sales tax'", "Searched the web for 'sales tax'"]], ["Searching for: sales tax", "fetch", {}, ["Searching the web for 'sales tax'", "Searched the web for 'sales tax'"]],
    ["Edit src/totals.py, docs/rounding.md", "edit", {}, ["Editing totals.py and rounding.md", "Edited totals.py and rounding.md"]], ["Edit src/totals.py, docs/rounding.md", "edit", { file_path: "src/totals.py" }, ["Editing totals.py and rounding.md", "Edited totals.py and rounding.md"]], ["src/totals.py: a => b", "edit", {}, ["Editing totals.py", "Edited totals.py"]],
    ["npm test", "execute", {}, ["Running the project's tests", "Ran the project's tests"]],
    ["Look up Payworth invoice", "other", {}, ["Looking up Payworth invoice", "Looked up Payworth invoice"]], ["Test plan", "other", {}, ["Test plan", "Test plan"]],
  ]) assert.deepEqual(says(title, kind, args), words, title);
  assert.equal(madeOf("Read the reconciliation notes", "read"), null, "a sentence is the agent's own words");
});

test("a server's tool says what it did there, and a coding tool's own hands what each is for", () => {
  const own = (name, args = {}, title = name) => says(title, "other", args, { name });
  assert.deepEqual(own("mcp__github__get_pull_request"), ["Looking up the pull request in GitHub", "Looked up the pull request in GitHub"]);
  assert.deepEqual(says("Tool: github/get_pull_request", "other"), ["Looking up the pull request in GitHub", "Looked up the pull request in GitHub"]);
  assert.deepEqual(own("mcp__github__create_issue")[1], "Created an issue in GitHub"); assert.equal(own("mcp__playwright__browser_click")[1], "Clicked in Playwright");
  assert.equal(own("BashOutput")[1], "Checked on a command still running"); assert.equal(own("ExitPlanMode", {}, "Ready to code?")[1], "Finished its plan"); assert.equal(own("AskUserQuestion")[0], "Asking you a question");
});

test("the agent's own words for a command follow the step: at work, done, and what it tried where it did not work", () => {
  const args = { command: "gh run view 52 --json status", description: "Check CI run status" }, step = { title: "gh run view 52 --json status", tool_kind: "execute", args };
  assert.deepEqual(says(step.title, "execute", args), ["Checking CI run status", "Checked CI run status"]);
  assert.equal(activityLabel(row({ ...step, status: "failed", outcome: "failed" })), "Tried to check CI run status");
  for (const [t, now, was] of [["Run tests and show output", "Running tests and showing output", "Ran tests and showed output"], ["Shows working tree status", "Showing working tree status", "Showed working tree status"], ["Commit and push", "Committing and pushing", "Committed and pushed"],
    ["Check build and test results", "Check build and test results", "Check build and test results"], ["Payworth export", "Payworth export", "Payworth export"]]) assert.deepEqual([spoken(t, "running"), spoken(t, "done")], [now, was]);
});

test("a call its turn was stopped in never reads as done", () => {
  const push = { title: "git push origin main", tool_kind: "execute", args: { command: "git push origin main" }, status: "in_progress" };
  assert.equal(activityLabel(row(push, false, { broke: true })), "Pushing main to origin"); assert.ok(row(push, false, { broke: true }).unfinished);
  assert.ok(!row({ ...push, status: "completed" }, false, { broke: true }).unfinished);
});

test("folded, the line under the turn says everything at work, and the fold what came before it", () => {
  const st = (id, command, status) => ({ id, k: "tool", name: "Bash", title: command, tool_kind: "execute", args: { command }, status, output: "" });
  const parts = turnParts(eventsOf([st("a", "git status", "completed"), st("b", "npm test", "in_progress"), st("c", "npm run build", "in_progress")], true), { live: true });
  assert.deepEqual(nowDoing(parts).map((x) => x.words), ["Running the project's tests", "Building the project"]);
  assert.deepEqual(activityHeading(parts, true), { count: "3 steps", action: "Checked which files changed" });
  assert.deepEqual(activityHeading(parts), { count: "3 steps", action: "2 in parallel" });
});
