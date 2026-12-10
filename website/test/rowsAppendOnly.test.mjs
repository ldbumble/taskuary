// THE CHAT ONLY GROWS AT ITS FOOT - THE ROWS OF A TURN, BY CONSTRUCTION (locked rule 10: "Nothing drawn in the chat ever disappears, hides or
// moves by itself"; the design judge, 2026-12-07, on a recorded walk: a second `propose` of one message stood as a row "asked for your yes" over
// the card it was held at, was refused after his press and taken out of the rows - the card moved up 26 px; a table drawn as it streamed was
// folded away at the turn's end). Every shape a session takes - a refused call, a retried one, parallel calls under a hold, a table streamed
// beside a view, a compacted session - on both roads (a CLI's log, ACP's statuses), event by event through the one mapper the chat draws with
// (chatStream: turnSteps -> withCards -> eventsOf -> turnParts -> foldShown -> calmParts): the rows drawn after event n are the FIRST rows
// drawn after event n+1, same ids, same order. Nothing comes out, nothing goes in above. Locked: tests/contract/LOCK. Invented people.
import test from "node:test";
import assert from "node:assert/strict";
import * as cs from "../src/chatStream.js";

const rowsOf = (t, cards, live, chat = true) => {
  const base = cs.turnParts(cs.eventsOf(cs.withCards(cs.turnSteps(t), cards), live), { live });
  const parts = (cs.calmParts || ((p) => p))(cs.foldShown(base, "", live).parts, live, chat);
  return parts.flatMap((p) => (p.type === "work" ? p.steps.flatMap((s) => [s.id, ...(s.kids || []).map((k) => k.id)]) : p.type === "said" ? (String(p.text || "").trim() ? [p.id] : []) : [p.id]));
};
// ...a session as the server keeps it: each event appends a row or changes one in place (chatlog.step, chatlog.put) - never anything else
const play = (events, road) => {
  const steps = [], cards = [], frames = [];
  let live = true;
  for (const [op, id, a = {}] of events) {
    const at = steps.findIndex((s) => s.id === id);
    if (op === "call") steps.push({ k: "tool", id, name: a.name, args: a.args || {}, ...(road === "acp" ? { status: "pending" } : {}) });
    else if (op === "answer") steps[at] = { ...steps[at], output: a.output ?? "ok", ...(a.failed ? { status: "failed" } : road === "acp" ? { status: "completed" } : {}), ...(a.edit ? { edit: a.edit, file: a.file } : {}) };
    else if (op === "said") { if (at < 0) steps.push({ k: "said", id, text: a.text }); else steps[at] = { ...steps[at], text: a.text }; }
    else if (op === "note") { if (at < 0) steps.push({ k: a.k, id, ...a }); else steps[at] = { ...steps[at], ...a }; }
    else if (op === "card") cards.push({ id, review: a.review, status: "pending", after: steps.at(-1)?.id ?? null });
    else if (op === "press") cards[cards.findIndex((c) => c.id === id)].status = a.status || "approved";
    else if (op === "end") live = false;
    frames.push({ op: `${op} ${id || ""}`.trim(), ids: rowsOf({ id: "t1", steps: steps.map((s) => ({ ...s })) }, cards.map((c) => ({ ...c })), live) });
  }
  return frames;
};
const call = (id, name, args) => ["call", id, { name, args }], ok = (id, output = "ok", more = {}) => ["answer", id, { output, ...more }], bad = (id, output) => ["answer", id, { output, failed: true }];
const no = (id, why) => ok(id, JSON.stringify({ ok: false, not_done: why }));
// ...words as they stream: the row's text grows, a few characters a push
const stream = (id, text, n = 9) => Array.from({ length: Math.ceil(text.length / n) }, (_, i) => ["said", id, { text: text.slice(0, (i + 1) * n) }]);
const P = "mcp__taskuary__propose", SHOW = "mcp__taskuary__show", MARK = (await import("../src/viewSpec.js")).MARK;
const view = { title: "Overdue invoices", root: "t", elements: { t: { type: "table", props: { columns: ["Vendor", "Days late"], rows: [["Payworth", 41], ["Trainly", 12]] } } } };
const shown = (id) => [call(id, SHOW, view), ok(id, `Shown in the owner's chat. ${MARK}${JSON.stringify(view)}`)];
const TABLE = "| Vendor | Days late |\n|---|---|\n| Payworth | 41 |\n| Trainly | 12 |";
const email = { kind: "email", to: ["gail@vendor.example"], subject: "Invoice 1001", text: "Hi Gail" };

