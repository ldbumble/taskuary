// A CODING TASK IS THE SAME ONE CHAT (the owner, 2026-11-06): one session told twice - as Claude's own log read into steps (sessionrecord), and as
// the ACP session/update notifications the same session sends over ACP (codingchat.record_update) - draws the SAME chat rows. Invented people.
import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";

import { editHunks, headerOf, hunksOf, hunkText, langOf, numbered, parseUnified, tokens } from "../src/diffView.js";

const before = Array.from({ length: 20 }, (_, i) => `line ${i + 1}`);
const after = before.map((l) => (l === "line 12" ? "    total = a + tax" : l));
const text = (ls) => `${ls.join("\n")}\n`;
// Claude's structuredPatch for the same edit, as its log keeps it (toolUseResult)
const patch = { oldStart: 9, oldLines: 7, newStart: 9, newLines: 7,
  lines: [" line 9", " line 10", " line 11", "-line 12", "+    total = a + tax", " line 13", " line 14", " line 15"] };

const chunks = (kind, t) => t.match(/.{1,7}/gs).map((x) => ({ sessionUpdate: kind, content: { type: "text", text: x } }));
const ACP = [
  { sessionUpdate: "user_message_chunk", content: { type: "text", text: "TASKUARY: work TQ-0042 ..." }, _meta: { taskuary: "brief" } },
  { sessionUpdate: "tool_call", toolCallId: "a", kind: "read", title: "Read store.py", status: "pending", locations: [{ path: "C:/work/ledger/store.py" }] },
  { sessionUpdate: "tool_call_update", toolCallId: "a", status: "completed" },
  { sessionUpdate: "tool_call", toolCallId: "b", kind: "execute", title: "pytest", rawInput: { command: "pytest -q tests" } },
  { sessionUpdate: "tool_call_update", toolCallId: "b", status: "completed", content: [{ type: "content", content: { type: "text", text: "3 passed" } }] },
  { sessionUpdate: "tool_call", toolCallId: "c", kind: "edit", title: "Edit budget.py", locations: [{ path: "C:/work/ledger/budget.py" }] },
  { sessionUpdate: "tool_call_update", toolCallId: "c", status: "completed",
    content: [{ type: "diff", path: "C:/work/ledger/budget.py", oldText: text(before), newText: text(after) }] },
  ...chunks("agent_message_chunk", "Fixed: the total now adds the tax line."),
  { sessionUpdate: "user_message_chunk", content: { type: "text", text: "Run the whole suite too." } },
  { sessionUpdate: "tool_call", toolCallId: "d", kind: "execute", rawInput: { command: "pytest -q" } },
  ...chunks("agent_message_chunk", "All 212 pass."),
];

// ── the viewer ───────────────────────────────────────────────────────────────────────────────────
test("two whole files diff into git's own hunk, numbered as git numbers it", () => {
  const [h] = hunksOf(text(before), text(after));
  assert.deepEqual(h, patch);
  assert.equal(headerOf(h), "@@ -9,7 +9,7 @@");
  assert.deepEqual(hunksOf("", "a\nb\n").map(headerOf), ["@@ -0,0 +1,2 @@"]);
  const rows = numbered(h);
  assert.deepEqual(rows.slice(2, 5).map((r) => [r.op, r.old, r.new]), [[" ", 11, 11], ["-", 12, null], ["+", null, 12]]);
});

test("a snippet's before/after is shown whole and unnumbered; a patch with no numbers names none", () => {
  const [h] = editHunks({ parts: [{ old: "total = a", new: "total = a + tax" }] });
  assert.deepEqual(h.lines, ["-total = a", "+total = a + tax"]);
  assert.equal(numbered(h)[0].old, null);
  assert.equal(numbered(editHunks({ patch: "@@ def total\n-a\n+b" })[0])[1].new, null);
});

test("a branch's whole diff reads back per file, each hunk with the text the revert matches", () => {
  const diff = ["diff --git a/budget.py b/budget.py", "index 1..2 100644", "--- a/budget.py", "+++ b/budget.py",
    "@@ -1,3 +1,3 @@", " a", "-b", "+B", " c", "@@ -20 +20 @@", "-t", "+T",
    "diff --git a/new.py b/new.py", "new file mode 100644", "--- /dev/null", "+++ b/new.py", "@@ -0,0 +1,2 @@", "+x", "+y", ""].join("\n");
  const files = parseUnified(diff);
  assert.deepEqual(files.map((f) => [f.path, f.plus, f.minus, f.hunks.length, f.added]), [["budget.py", 2, 2, 2, false], ["new.py", 2, 0, 1, true]]);
  assert.equal(hunkText(files[0].hunks[1]), "@@ -20 +20 @@\n-t\n+T");
  assert.deepEqual(numbered(files[0].hunks[1]).map((r) => [r.old, r.new]), [[20, null], [null, 20]]);
  assert.equal(files[1].hunks[0].lines.length, 2);            // the diff's last newline is no line of the file
});

test("the highlighter colours by language and keeps every character", () => {
  const line = "def total(a): return a + 'tax'  # why";
  const t = tokens(line, langOf("ledger/budget.py"));
  assert.equal(t.map((x) => x.s).join(""), line);
  assert.deepEqual(t.filter((x) => x.t).map((x) => [x.t, x.s.trim()]), [["kw", "def"], ["kw", "return"], ["str", "'tax'"], ["com", "# why"]]);
  assert.deepEqual(tokens("x", ""), [{ t: "", s: "x" }]);
});

test("the general chat's ACP trace keeps the words where they were said: the answer takes only what came after the last call", async () => {
  const { stepsOf } = await import("../src/agentSteps.js");
  // the trace agents.ACPSteps writes for the same recorded sequence (tests/test_acp_steps_order.py)
  const trace = [{ type: "progress", name: "text", detail: "Running the suite." },
    { type: "tool_call", name: "Bash", detail: { tool_call_id: "t1", args: { command: "pytest -q" } } },
    { type: "progress", name: "text", detail: "Quick update: half of it passed." },
    { type: "tool_result", name: "t1", detail: { tool_call_id: "t1", result: "212 passed" } },
    { type: "progress", name: "text", detail: "All 212 pass." }];
  const live = stepsOf(trace, { keepStart: false }).map((s) => s.summary);
  assert.deepEqual(live, ["Running the suite.", "Ran pytest -q", "Quick update: half of it passed.", "All 212 pass."]);
  // ...filed, the same: the answer is its last row, and its filed copy is the server's to leave out (chatlog.read `tail`)
});

test("the agent's open question is drawn in the turn that asked it, never under whatever came after", async () => {
  const { askTurn } = await import("../src/chatStream.js");
  const items = [{ id: "m:1", kind: "arrival" }, { id: "t:m:1:0", kind: "turn" }, { id: "m:2", kind: "arrival" }, { id: "t:m:2:0", kind: "turn" }];
  // recorded 2026-11-13: asked in the first turn, still open after the turn a second mail woke - it stood under that one, at the chat's foot
  assert.equal(askTurn({ request_id: "q1", text: "Which city?", turn: "t:m:1:0", said: true }, items), "t:m:1:0");
  // ...at the foot only while the list holds no such turn (a read behind), or names none
  assert.equal(askTurn({ request_id: "q1", turn: "t:m:9:0" }, items), "");
  assert.equal(askTurn({ request_id: "q1" }, items), ""); assert.equal(askTurn(null, items), "");
});

