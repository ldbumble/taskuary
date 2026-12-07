// LOCKED (tests/contract/LOCK, the owner, 2026-12-06: "all flaws fix like this and then lock"): ONE NAMER. Every step's line comes from what its tool
// is and what it answered (agentSteps.js), never from a count of a guessed kind, on every road - and the server writes no line of its own for a
// call (chatlog.tool_row; tests/test_chatlog.py). The design judge, walk 2, 2026-12-07: Codex's web searches read "searched files 2 times"; HIPAA
// AI read "6 steps - read 2 files" where no file was read; mailbox reads read "searched your mail" on one road and "read your mailbox" on
// another; the server named the same calls again ("Read 2026-06-01", "Ran bakery", "Used owner_memory"). Invented people.
import assert from "node:assert/strict";
import test from "node:test";

import { stepsOf } from "../src/agentSteps.js";
import { eventsOf, foldLine, turnParts } from "../src/chatStream.js";

const call = (id, name, args = {}) => ({ type: "tool_call", name, detail: { tool_call_id: id, args } });
const done = (id, result = "[]") => ({ type: "tool_result", name: id, detail: { tool_call_id: id, result } });
const calls = (name, args, n, between = false) => Array.from({ length: n }, (_, i) => [call(`c${i}`, name, args), done(`c${i}`),
  ...(between ? [{ type: "progress", name: "text", detail: `Step ${i}.` }] : [])]).flat();
const rows = (parts) => parts.filter((p) => p.type === "work").flatMap((p) => p.steps);
const lower = (t) => t.replace(/^[A-Z](?![A-Z])/, (c) => c.toLowerCase());
// ...the fold's words after its count: each must be a row's own line
const told = (parts) => foldLine(parts).replace(/^\d+ steps? - /, "");

// ...TOOLS OF EVERY ROAD: Taskuary's own (by Claude's name and the plain one an API road uses), a CLI's file, web and page tools
const OWN = [["read_mailbox", { who: "Erin Blake" }], ["search_messages", { words: "invoice" }], ["search_knowledge", { text: "lease" }],
  ["read_attachment", {}], ["calendar", {}], ["owner_memory", {}], ["person", { name: "Gail Moreno" }], ["run_system", { type: "Payworth" }]];
const CLI = [["Read", { file_path: "C:/work/plans.md" }], ["WebSearch", { query: "printer prices" }], ["WebFetch", { url: "https://vendor.example/cards" }],
  ["Grep", { pattern: "total" }], ["Edit", { file_path: "C:/work/totals.py" }]];
const ROADS = [...OWN.flatMap(([t, a]) => [[`mcp__taskuary__${t}`, a], [t, a]]), ...CLI];

test("a tool's calls, one or many, in a row or apart, are said by that tool's own line - never a guessed kind's word", () => {
  for (const [name, args] of ROADS) {
    const [one] = rows(turnParts(calls(name, args, 1))), own = lower(one.summary);
    for (const between of [false, true]) {
      const parts = turnParts(calls(name, args, 3, between)), rs = rows(parts);
      // ...every row of it reads as one call of it reads - its own words; calls merged in a row are that tool's own count of what it read
      for (const r of rs.filter((x) => !x.n)) assert.equal(r.summary, one.summary, `${name}: a row of it`);
      for (const r of rs.filter((x) => x.n && x.kind === "mail")) assert.ok(r.summary.startsWith(one.summary.replace(/ for .*$/, "")), `${name}: "${r.summary}"`);
      assert.ok(told(parts).startsWith(lower(rs[0].summary)) || told(parts).startsWith(own), `${name}${between ? ", apart" : ""}: the fold said "${told(parts)}"`);
      // ...and nothing the old kind words said ("searched files 2 times", "read 2 files", "searched your mail") unless the tool itself says it
      for (const bad of [/searched files \d+ times/, /\b\d+ files\b/, /searched your mail/].filter((re) => !re.test(own)))
        assert.doesNotMatch(told(parts), bad, `${name}: a guessed kind's word`);
    }
  }
});

test("calls of different tools never merge under one kind's word", () => {
  // ...his documents searched, then an attachment read: two tools, two lines - never "Read 2 files"
  const mixed = turnParts([call("a", "mcp__taskuary__search_knowledge", { text: "lease" }), done("a"), call("b", "mcp__taskuary__read_attachment"), done("b")]);
  assert.deepEqual(rows(mixed).map((r) => r.summary), ["Searched your documents for 'lease'", "Read an attachment"]);
  assert.doesNotMatch(foldLine(mixed), /files?\b/);
  // ...a mailbox read and a mail search in a row: each by its own tool
  const mail = turnParts([call("a", "mcp__taskuary__read_mailbox", { who: "Erin Blake" }), done("a"), call("b", "mcp__taskuary__search_messages", { words: "invoice" }), done("b")]);
  assert.deepEqual(rows(mail).map((r) => r.summary.replace(/ \(\d+ results?\)$/, "")), ["Read your mailbox for 'Erin Blake'", "Searched your mail for 'invoice'"]);
});

test("an agent's own titles for its calls are the line, whatever coarse kind its road gives them (Codex's web searches)", () => {
  // ...as the chat stores an ACP agent's calls: its title, and the road's kind for it ("search" for a web search as for a grep)
  const st = (id, title) => ({ id, k: "tool", name: "", title, tool_kind: "search", status: "completed", output: "" });
  const parts = turnParts(eventsOf([st("s:1", "Searching the web for printer prices"), st("s:2", "Searching the web for card stock")], false));
  assert.deepEqual(rows(parts).map((r) => r.summary), ["Searching the web for printer prices", "Searching the web for card stock"]);
  assert.equal(foldLine(parts), "2 steps - searching the web for printer prices, searching the web for card stock");
});

test("a shell command is counted as a command, never quoted, and never anything else", () => {
  const parts = turnParts([...calls("Bash", { command: "$p = '..\\..\\attachments'; ls $p" }, 2, true)]);
  assert.equal(foldLine(parts), "2 steps - ran 2 commands");
  assert.equal(stepsOf([call("x", "Bash", { command: "ls" }), done("x", "a.txt")])[0].status, "done");
});