const SHAPES = {
  "a refused call, fixed at once": [call("p1", P, { kind: "system" }), no("p1", "run_tool needs type"), call("p2", P, email), ["card", "r:1", { review: 1 }], ["press", "r:1"], ok("p2", '{"ok": true}'),
    call("v0", SHOW, { title: "Payroll", root: "t", elements: { t: { type: "table" } } }), bad("v0", "elements.t.props.rows must be a list"), ...shown("v1"), ...stream("m1", "Sent, and laid out."), ["end"]],
  "a retried call": [call("b1", "Bash", { command: "npm test" }), bad("b1", "exit 1"), call("r1", "Read", { file_path: "/w/notes.md" }), ok("r1"), call("b2", "Bash", { command: "npm test" }), ok("b2"),
    call("w1", "Write", { file_path: "/w/out.md", content: "a" }), bad("w1", "File has not been read yet"), call("r2", "Read", { file_path: "/w/out.md" }), ok("r2"),
    call("w2", "Write", { file_path: "/w/out.md", content: "a" }), ok("w2", "written", { edit: { parts: [{ old: "", new: "a" }] }, file: "/w/out.md" }), ...stream("m1", "Tests pass."), ["end"]],
  "parallel calls under a hold, the second refused at his press": [...shown("v1"), call("p1", P, email), call("p2", P, { kind: "system" }), ["card", "r:1", { review: 1 }],
    ["press", "r:1"], ok("p1", '{"ok": true}'), no("p2", "run_tool needs type"), ...stream("m1", "The chaser went to Gail."), ["end"]],
  "parallel calls under a hold, the second run at his press": [call("p1", P, email), call("s1", "mcp__taskuary__search_messages", { words: "invoice 1001" }), call("b1", "Bash", { command: "git status" }),
    ["card", "r:1", { review: 1 }], ["press", "r:1"], ok("p1", '{"ok": true}'), ok("s1", "[]"), ok("b1"), call("p3", P, { kind: "reply", text: "Thanks" }), ["card", "r:2", { review: 2 }],
    ["press", "r:2", { status: "rejected" }], ok("p3", '{"ok": false, "not_done": "he dismissed it"}'), ["end"]],
  "a table streamed before its view, and again after it": [...stream("m1", `Here is who is late:\n\n### Late\n\n${TABLE}\n\nPayworth first.`), ...shown("v1"),
    ...stream("m2", `### The same, again\n\n${TABLE}\n\nI can chase Payworth.\n\n| Next | When |\n|---|---|\n| Chase | Monday |`), ["end"]],
  "a compacted session, resumed": [call("r1", "Read", { file_path: "/w/a.md" }), ok("r1"), ...stream("m1", "Reading on."), ["note", "c1", { k: "compact", text: "Compacted the conversation", status: "in_progress" }],
    ["note", "c1", { k: "compact", status: "completed" }], call("r2", "Read", { file_path: "/w/b.md" }), ok("r2"), call("g1", "Grep", { pattern: "late" }), call("g2", "Grep", { pattern: "overdue" }), ok("g2"), ok("g1"),
    ["note", "e1", { k: "error", text: "The provider refused." }], ...stream("m2", "Done."), ["end"]],
};

for (const road of ["log", "acp"]) for (const [name, events] of Object.entries(SHAPES))
  test(`${road}: ${name} - every row drawn stays where it is, and what is new comes under it`, () => {
    const frames = play(events, road);
    assert.ok(frames.at(-1).ids.length > 1, "it draws rows");
    frames.slice(1).forEach((f, i) => assert.deepEqual(f.ids.slice(0, frames[i].ids.length), frames[i].ids,
      `after "${f.op}" (event ${i + 2}): the rows drawn before it are no longer the first rows - was [${frames[i].ids}], now [${f.ids}]`));
  });

// ...and what a row that stays SAYS is true: held while the card waits, never done before his press; not run once refused, never the act as made
test("a call still open under a waiting card reads held, the card's own call reads as what it raised; refused after the press it reads not run", async () => {
  const { stepsOf, HELD_SAY } = await import("../src/agentSteps.js");
  const steps = [{ k: "tool", id: "p1", name: P, args: email }, { k: "tool", id: "p2", name: P, args: { kind: "system" } }, { k: "tool", id: "b1", name: "Bash", args: { command: "git status" } }];
  const said = (ss, status) => stepsOf(cs.eventsOf(cs.withCards(ss, [{ id: "r:1", review: 1, status, after: "b1" }]), true)).map((s) => [s.id, s.status, s.summary]);
  assert.deepEqual(said(steps.map((x, i) => ({ ...x, held: i ? "held" : "raised" })), "pending"), [["p1", "done", "Drafted an email"], ["p2", "held", HELD_SAY], ["b1", "held", HELD_SAY]]);
  const after = [{ ...steps[0], output: '{"ok": true}' }, { ...steps[1], output: '{"ok": false, "not_done": "run_tool needs type"}' }, steps[2]];
  assert.deepEqual(said(after, "approved"), [["p1", "done", "Drafted an email"], ["p2", "refused", "Asking for your yes"], ["b1", "running", "Ran git status"]]);
  assert.match(cs.foldLine(cs.turnParts(cs.eventsOf(after, false))), /^3 steps - drafted an email, 1 not run, /, "the fold's line never says a refused call asked");
});