test("a missing fact is one question: the reply not written yet waits under no open question", async () => {
  // recorded on the real CLI, 2026-11-15: the agent asked for the owner's car plate and under its question stood the empty reply it could not
  // write yet, captioned with the same question, over a greyed Send
  const { askedFirst } = await import("../src/chatStream.js");
  const empty = { Kind: "draft", Status: "pending", DraftText: "" }, written = { ...empty, DraftText: "Hi Gail, it is AB12 CDE. Alex" };
  assert.equal(askedFirst({ request_id: "q1", text: "What is the plate?" }, [empty]), true);
  assert.equal(askedFirst(null, [empty]), false);                                          // ...nothing asked: the card says why it is empty
  assert.equal(askedFirst({ request_id: "q1" }, [written]), false);                         // ...a reply with words is his to send
  assert.equal(askedFirst({ request_id: "q1" }, [empty, { Kind: "slot", Status: "pending", DraftText: "x" }]), false);   // ...emails wait with it
});

test("his line keeps its words through the swap: placed by the server before it is filed, it never draws empty", async () => {
  const { withMine } = await import("../src/chatStream.js");
  const mine = [{ id: "l-9", kind: "line", text: "Post it to all three.", files: [], at: new Date(), rest: true }];
  const placed = { items: [{ id: "l-9", kind: "line", text: "", files: [] }, { id: "t:9", kind: "turn", state: "starting", steps: [], cards: [] }], pending: [], working: true };
  const got = withMine(placed, mine);
  assert.deepEqual(got.items.filter((x) => x.kind === "line").map((x) => [x.id, x.text]), [["l-9", "Post it to all three."]], "one line, its words, in the server's place");
  const filed = { ...placed, items: [{ ...placed.items[0], text: "Post it to all three." }, placed.items[1]] };
  assert.deepEqual(withMine(filed, mine).items.filter((x) => x.kind === "line").map((x) => x.text), ["Post it to all three."]);
});

// EVERY ROW KEEPS ITS KEY (the owner, 2026-11-23: adopt the open-source model - Zed, Toad and agent-shell key a row by the agent's own id): the
// turn's rows as the log serves them, read again after a call joins the run and after words come under it - every row and part keeps its id,
// so React patches it in place and nothing is drawn again from nothing (a run keyed by all its calls was a new row each time it grew; parts p0, p1)
test("a row and a part keep their keys as the turn grows", async () => {
  const { eventsOf, turnParts } = await import("../src/chatStream.js");
  const read = (id, f) => ({ id, k: "tool", name: "Read", args: { file_path: `C:/work/${f}` }, status: "completed" });
  const said = (id, t) => ({ id, k: "said", text: t });
  const ids = (steps) => turnParts(eventsOf(steps, true), { live: true }).map((p) => [p.type, p.id, (p.steps || []).map((s) => s.id)]);
  const one = [said("s:x:m:1", "Reading the sheets."), read("s:x:c1", "a.csv")];
  const two = [...one, read("s:x:c2", "b.csv")];
  const three = [...two, said("s:x:m:2", "Both read.")];
  assert.deepEqual(ids(one), [["said", "s:x:m:1", []], ["work", "s:x:c1", ["s:x:c1"]]]);
  assert.deepEqual(ids(two)[1].slice(0, 2), ["work", "s:x:c1"], "the run that grew is the same part");
  assert.deepEqual(ids(two)[1][2], ["s:x:c1"], "and the same row, keyed by its first call");
  assert.deepEqual(ids(three).map((p) => p[1]), ["s:x:m:1", "s:x:c1", "s:x:m:2"], "words under it are a part of their own, by their own id");
});

// THE WORDS STREAM INTO THEIR ROW, AND THE TURN'S END MOVES NOTHING (the owner, 2026-11-23: "the live layout IS the finished layout")
test("a pushed row patches its turn in place, and a turn lays out the same at work and filed", async () => {
  const { eventsOf, runsOf, turnParts } = await import("../src/chatStream.js");
  const { chatOf, put, stream } = await import("../src/chatStore.js");
  const said = (id, t) => ({ id, k: "said", text: t }), read = (id) => ({ id, k: "tool", name: "Read", args: { file_path: "C:/work/a.csv" }, status: "completed" });
  const list = { rev: 3, n: [3, 1], items: [{ id: "l-1", kind: "line" }, { id: "t:1", kind: "turn", state: "working", steps: [said("s:x:m:1", "Checking the")] }] };
  const pushed = [{ tid: 7, turn: "t:1", step: said("s:x:m:1", "Checking the sheet.") }, { tid: 7, turn: "t:1", step: read("s:x:c1") },
    { tid: 8, turn: "t:1", step: read("s:y:c9") }];
  put(7, list); stream(7, pushed);
  const got = chatOf(7);
  assert.deepEqual(got.items[1].steps.map((s) => [s.id, s.text || s.name]), [["s:x:m:1", "Checking the sheet."], ["s:x:c1", "Read"]], "in place, then at the foot - another task's never");
  assert.equal(got.items[0], list.items[0], "what was not touched is the same object");
  assert.equal(stream(7, [{ tid: 7, turn: "t:9", step: read("s:x:c2") }]), false, "a turn not in the list yet waits for the read");
  assert.equal(chatOf(7), got);
  const steps = [said("s:x:m:1", "Checking the sheet."), read("s:x:c1"), read("s:x:c2"), said("s:x:m:2", "Done.")];
  const at = (live) => runsOf(turnParts(eventsOf(steps, live), { live })).map((r) => [r.id, !!r.fold]);
  assert.deepEqual(at(true), at(false), "the same folds, by the same keys, live and filed");
  assert.deepEqual(at(false), [["s:x:m:1", false], ["s:x:c1", true], ["s:x:m:2", false]], "words where they were said, the work between them one fold");
});

// A TURN THAT ENDS ON A CARD SAYS WHAT IT SAID, THEN ITS CARD (the owner, 2026-12-01: "if it's useful for the user say it then bring the card"):
// its words stand where it said them, each run of work one fold, exactly as a turn with no card - the card is drawn under all of it, so news
// only its words carried (a card about to expire, rows it could not delete) reaches his screen
test("a turn that ends on a card shows its words where it said them, the same as one without", async () => {
  const { eventsOf, foldLine, folding, runsOf, turnParts } = await import("../src/chatStream.js");
  const said = (id, t) => ({ id, k: "said", text: t }), page = (id, u) => ({ id, k: "tool", name: "WebFetch", args: { url: u }, status: "completed" });
  const steps = [said("s:x:m:1", "Looking at the launch pages."), page("s:x:c1", "https://a.example/launch"), page("s:x:c2", "https://b.example/launch"),
    said("s:x:m:2", "Reddit turned the post away: the group needs a flair.")];
  const runs = runsOf(turnParts(eventsOf(steps, false))).map((r) => (r.fold ? { fold: foldLine(r.parts) } : r.parts[0].text));
  assert.deepEqual(runs, ["Looking at the launch pages.", { fold: "2 steps - read 2 pages (a.example, b.example)" }, "Reddit turned the post away: the group needs a flair."],
    "its words stand, only its work folds");
  const words = runsOf(turnParts(eventsOf([said("s:x:m:1", "Here is the reply.")], false)));
  assert.equal(words.length, 1); assert.ok(!words[0].fold, "a turn of words only is its words");
  assert.equal(folding([{ type: "work", id: "w", steps: [] }]), false, "a fold of nothing he could see is no fold");
});

// ...AND A TABLE IT SAID THAT ITS VIEW HOLDS IS A ROW OF ITS FOLD (walk 32: a view of the week's temperatures drawn, then the same rows as a
// markdown table under it): folded, never deleted; its prose stands; a table of other rows, or one with no view in the turn, stands too
test("a markdown table the turn's view already holds is folded into its steps, its other words stand", async () => {
  const { foldShown, runsOf, turnParts } = await import("../src/chatStream.js");
  const { MARK } = await import("../src/viewSpec.js");
  const view = { title: "Week", root: "t", elements: { t: { type: "table", props: { columns: ["Day", "High"], rows: [["Mon", "13 °C"], ["Tue", "11 °C"]] } } } };
  const shown = turnParts([{ type: "tool_call", name: "mcp__taskuary__show", detail: { tool_call_id: "v1", args: view } },
    { type: "tool_result", name: "v1", detail: { tool_call_id: "v1", result: `Shown in the owner's chat. ${MARK}${JSON.stringify(view)}` } }]);
  const table = "| Day | High |\n|---|---|\n| **Mon** | 13 °C |\n| Tue | 11 °C |", other = "| Site | Owner |\n| --- | --- |\n| Ledger | Erin Blake |";
  const { parts } = foldShown([...shown, { type: "said", id: "m1", text: `The week:\n\n${table}\n\nMonday is warmest.\n\n${other}` }], "");
  assert.deepEqual(parts.filter((p) => p.type === "said").map((p) => [p.id, p.text, !!p.fold]),
    [["m1", "The week:", false], ["m1:1", table, true], ["m1:2", `Monday is warmest.\n\n${other}`, false]], "the view's rows are a row of the fold where they stood; another table stays");
  const runs = runsOf(parts);
  assert.ok(runs.filter((r) => r.fold).every((r) => r.parts.every((p) => p.type === "said")), "the table is a fold's row");
  assert.ok(!runs.some((r) => !r.fold && r.parts[0].text === table), "never drawn standing");
  const said = (text, before = shown) => foldShown([...before, { type: "said", id: "m1", text }], "").parts.filter((p) => p.type === "said");
  const cost = { root: "t", elements: { t: { type: "table", props: { columns: ["Vendor", "Total"], rows: [["Trainly", 8060]] } } } };
  assert.deepEqual(said("| Vendor | Total |\n|---|---|\n| Trainly | $8,060 |", [{ type: "view", id: "v", spec: cost }]).map((p) => !!p.fold), [true], "a figure is its number");
  assert.deepEqual(foldShown([{ type: "said", id: "m1", text: table }], table), { parts: [{ type: "said", id: "m1", text: table }], answer: table }, "no view: as said");
  // ...and its heading goes with it (walk 33, Neon: the table folded, its heading left standing alone over the next section)
  for (const h of ["### The week", "**The week**"]) {
    const got = said(`Here it is.\n\n${h}\n\n${table}\n\n### Notes\nMonday is warmest.`);
    assert.deepEqual(got.map((p) => p.text), ["Here it is.", `${h}\n\n${table}`, "### Notes\nMonday is warmest."], h);
  }
  assert.deepEqual(said(`The week is mild:\n\n${table}`).map((p) => p.text), ["The week is mild:", table], "a sentence over it is prose, and stands");
  // ...ONE FATE, DECIDED ONCE (the design judge, 2026-12-07): a table said BEFORE its view was drawn stays drawn - never folded away after
  const early = foldShown([{ type: "said", id: "m0", text: table }, ...shown, { type: "said", id: "m1", text: table }], "").parts.filter((p) => p.type === "said");
  assert.deepEqual(early.map((p) => [p.id, !!p.fold]), [["m0", false], ["m1:0", true]], "the one before the view stands; the one after it is the fold's");
});

// ...AND WHAT HE NEEDS TO PRESS IS ON THE CARD: the agent's why for it, wherever its kind keeps it
test("a card's why is read off its review: a letter's DraftWhy, an act's proposal, a post's own", async () => {
  const { cardWhy } = await import("../src/reviewProposal.js");
  assert.equal(cardWhy({ Kind: "draft_reply", DraftWhy: "erin needs a yes by Thursday." }), "Erin needs a yes by Thursday.");
  assert.equal(cardWhy({ Kind: "action", DraftText: JSON.stringify({ action: "run_tool", type: "linkedin_post", text: "We launched.", why: "the launch went live today" }) }),
    "The launch went live today");
  assert.equal(cardWhy({ post: { type: "x_post", text: "We launched.", why: "same launch, for X" } }), "Same launch, for X");
  assert.equal(cardWhy({ Kind: "slot", DraftText: "Hi" }), "");
});
// ...AND ITS HEAD SAYS WHAT IT DOES (walk 32: a meeting invite set up on a mail's thread was headed "Reply" over Send invite)
test("a card is headed by what it does: an invite as an invite, a reply by its channel", async () => {
  const { cardHead } = await import("../src/reviewProposal.js");
  assert.equal(cardHead({ MessageId: 25, Channel: "outlook" }, { kind: "calendar", act: "schedule" }), "Meeting invite");
  assert.equal(cardHead({ MessageId: 25 }, { kind: "calendar", act: "accept" }), "Answer to an invite");
  assert.equal(cardHead({ MessageId: 25, Channel: "outlook" }, {}), "Reply by email");
  assert.equal(cardHead({ Channel: "outlook" }, {}, true), "Email");
});

// THE AGENT'S OWN WORDS ARE THE ROW (the owner, 2026-11-23: adopt the open-source model): an ACP agent's call reads by its title, an icon by
// its kind and the files it named. A title its program made of a tool's name and what the tool was handed is no word of its own (callTitles, 2026-12-29)
test("a call reads by the agent's own words; by ours where its title is only its tool and what it was handed", async () => {
  const { eventsOf, turnParts } = await import("../src/chatStream.js");
  const rows = (steps) => turnParts(eventsOf(steps, false)).flatMap((p) => p.steps || []);
  const [ls, rd, grep, own, plain] = rows([
    { id: "s:x:c1", k: "tool", name: "Bash", title: "`ls -la vendors`", tool_kind: "execute", args: { command: "ls -la vendors", description: "List vendors" }, status: "completed" },
    { id: "s:x:c2", k: "tool", name: "Read", title: "Read File", tool_kind: "read", paths: ["C:/work/ledger/budget.py"], args: { file_path: "C:/work/ledger/budget.py" }, status: "completed" },
    { id: "s:x:c3", k: "tool", name: "Grep", title: "grep -n \"total\" src", tool_kind: "search", args: { pattern: "total" }, status: "completed" },
    { id: "s:x:c4", k: "tool", name: "mcp__taskuary__my_task", title: "mcp__taskuary__my_task", tool_kind: "other", args: {}, status: "completed" },
    { id: "s:x:c5", k: "tool", name: "Bash", args: { command: "ls -la vendors", description: "List vendors" }, status: "completed" }]);
  // ...a title that is only its own command text says nothing of what it does (walk 16): read by our words, as a road with no title is
  assert.deepEqual([ls.summary, ls.kind], ["Listed the files in vendors", "list"], "a title that is its command reads by what the command did");
  assert.deepEqual([rd.summary, rd.kind], ["Read budget.py", "read"], "the file it named, where its title does not say it");
  assert.deepEqual([grep.summary, grep.kind], ["Searched files for 'total'", "search"]);
  assert.notEqual(own.summary, "mcp__taskuary__my_task", "Taskuary's own tool in the product's words");
  assert.equal(plain.summary, "Listed the files in vendors", "a call with no title of the agent's: our words, as before");
  assert.equal(rows([{ id: "a", k: "tool", name: "Read", title: "Read a.ts", tool_kind: "read", args: {}, status: "completed" },
    { id: "b", k: "tool", name: "Read", title: "Read b.ts", tool_kind: "read", args: {}, status: "completed" }]).length, 2, "two titled reads are two rows");
});

// THE CALL'S OWN DIFF, AND A COMMAND'S OUTPUT AS IT COMES (the owner, 2026-11-23: Zed draws the agent's `diff` and a live terminal)
test("an edit row is the call's own diff, never one read off its arguments, and a running command shows its newest output", async () => {
  const { eventsOf, turnParts } = await import("../src/chatStream.js");
  const parts = (steps, live = false) => turnParts(eventsOf(steps, live), { live });
  const asked = { id: "s:x:c1", k: "tool", name: "Edit", args: { file_path: "C:/work/budget.py", old_string: "a = 1", new_string: "a = 2" }, status: "completed" };
  assert.ok(!parts([asked]).some((p) => p.type === "edit"), "its arguments are no diff: the row is the call, worded");
  const made = { id: "s:x:c2", k: "tool", name: "Edit", file: "C:/work/budget.py", edit: { whole: true, parts: [{ old: "a = 1\n", new: "a = 2\n" }] }, status: "completed" };
  const [edit] = parts([made]);
  assert.deepEqual([edit.type, edit.id, edit.summary], ["edit", "s:x:c2", "Edited budget.py (+1 −1)"]);
  const out = Array.from({ length: 30 }, (_, i) => `test_${i} PASSED`).join("\r\n");
  const run = { id: "s:x:c3", k: "tool", name: "Bash", args: { command: "pytest -q" }, status: "in_progress", output: out };
  const [step] = parts([run], true)[0].steps;
  assert.equal(step.status, "running");
  assert.deepEqual(step.tail.split("\n"), Array.from({ length: 8 }, (_, i) => `test_${22 + i} PASSED`), "its newest lines, behind its row (AgentStepRows)");
  const [ended] = parts([{ ...run, status: "completed" }])[0].steps;
  assert.ok(!ended.tail && ended.detail.includes("test_29 PASSED"), "once it ends, the whole of it, behind the same row");
});

// A CHAT OPENS AT THE START OF ITS NEWEST REPLY (the owner, 2026-11-24): opened at its very bottom, a long answer was read from its last lines up
test("a chat opens with the top of its newest reply at the top of the view, unless that is past the end", async () => {
  const { openAt } = await import("../src/chatStream.js");
  // rows laid out top to bottom at the given heights, in a view 400 tall scrolled to `scrollTop`; `cards`: a turn's trailing card row
  const chat = (hs, cards = []) => {
    const view = { scrollTop: 0, clientHeight: 400, scrollHeight: hs.reduce((a, b) => a + b, 0), getBoundingClientRect: () => ({ top: 60 }) };
    const tops = hs.map((_, i) => hs.slice(0, i).reduce((a, b) => a + b, 0));
    const rows = hs.map((_, i) => ({ name: i, parentElement: { closest: () => null }, hasAttribute: (n) => n === "data-tq-row-cards" && cards.includes(i),
      getBoundingClientRect: () => ({ top: 60 + tops[i] - view.scrollTop }) }));
    return { view, root: { querySelectorAll: (q) => (q.includes("act-state") ? [] : rows) }, tops };
  };
  const long = chat([120, 80, 120, 900]);                       // his line, a reply, his line, a reply taller than the view
  long.view.scrollTop = long.view.scrollHeight - 400;           // ...wherever it stood before: the answer does not depend on it
  assert.equal(openAt(long.view, long.root), long.tops[3], "the newest reply's top, not the bottom");
  const short = chat([600, 300, 80]);                           // a short last reply: its top is past the end, so the end
  assert.equal(openAt(short.view, short.root), short.view.scrollHeight - 400);
  const fits = chat([100, 120]);
  assert.equal(openAt(fits.view, fits.root), 0, "a chat that fits does not move");
  const carded = chat([120, 700, 260], [2]);                    // a reply and the cards it set up under it
  assert.equal(openAt(carded.view, carded.root), carded.tops[1], "the reply's top, its cards under it");
  const nested = chat([120, 700]), inner = { parentElement: { closest: () => ({}) }, hasAttribute: () => false, getBoundingClientRect: () => ({ top: 9999 }) };
  nested.root.querySelectorAll = ((all) => (q) => (q.includes("act-state") ? [] : [...all, inner]))(nested.root.querySelectorAll(""));
  assert.equal(openAt(nested.view, nested.root), nested.tops[1], "a row inside a row is not the chat's newest");
  // ...round-3 walk, F4: a card waiting on him opens in view - its foot at the view's foot - however far under the newest reply's top it stands
  const asks = chat([120, 1400, 80]), card = { closest: () => null, parentElement: { closest: () => null }, getBoundingClientRect: () => ({ top: 60 + 1300, bottom: 60 + 1500 }) };
  asks.root.querySelectorAll = ((all) => (q) => (q.includes("act-state") ? [card] : all))(asks.root.querySelectorAll(""));
  assert.equal(openAt(asks.view, asks.root), 1500 + 8 - 400, "the waiting card, not the reply's top");
});

test("a failed turn says its failure once: the error step the open chat patched in gives way to the turn's own line (walk 19)", async () => {
  const { turnSteps, turnParts, eventsOf } = await import("../src/chatStream.js");
  const err = { id: "e:1.1", k: "error", text: "No AI is connected - connect one on Connections → AI to run this task", status: "failed" };
  const failed = { kind: "turn", state: "failed", fail: "No AI is connected - connect one on Connections → AI to run this task.", steps: [err] };
  const rows = (t) => turnParts(eventsOf(turnSteps(t), false)).flatMap((p) => p.steps || []);
  assert.deepEqual(rows(failed), []);
  assert.equal(rows({ ...failed, fail: undefined, state: "done" }).length, 1, "a turn with no failed line keeps the step");
  // ...nor in the agent's own words, streamed before it failed and kept by the page (2026-12-23); every other word of it stands
  const said = (id, text) => ({ id, k: "said", text }), words = (t) => turnSteps(t).map((s) => s.text);
  assert.deepEqual(words({ ...failed, steps: [said("s:1", "Reading the mail"), said("s:2", "No AI is connected - connect one on Connections → AI to run this task")] }), ["Reading the mail"]);
});

// A CARD STANDS WHERE THE AGENT RAISED IT (the owner, 2026-12-01: "card is not hard coded at bottom, it's where the agent needs you"): among
// its turn's steps after the step it came after (chatlog.read `after`) - at work and after, and what it writes after his press goes under it
test("a turn's card stands among its parts after the step it came after, and nothing moves as the turn writes on", async () => {
  const { withCards, eventsOf, turnParts, runsOf } = await import("../src/chatStream.js");
  const said = (id, text) => ({ id, k: "said", text }), card = { id: "r:7", review: 7, status: "pending", after: "s:call" };
  const steps = [said("s:m1", "The reply to Erin is ready for your Send."), { id: "s:call", k: "tool", name: "propose", status: "running" }];
  const types = (ss, live, c = card) => turnParts(eventsOf(withCards(ss, [c]), live), { live }).map((p) => (p.type === "card" ? `card:${p.card.review}` : p.type));
  assert.deepEqual(types(steps, true), ["said", "work", "card:7"], "at work: drawn at once, after the call that raised it");
  const on = [...steps, said("s:m2", "Sent. Erin has it.")], sent = { ...card, status: "approved" };
  assert.deepEqual(types(on, true, sent), ["said", "work", "card:7", "said"], "what it writes after his press goes under it");
  assert.deepEqual(types(on, false, sent), ["said", "work", "card:7", "said"], "the turn ended: the same place");
  const parts = turnParts(eventsOf(withCards([{ id: "a", k: "tool", name: "Read" }, { id: "b", k: "tool", name: "Read" }], [{ ...card, status: "approved", after: "a" }]), false));
  assert.deepEqual(runsOf(parts).map((r) => [r.fold || false, r.parts.map((p) => p.type)]), [[true, ["work"]], [false, ["card"]], [true, ["work"]]], "a card splits the work it stands in");
  assert.deepEqual(withCards(steps, [{ ...card, after: null }]).map((s) => s.id), ["card:r:7", "s:m1", "s:call"], "raised before any step: first");
  assert.deepEqual(withCards(steps, [{ ...card, after: "gone" }]).map((s) => s.id), ["s:m1", "s:call", "card:r:7"], "its step not drawn: at the foot");
  assert.equal(withCards(steps, []), steps, "no card: the same steps");
  // ...one with no place given at all (a server from before `after` - the owner's live app, 2026-12-01: every card at its turn's top) is at the foot
  const { after: _, ...bare } = card;
  assert.deepEqual(withCards(steps, [bare]).map((s) => s.id), ["s:m1", "s:call", "card:r:7"], "no place given: at the foot, never the top");
});

// HIS LIVE APP, 2026-12-10 (Codex over ACP): his press, then a turn that said a line, read, and called for a reply - its call held at the card
// it raised. The chat read the turn as waiting on him before it read the card: the call stood "It never finished" over nothing to press.
// A call still open in a turn that waits on him is held there - the card drawn or not yet - and with its card it reads as what it raised
test("a call held at its card in a turn that waits on him never reads as never finished, its card drawn or not yet", async () => {
  const { withCards, eventsOf, turnParts } = await import("../src/chatStream.js");
  // ...the server says it on the step (`held`, from the card's row): the page decides nothing
  const steps = [{ id: "s:m1", k: "said", text: "Erin's three budgets are unlocked. I'll tell her she can start." },
    { id: "s:read", k: "tool", name: "mcp__taskuary__run_system", status: "completed", output: "3 rows" },
    { id: "s:call", k: "tool", name: "mcp__taskuary__propose", args: { kind: "reply" }, status: "in_progress", held: "raised" }];
  const card = { id: "r:9", review: 9, status: "pending", after: "s:call" };
  const fate = (ss) => turnParts(eventsOf(ss, false)).flatMap((p) => (p.type === "work" ? p.steps.map((st) => st.status) : [p.type]));
  assert.ok(!fate(steps).includes("error"), "held at its card, its card not read yet: never 'never finished'");
  assert.ok(!fate(withCards(steps, [card])).includes("error"), "and with its card: the card under it");
  assert.ok(fate(withCards(steps, [card])).includes("card"));
});

// THE OWNER'S LIVE APP, 2026-12-02 (Codex): a page shown, then a question card - drawn above the page already on screen - then a video between
// them, with no press. Each thing stands where it was shown, and what goes on under a card that waits (its commands, a subagent, words pushed
// as they come) joins the work above it: frame after frame, what was on screen keeps its order and only grows at the foot
test("a file shown stands at its step, and work pushed while a card waits joins the work above it - the screen only ever grows at its foot", async () => {
  const { withCards, eventsOf, turnParts, runsOf } = await import("../src/chatStream.js");
  const { FILES_MARK } = await import("../src/viewSpec.js");
  const show = (id, n, name) => ({ id, k: "tool", name: "show", status: "completed",
    output: `Shown in the owner's chat at this step: ${name}. ${FILES_MARK}${JSON.stringify([{ id: n, name, path: `shown:${n}`, kind: "shown", content_type: "text/html", size: 9, url: `/api/task-artifacts/${n}` }])}` });
  const tool = (id, name) => ({ id, k: "tool", name, status: "completed" }), said = (id, text) => ({ id, k: "said", text });
  // ...the screen as the page draws a turn: each run of work one fold (by its first part), each word, file and card its own thing
  const screen = (steps, cards) => { const parts = turnParts(eventsOf(withCards(steps, cards), true), { live: true });
    return runsOf(parts).map((r) => (r.fold ? `fold:${r.id}` : r.parts[0].type === "files" ? `file:${r.parts[0].files[0].name}` : r.parts[0].type === "card" ? `card:${r.parts[0].card.review}` : r.parts[0].type)); };
  const grows = (was, now) => assert.deepEqual(now.slice(0, was.length), was, `reordered what was on screen: ${was} -> ${now}`);
  const s1 = [show("s:show", 1, "vendor-review.html"), tool("s:read", "Read"), tool("s:ask", "ask_owner")];
  const f1 = screen(s1, []);
  assert.deepEqual(f1, ["file:vendor-review.html", "fold:s:read"], "the page stands where it was shown");
  const q = { id: "r:9", review: 9, status: "pending", after: "s:ask" };
  const f2 = screen(s1, [q]); grows(f1, f2);
  assert.deepEqual(f2.at(-1), "card:9", "the question under the page it came after");
  // ...nothing is written while it waits (chatlog.step); his answer settles it, and what comes after goes under it - where it stood
  const f5 = screen([...s1, tool("s:sh1", "Bash"), said("s:m2", "Sent to Erin.")], [{ ...q, status: "approved" }]); grows(f2, f5);
  assert.deepEqual(f5.at(-1), "said", "after his press: under the card");
});

// WHERE A CHAT OPENS, ONE RULE (the owner, 2026-12-11: "It should be at the most recent spot it was open to or on card approval"): (a) the card that
// waits, else (b) where he left it, else (c) its newest reply - and held at its foot only a NEW row moves it, never a row measuring itself in
test("a chat opens on its waiting card, else where he left it, else its newest reply - and nothing but a new row moves it after", async () => {
  const { openAt, openRow, leaveAt, lastRow, followsNew } = await import("../src/chatStream.js");
  const view = { scrollTop: 0, clientHeight: 400, scrollHeight: 2000, getBoundingClientRect: () => ({ top: 60 }) };
  const row = (top, h = 100) => ({ parentElement: { closest: () => null }, hasAttribute: () => false, getBoundingClientRect: () => ({ top: 60 + top - view.scrollTop, bottom: 60 + top + h - view.scrollTop }) });
  const rows = [row(0), row(900), row(1500)], card = { ...row(1100, 200), closest: () => null };
  const root = (cards = [], working = false) => ({ querySelector: () => (working ? {} : null), querySelectorAll: (q) => (q.includes("act-state") ? cards : rows) });
  assert.equal(openAt(view, root(), "tq-7"), 1500, "(c) never opened: its newest reply's top");
  assert.equal(openRow(root(), "tq-7"), rows[2], "...and that reply is what the open holds while rows above measure in");
  leaveAt("tq-7", 640);
  assert.equal(openAt(view, root(), "tq-7"), 640, "(b) where he left it");
  assert.equal(openRow(root(), "tq-7"), null, "...held by the row at the view's top");
  assert.equal(openAt(view, root(), "tq-8"), 1500, "...per chat: another chat is not moved by it");
  leaveAt("tq-9", 5000);
  assert.equal(openAt(view, root(), "tq-9"), 1600, "...never past its end");
  assert.equal(openAt(view, root([card]), "tq-7"), 1100 + 200 + 8 - 400, "(a) a card that waits wins over where he left it");
  assert.equal(openRow(root([card]), "tq-7"), card);
  // ...after the first frame: a report's chart and table measuring into the row already drawn is no new content; a new row or a turn at work is
  const last = lastRow(root());
  assert.equal(last, rows[2]);
  assert.ok(!followsNew(root(), last), "the same rows, grown: nothing moves");
  rows.push(row(1700));
  assert.ok(followsNew(root(), last), "a row drawn under the last: followed");
  assert.ok(followsNew(root([], true), lastRow(root())), "a turn at work writing on: followed");
});
// The owner's live routine, 2026-11-29 ("it did not move to the next card?? ... it deadended again???"): three posts raised one after another; his
// Post on LinkedIn brought the X card forward under it, and the chat - holding the reply's top - left it under the fold. The card his press brings
// forward is scrolled up to; a tab not shown, a row inside a card and a card already drawn never move the view
test("the card his press brings forward is scrolled into the view, and nothing already drawn moves it", async () => {
  const { comeForward, revealAt } = await import("../src/chatStream.js");
  const view = { scrollTop: 14, clientHeight: 600, scrollHeight: 1500, getBoundingClientRect: () => ({ top: 60 }) };
  const card = (k, top, h, { inert = false, inside = false } = {}) => ({ k, getAttribute: () => k, closest: (s) => (s === "[inert]" && inert ? {} : null),
    parentElement: { closest: () => (inside ? {} : null) }, getBoundingClientRect: () => ({ top: 60 + top - view.scrollTop, bottom: 60 + top + h - view.scrollTop }) });
  const li = card("1", 40, 820), seen = new Set();
  let drawn = [li];
  const root = { querySelectorAll: () => drawn };
  assert.equal(comeForward(root, seen), li, "the first card drawn is new");
  assert.equal(comeForward(root, seen), null, "and once drawn, never again");
  // ...his Post on LinkedIn: it settles (no longer waiting), and the X card comes forward under it, below the fold
  const x = card("2", 900, 360);
  drawn = [x];
  const got = comeForward(root, seen);
  assert.equal(got, x, "the card that came forward");
  assert.equal(revealAt(view, got), 900 + 360 + 8 - 600, "scrolled so its foot, and its press, stand at the view's foot");
  const tall = card("3", 900, 900);
  assert.equal(revealAt(view, tall), 892, "one taller than the view: its top at the view's top");
  view.scrollTop = 1200;
  assert.equal(revealAt(view, x), 1200, "never scrolled up");
  view.scrollTop = 0; view.scrollHeight = 1000;
  assert.equal(revealAt(view, tall), 400, "never past the end");
  // ...THE CHAT'S LAST CARD WITH THE CHAT'S OWN END UNDER IT (the owner, 2026-12-22): the working sign his press brings is in sight, nothing moving
  const { signAt } = await import("../src/chatStream.js"), last = card("6", 900, 360);
  view.scrollHeight = 1260 + 39;
  assert.equal(revealAt(view, last), 1299 - 600, "the end, not the card's foot");
  assert.equal(signAt({ scrollTop: 668, clientHeight: 600, scrollHeight: 1299 }), 699, "pressed at the foot: the sign's strip comes up");
  assert.equal(signAt({ scrollTop: 400, clientHeight: 600, scrollHeight: 1299 }), 400, "further up, he is never moved");
  // ...a set's other tabs (inert panes) and rows inside a card are seen, never revealed; a tab he moves to is not "new"
  drawn = [card("4", 0, 100, { inert: true }), card("5", 0, 100, { inside: true })];
  assert.equal(comeForward(root, seen), null);
  assert.ok(seen.has("4") && seen.has("5"));
  drawn = [card("4", 0, 100)];
  assert.equal(comeForward(root, seen), null, "the tab he moved to was drawn already");
});

// A HELD CALL IS NEITHER FAILED NOR DONE NOR RUNNING (the visual check, 2026-12-01): "could not ask you" over every card that waited, at work or
// at rest, and a "Running ... push --force" spinner over a force-push still held. The server says which call is held at a waiting card (the
// step's `held`) and the page reads it, deciding nothing - on every road (a log's step with no status, ACP's in_progress); answered, as it went.
test("a call the server serves as held reads as waiting for his press, never failed or running, and as it went once answered", async () => {
  const { withCards, eventsOf } = await import("../src/chatStream.js");
  const { stepsOf, HELD_SAY } = await import("../src/agentSteps.js");
  const card = { id: "r:7", review: 7, status: "pending", after: "s:call" }, ask = { id: "s:call", k: "tool", name: "mcp__taskuary__ask_owner", status: "in_progress" };
  // ...and a call that raised the card itself did what it says - a question asked, never "held for your press" (walk 38)
  for (const [call, want] of [[{ ...ask, held: "raised" }, ["done", "Asked you a question"]],
    [{ id: "s:call", k: "tool", name: "Bash", args: { command: "git push --force origin fix:main" }, held: "held" }, ["held", HELD_SAY]]])
    for (const live of [true, false]) {
      const evs = eventsOf(withCards([call], [card]), live), [st] = stepsOf(evs).filter((s) => s.tool);
      assert.deepEqual([st.status, st.summary], want, `${call.name} live=${live}`);
      assert.deepEqual(evs.find((e) => e.type === "tool_result").detail, { tool_call_id: "s:call", result: "", held: call.held });
    }
  // ...one the server does not serve as held, open in a turn that is over, never finished - whatever card the page sees near it
  assert.equal(eventsOf(withCards([ask], [card]), false).find((e) => e.type === "tool_result").detail.result, "It never finished.");
  // ...and a card served in the turn's `cards` stands after its step: no gate of the page's own is asked (GeneralWorkspace.ConvTurn)
  assert.deepEqual(eventsOf(withCards([{ ...ask, held: "raised" }], [card]), false).map((e) => e.type), ["tool_call", "tool_result", "card"]);
  const done = stepsOf(eventsOf(withCards([{ id: "s:call", k: "tool", name: "mcp__taskuary__ask_owner", status: "completed", output: "his answer: 9-11" }], [{ ...card, status: "approved" }]), false));
  assert.equal(done.find((s) => s.tool).status, "done");
});

test("a card is drawn where its row says it was raised, waiting or settled - nothing places it again", async () => {
  const { withCards } = await import("../src/chatStream.js");
  // one transcript, pass 3: the old page put a card that waited at its turn's foot, and moved it back to its step once settled - a jump at his press
  const steps = [{ id: "s:show", k: "tool", name: "show" }, { id: "s:m1", k: "said", text: "The page is ready." }];
  const card = { id: "r:1", review: 1, after: "s:show" };
  assert.deepEqual(withCards(steps, [{ ...card, status: "pending" }]).map((s) => s.id), ["s:show", "card:r:1", "s:m1"], "while it waits: where it was raised");
  assert.deepEqual(withCards(steps, [{ ...card, status: "approved" }]).map((s) => s.id), ["s:show", "card:r:1", "s:m1"], "settled: the same place");
});

// A TASK'S CHAT FOLLOWS ONLY WHILE HE IS AT ITS BOTTOM, AND NEVER PULLS HIM DOWN ONCE HE SCROLLED UP: the chat's own rule (heldAtEnd, wheelLetsGo,
// followAt, foldHolds), played as the page plays it - his scroll told a beat after it happens, the agent's words streaming in between
const chatView = (high, top) => ({ scrollHeight: high, clientHeight: 600, clientWidth: 700, scrollTop: top, getBoundingClientRect: () => ({ top: 0 }) });
const streaming = { querySelector: () => ({}), querySelectorAll: () => [] }, still = { querySelector: () => null, querySelectorAll: () => [] };
test("scrolled up 30 px, a line streamed in leaves him where he reads; at the bottom it is followed", async () => {
  const { heldAtEnd, followAt, atChatBottom } = await import("../src/chatStream.js");
  const view = chatView(2000, 1400);
  assert.ok(atChatBottom(view)); assert.ok(atChatBottom({ ...view, scrollTop: 1399.4 }), "a fraction of a pixel short is the bottom");
  let held = heldAtEnd(false, { view, was: 1400, own: false });
  view.scrollHeight = 2040;                                                            // ...a line streamed in
  assert.equal(followAt(view, streaming, held, { foot: 2000, wide: 700 }), 1440, "at the bottom: followed to the new end");
  view.scrollTop = 1440; held = heldAtEnd(held, { view, was: 1400, own: false }); assert.ok(held);
  view.scrollTop = 1410; held = heldAtEnd(held, { view, was: 1440, own: true });       // ...he scrolls up 30 px to read the line above
  assert.equal(held, false, "30 px up is not the bottom");
  view.scrollHeight = 2080;
  assert.equal(followAt(view, streaming, held, { foot: 2040, wide: 700 }), null, "the next line does not move him");
  view.scrollTop = 1480; held = heldAtEnd(held, { view, was: 1410, own: true });       // ...and back at the bottom it follows again
  view.scrollHeight = 2120;
  assert.equal(followAt(view, streaming, held, { foot: 2080, wide: 700 }), 1520);
});
test("one notch of his wheel up while the agent streams stops the following at once, before the scroll is told", async () => {
  const { heldAtEnd, followAt, wheelLetsGo } = await import("../src/chatStream.js");
  const view = chatView(2000, 1400);
  let held = heldAtEnd(false, { view, was: 1400, own: false });
  if (wheelLetsGo(view, { deltaY: -100 })) held = false;                               // ...the wheel event: the scroll it makes comes a frame later
  view.scrollTop = 1300; view.scrollHeight = 2040;                                     // ...and in that frame a word is streamed
  assert.equal(followAt(view, streaming, held, { foot: 2000, wide: 700 }), null, "he is not put back at the end");
  held = heldAtEnd(held, { view, was: 1400, own: true }); assert.equal(held, false);
  assert.ok(!wheelLetsGo(view, { deltaY: 100 }), "a wheel down lets go of nothing");
  assert.ok(!wheelLetsGo(chatView(400, 0), { deltaY: -100 }), "nor a wheel up on a chat with nowhere to go: it is still at its bottom");
});
test("what grows a chat with nothing new - a picture sized late, the turn's last paint, the box under it - keeps him at the bottom only if he was", async () => {
  const { followAt, foldHolds } = await import("../src/chatStream.js");
  const last = {}, root = { ...still, querySelectorAll: () => [last] }, view = chatView(2000, 1400);
  view.scrollHeight = 2300;                                                            // ...a picture in the last row got its size
  assert.equal(followAt(view, root, true, { last, foot: 2000, wide: 700 }), 1700, "at the bottom he stays at the bottom");
  assert.equal(followAt(view, root, false, { last, foot: 2000, wide: 700 }), null, "reading above, he is not moved");
  view.clientHeight = 560;                                                             // ...the box under the chat grew a line
  assert.equal(followAt(view, root, true, { last, foot: 2000, wide: 700 }), 1740);
  assert.equal(followAt(view, root, false, { last, foot: 2000, wide: 700 }), null);
  // ...a line he shuts that leaves him at the bottom is held there again; one he opens never, wherever it leaves him
  const at = chatView(1500, 900);
  assert.ok(foldHolds(at, true)); assert.ok(!foldHolds(at, false)); assert.ok(!foldHolds(chatView(1500, 400), true));
});

// THE CHAT FOLLOWS WHAT IS DRAWN AT ITS FOOT (2026-12-03): held at the end of a chat at rest, a card drawn under a short reply was left half under
// the fold - the chat kept the reply's top. Held there, whatever comes at the foot is seen whole; taller than the view, from its top; scrolled
// up to read (not held) the chat is never moved by it
test("held at the foot, what is drawn under it is seen whole, a thing taller than the view from its top", async () => {
  const { endAt, footOf, heldAtEnd } = await import("../src/chatStream.js");
  const reply = { getBoundingClientRect: () => ({ top: 60 + 700 - view.scrollTop }), parentElement: { closest: () => null }, hasAttribute: () => false };
  const root = { querySelector: () => null, querySelectorAll: (q) => (q.includes("act-state") ? [] : [{ hasAttribute: () => false, parentElement: { closest: () => null }, getBoundingClientRect: () => ({ top: 60 }) }, reply]) };
  const view = { scrollTop: 400, clientHeight: 600, scrollHeight: 1000, getBoundingClientRect: () => ({ top: 60 }) };
  const from = footOf(view, Infinity);                          // he stands at the end of a short reply (its top at 700, in view)
  assert.equal(from, 1000);
  view.scrollHeight = 1300;                                     // a card 300 tall drawn under it
  assert.equal(endAt(view, root, from), 700, "the card whole, its foot at the view's foot");
  view.scrollHeight = 1900;                                     // a view 900 tall drawn there instead
  assert.equal(endAt(view, root, from), 992, "its top at the view's top, never carried off it");
  view.scrollTop = 1300 - 600; view.scrollHeight = 1300;        // at the foot itself: held, and the foot is his
  assert.ok(heldAtEnd(false, { view, was: view.scrollTop, own: true }));
  assert.equal(footOf(view, 1), 1300);
  view.scrollTop = 300;
  assert.ok(!heldAtEnd(false, { view, was: 300, own: true }), "scrolled up to read: not held, not moved");
  assert.equal(footOf(view, 1), 1, "and the foot is not his there");
  const working = { ...root, querySelector: () => ({}) };
  view.scrollHeight = 2500;
  assert.equal(endAt(view, working, 1300), 1900, "a turn at work is followed to its last word");
});

// THE REAL-DATA REPLAY, 2026-12-09: held at the foot, a card raised under a run of steps taller than the view stood under the fold - the chat
// held the steps' top and never moved to the card. A card that waits on him is in view as a chat opened on it is (openAt)
test("held at the foot, a card raised under more than the view holds is brought into view", async () => {
  const { endAt, footOf } = await import("../src/chatStream.js");
  const view = { scrollTop: 400, clientHeight: 600, scrollHeight: 1000, getBoundingClientRect: () => ({ top: 60 }) };
  const from = footOf(view, Infinity);                          // he stands at the end
  const card = { closest: () => null, parentElement: { closest: () => null }, getBoundingClientRect: () => ({ top: 60 + 2200 - view.scrollTop, bottom: 60 + 2500 - view.scrollTop }) };
  const root = (cards) => ({ querySelector: () => null, querySelectorAll: (q) => (q.includes("act-state") ? cards : []) });
  view.scrollHeight = 2500;                                     // 1200 of steps, then the card 300 tall under them
  assert.equal(endAt(view, root([card]), from), 1900, "the card whole, its foot at the view's foot");
  assert.equal(endAt(view, root([]), from), 992, "with no card waiting, what is new is shown from its top, as before");
  const inert = { ...card, closest: () => ({}) };
  assert.equal(endAt(view, root([inert]), from), 992, "a tab not shown is not brought forward");
});

// A FINISHED TURN'S LONG DIFF IS FETCHED WHEN HE OPENS IT (chatlog._edit_cut, 2026-12-04: a turn of an AI card's agent rode with the whole file
// before and after each edit): its row carries the counts the server worked out - the same row and words as its whole diff draws, before and after
test("an edit row cut to its counts reads as its whole diff does, and says where its diff comes from", async () => {
  const { editRow } = await import("../src/chatStream.js");
  const old = Array.from({ length: 40 }, (_, i) => `row_${i} = ${i}`).join("\n") + "\n", now = old.replace("row_7 = 7", "row_7 = 70");
  const whole = editRow({ name: "Edit", file: "/w/part.py", edit: { whole: true, parts: [{ old, new: now }] } });
  const cut = editRow({ name: "Edit", file: "/w/part.py", edit: { cut: 900, plus: 1, minus: 1 }, id: "s:a:c2", more: "/api/tasks/1/turns/9/outputs" });
  assert.equal(cut.summary, whole.summary);
  assert.deepEqual([cut.plus, cut.minus, cut.wrote, cut.hunks], [whole.plus, whole.minus, whole.wrote, []]);
  assert.deepEqual([cut.cut, cut.more, cut.id], [true, "/api/tasks/1/turns/9/outputs", "s:a:c2"]);
  const wrote = editRow({ name: "apply_patch", file: "/w/new.py", edit: { cut: 900, plus: 600, minus: 0, wrote: true }, id: "s:a:c1", more: "/x" });
  assert.equal(wrote.summary, "Wrote new.py (+600 −0)");
});

test("a card that waits again never drops under one raised after it (locked rule 10)", async () => {
  const { withCards } = await import("../src/chatStream.js");
  // a recorded walk, 2026-12-06: two post cards pressed; the first waited again for its site's sign-in and stood under the second for four seconds
  const steps = [{ id: "s1", k: "tool" }], ids = (xs) => xs.map((x) => x.id);
  const settled = [{ id: "r:2", status: "approved", after: "s1" }, { id: "r:3", status: "approved", after: "s1" }];
  assert.deepEqual(ids(withCards(steps, settled)), ["s1", "card:r:2", "card:r:3"]);
  const again = [{ id: "r:2", status: "pending", after: "s1" }, { id: "r:3", status: "approved", after: "s1" }];
  assert.deepEqual(ids(withCards(steps, again)), ["s1", "card:r:2", "card:r:3"], "the order raised, whichever of them waits");
  const top = [{ id: "r:1", status: "approved", after: null }, ...again];
  assert.deepEqual(ids(withCards(steps, top)), ["card:r:1", "s1", "card:r:2", "card:r:3"], "one placed before every step stays there");
});

// A TURN'S ANSWER IS ITS OWN WORDS (the owner's ruling, 2026-12-09: the agent's loop runs the turn; its last words are its answer): nothing
// stands in for them - no summary filed beside the turn is read, and a turn's `text` is never drawn beside its rows
test("the agent's words are its turn's rows, drawn once: the copy is all it said, and nothing stands in for a turn that said nothing", async () => {
  const cs = await import("../src/chatStream.js");
  const t = { id: "t:1", kind: "turn", state: "done", text: "The branch is on GitHub.",
    steps: [{ k: "tool", id: "s:1", name: "shell", status: "completed" }, { k: "said", id: "s:2", text: "The branch is on GitHub." }, { k: "said", id: "s:3", text: "Nothing is left." }] };
  assert.equal(cs.saidOf(t), "The branch is on GitHub.\n\nNothing is left.");
  assert.equal(cs.saidOf({ ...t, summary: { did: "Pushed the branch." }, steps: [t.steps[0]] }), "", "a turn that said nothing has no words: a summary filed by an older build is not read");
  assert.equal(cs.answerOf, undefined); assert.equal(cs.onYouTurn, undefined);
  const src = (await import("node:fs")).readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf8");
  assert.doesNotMatch(src, /\bt\.summary\b|nothing_left|on_you/, "the chat reads no turn summary");
});

// ...A TABLE STREAMED IN ROW BY ROW IS DRAWN ONCE, WHOLE (an eval's frames, 2026-12-06: its frame grew 98 -> 134 px as each row came)
test("a turn still writing holds back the table its words end in, and draws it whole once the words go past it or the turn ends", async () => {
  const { tablePieces } = await import("../src/chatStream.js");
  const whole = (t, live) => tablePieces(t, undefined, live).map((x) => x.text).join("");
  const head = "Six months of mail from Erin:\n\n| Month | Mails |\n|---|---|\n| June | 4 |";
  assert.equal(whole(head, true), "Six months of mail from Erin:", "its rows held while the turn writes them");
  assert.equal(whole(`${head}\n| July | 6 |\n`, true), "Six months of mail from Erin:", "the next row too");
  assert.equal(whole(`${head}\n\nThe busiest month was July.`, true), `${head}\n\nThe busiest month was July.`, "the words went past it: whole");
  assert.equal(whole(head, false), head, "the turn ended: whole");
  assert.equal(whole("No table here.", true), "No table here.");
  // ...and the heading over it waits with it: it is the table's title wherever the table goes (the fold, or the words)
  assert.equal(whole("Here it is.\n\n### By month", true), "Here it is.", "a heading the words end in is not drawn until what is under it is known");
  assert.equal(whole("Here it is.\n\n### By month\n\n| Month |", true), "Here it is.");
});

test("a later helper step stays nested across an approval card", async () => {
  const { eventsOf, turnParts } = await import("../src/chatStream.js");
  const [helper, child] = eventsOf([
    { id: "helper-row", k: "tool", name: "Agent", call: "helper-call", args: { description: "Check refunds" }, status: "in_progress" },
    { id: "read-row", k: "tool", name: "Read", parent: "helper-call", args: { file_path: "refunds.py" }, status: "in_progress" },
  ], true);
  const [work, card] = turnParts([helper, { type: "card", id: "approval" }, child], { live: true });
  assert.deepEqual(work.steps.map((step) => [step.id, step.kids.map((kid) => kid.id)]), [["helper-row", ["read-row"]]]);
  assert.equal(card.id, "approval");
});

test("simultaneous calls of the same kind keep separate rows", async () => {
  const { eventsOf, turnParts } = await import("../src/chatStream.js");
  const steps = [{ id: "first", at: 1, end: 3 }, { id: "second", at: 2, end: 4 }].map((step) => ({
    ...step, k: "tool", name: "Read", args: { file_path: `${step.id}.py` }, status: "completed",
  }));
  assert.deepEqual(turnParts(eventsOf(steps, false))[0].steps.map((step) => step.id), ["first", "second"]);
});
