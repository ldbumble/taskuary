// THE TASK PAGE'S LAYOUT: Came from | the one chat (the owner, 2026-11-06: no Close out anywhere), and the work alone - full width - while an agent works
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { CANVAS_ITEM_HEIGHT, chatRoomFloor, SECTIONS, homeSection, liveTerminal, soloTodo, cameFrom, cameChip, judgedMarks, agentStatus, agentWord, reportLine, fromStatus, TAB_MOST, focusOf, fromLine, holderName, mainOf, nextInDrawer, sameWords, sectionFade, waitingOn, workPane } from "../src/taskLayout.js";
import { STAGE, sectionOf } from "../src/stages.js";
import { taskSource } from "./taskSource.mjs";

test("the work column opens the agent or the reply - and what the task is for where the focus named the task", () => {
  assert.equal(workPane({ stage: "agent" }), "agent");
  assert.equal(workPane({ stage: "reply" }), "reply");
  assert.equal(workPane({ stage: "task", kind: "reply", hasSender: true }), "reply", "a reply to somebody opens the reply");
  assert.equal(workPane({ stage: "task", kind: "task", hasSender: true }), "reply");
  assert.equal(workPane({ stage: "task", kind: "coding", hasSender: true }), "agent", "an agent's task opens its plan and start");
  assert.equal(workPane({ stage: "task", kind: "general", hasSender: false }), "agent");
  assert.equal(workPane({ stage: "task", kind: "task", hasSender: false }), "agent", "nobody to answer: the agent half");
  assert.equal(workPane({ stage: "task", kind: "task", codeRun: true }), "reply", "a run of steps has no agent card");
});

// ...and an agent's Result stays open on a task nobody sent, where Stop and save opened an empty Close out under a Result folded to
// two lines (the owner, 2026-10-22: "since it gets crunched down you can not really see the agent report")
test("Stop and save on a task nobody sent keeps its Result the move; a reply, a close or a reply opened by hand make the reply the move", () => {
  assert.equal(workPane({ stage: "reply", kind: "coding", hasSender: false, result: true }), "agent", "nothing in the reply half: the Result");
  assert.equal(workPane({ stage: "reply", kind: "coding", hasSender: true, result: true }), "reply", "a reply is being drafted there");
  assert.equal(workPane({ stage: "reply", kind: "coding", hasSender: false, result: true, replyHas: true }), "reply", "a close, emails, a failed write-up");
  assert.equal(workPane({ stage: "reply", kind: "coding", hasSender: false, result: true, picked: true }), "reply", "the reply opened by hand");
  assert.equal(workPane({ stage: "reply", kind: "coding", hasSender: false, result: false }), "reply", "no Result: nothing to show instead");
});

test("From folds to who and how many", () => {
  assert.equal(fromLine({ sender: { FromName: "Gail Moreno", Channel: "email" }, count: 3 }), "Gail Moreno · 3 messages");
  assert.equal(fromLine({ sender: { FromEmail: "gail@northwind.example" }, count: 1 }), "gail@northwind.example · 1 message");
  assert.equal(fromLine({ sender: { Channel: "whatsapp" }, count: 8 }), "WhatsApp · 8 messages");
  assert.equal(fromLine({ workflow: { title: "Nightly check" } }), "Routine · Nightly check");
  assert.equal(fromLine({ made: "TQ-0007 · made by you 1h ago" }), "TQ-0007 · made by you 1h ago");
});

// FROM LISTS MANY ITEMS, NEWEST ON TOP: a burst of chat lines, a thread with your replies in it - the latest few, then "Show N older"
test("From reads newest on top, the older ones folded behind Show N older", async () => {
  const { fromExpands, fromRows, groupConversations } = await import("../src/taskSources.js");
  const at = (h, m) => `2026-10-21 ${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:00`;
  const burst = [["Ray Colton", 7, 58], ["Gail Moreno", 8, 2], ["Ray Colton", 8, 10], ["Gail Moreno", 8, 14], ["Ray Colton", 8, 15], ["Gail Moreno", 8, 21]]
    .map(([who, h, m], i) => ({ MessageId: i + 1, Channel: "whatsapp", SourceName: "Site ops", FromName: who, SentAt: at(h, m), BodyText: `line ${i + 1}` }));
  const [g] = groupConversations(burst);
  const rows = fromRows(g, 3);
  assert.deepEqual(rows.slice(0, 3).map((r) => r.m.MessageId), [6, 5, 4], "the newest three, newest first");
  assert.equal(rows[3].older, 3, "then how many older");
  assert.match(rows[3].names, /Ray Colton/);
  assert.equal(rows.length, 4, "the opening message is not pinned under a gap any more");
  assert.deepEqual(fromRows(g, 3, true).map((r) => r.m.MessageId), [6, 5, 4, 3, 2, 1], "Show older draws every one, still newest first");
  assert.equal(fromRows({ msgs: g.msgs.slice(0, 4) }, 3).length, 4, "one more than it keeps is drawn, never folded to 'Show 1 older'");
  assert.equal(fromExpands([g]), true);
  // an email thread with your reply in it reads in its order, your line among theirs
  const thread = groupConversations([
    { MessageId: 10, Channel: "email", ConversationId: "c1", Subject: "AP cutover", FromName: "Gail Moreno", SentAt: at(9, 12), BodyText: "Can you confirm?" },
    { MessageId: "review:3", Channel: "email", ConversationId: "c1", Subject: "AP cutover", FromName: "You", Direction: "out", Status: "context", SentAt: at(9, 40), BodyText: "Yes, Monday." },
    { MessageId: 11, Channel: "email", ConversationId: "c1", Subject: "RE: AP cutover", FromName: "Gail Moreno", SentAt: at(10, 5), BodyText: "Thanks!" }]);
  assert.equal(thread.length, 1, "one thread");
  assert.deepEqual(fromRows(thread[0]).map((r) => r.m.who), ["Gail Moreno", "You", "Gail Moreno"]);
  assert.equal(fromExpands(thread), false, "three letters: nothing folded");
});

// THE TASK-VIEW CLEANUP (owner-approved 2026-10-25): the ask said once, and a task handed to a person opens on who it waits on
test("the ask is the message's own words only when they are the same words, spacing aside", () => {
  assert.ok(sameWords("Are we still on\nfor Thursday?","Are we still on  for Thursday? "));
  assert.ok(!sameWords("Confirm the Thursday cutover", "Are we still on for Thursday?"));
  assert.ok(!sameWords("", ""), "no ask is not the body");
});

// THE BOX ON TOP SAYS WHAT IT IS ABOUT (the owner, 2026-11-29: "it's just a bunch of things to look at and nothing stands out"): a task no
// agent worked - a step waiting on a person, a to-do of his own - led with "TQ-0009 · from email" and a kind, and nothing said what it was
test("the box on top always says what the task is about, and where it stands", async () => {
  const { aboutOf } = await import("../src/taskLayout.js");
  // ...no ask, no message: the title is the lead, never an empty box; the lines that say where it stands under it, blanks dropped
  assert.deepEqual(aboutOf({ title: "Gail: schema sign-off", now: ["Waiting on Gail Moreno. Due Nov 26, 2 days late.", "", null] }),
    { lead: "Gail: schema sign-off", said: false, now: ["Waiting on Gail Moreno. Due Nov 26, 2 days late."] });
  // ...a summary in other words than the title leads
  const ask = "Erin wants the August export checked against the bank feed before Thursday.";
  assert.deepEqual(aboutOf({ title: "Month-end close is short", summary: ask }), { lead: ask, said: true, now: [] });
  // ...but the title's own words are read where they stand: the title leads
  assert.equal(aboutOf({ title: "Month-end close is short", summary: "Month-end close is short" }).lead, "Month-end close is short");
  // ...and NEVER THE MAIL'S WORDS (2026-11-30: a forward's note, its signature and its confidentiality notice led the box): a "summary" that
  // is a stretch of what came in gives way to triage's why, one message or many; with no why, the title
  const note = "Adding @Alex Doyle\nPaula Vance\nChief Financial Officer\nPhone: 555-010-2233\nNOTICE: This confidential message is for its recipient only.";
  const why = "Paula's note only adds Alex to a live SFTP-change thread that Gail handles.";
  assert.equal(aboutOf({ title: "SFTP host change", summary: note, why, words: `${note}\n\nFrom: Ray Colton\n...` }).lead, why);
  assert.equal(aboutOf({ title: "SFTP host change", summary: note, words: note }).lead, "SFTP host change");
  // ...and the watch line under that same why says only when it is back
  assert.deepEqual(aboutOf({ title: "SFTP host change", why, words: note,
    now: [[`Watching: ${why.slice(0, -1)} - back when the thread moves`, "Watching - back when the thread moves"]] }).now, ["Watching - back when the thread moves"]);
  assert.deepEqual(aboutOf({ title: "SFTP host change", words: note, now: [["Watching: x - back", "Watching - back"]] }).now, ["Watching: x - back"]);
});

// THE NOTE, NOT ITS SIGNATURE: What came in's line and an open letter lead with what they wrote; the block under it is one press away
test("a mail's note is read without the signature block and the notice under it", async () => {
  const { noteOf, noteLine } = await import("../src/mailNote.js");
  const mail = "Adding @Alex Doyle (mailto:alex@northwind.example)\n\nPaula Vance\nChief Financial Officer\nPhone:\nEmail: paula@northwind.example\n555-010-2233\n\nNOTICE: This confidential message is for its recipient only.";
  assert.equal(noteLine(mail), "Adding @Alex Doyle");
  assert.match(noteOf(mail).tail, /^Paula Vance\nChief Financial Officer[\s\S]*NOTICE/);
  assert.deepEqual(noteOf("Thanks, I will look today.\n-- \nGail Moreno"), { note: "Thanks, I will look today.", tail: "-- \nGail Moreno" });
  // ...a number or an address that is part of a sentence stays in it, and so does a link
  for (const t of ["Send it to:\nerin@vendor.example\nby Friday please.", "The plan is here:\nhttps://docs.example/plan\nPlease review it.", "Call me\n555-010-2233"])
    assert.deepEqual(noteOf(t), { note: t, tail: "" });
});

// THE WHOLE EMAIL (the owner, 2026-12-02): a reply on a two-mail Outlook chain opened from its row as one long text, the quoted From:/Sent:/
// To:/Subject: blocks plain among the words. Drawn by the real component every surface opens it with: the note, then each earlier mail its own
// row under its sender - never the quoted header lines as text
test("the whole email of a reply on an Outlook chain reads as the note over its earlier mails, each its own", async () => {
  const { build } = await import("esbuild"), resolveDir = new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
  const out = await build({ stdin: { resolveDir, loader: "jsx", contents: `
    import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser"; import { WholeMail, wholeOf } from "./src/MailText.jsx";
    export { wholeOf }; export const html = (doc, note) => renderToStaticMarkup(<WholeMail doc={doc} note={note} />);` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", define: { "process.env.NODE_ENV": '"production"' },
    plugins: [{ name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
      b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } }],
    loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
  const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
  const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-whole-"), "whole.mjs"); writeFileSync(f, out.outputFiles[0].text);
  const { html, wholeOf } = await import(pathToFileURL(f).href);
  // /api/messages/<id> for the reply, its Chain as the server splits it (tests/test_api.py pins that split)
  const doc = { MessageId: 7, Channel: "email", Links: [], ReadText: "Thursday works for me. I will send the agenda tonight.\n\nErin Blake\nOperations Lead\n555-010-4400",
    Chain: [{ from: "Gail Moreno", email: "gail@northwind.example", sent: "Thursday, November 19, 2026 3:30 PM", to: "Erin Blake <erin@northwind.example>",
              subject: "RE: Q4 planning review", text: "Could we move the review to Thursday afternoon instead?" },
            { from: "Erin Blake", email: "erin@northwind.example", sent: "Wednesday, November 18, 2026 9:12 AM", to: "Gail Moreno <gail@northwind.example>",
              subject: "Q4 planning review", text: "Here is the draft schedule for the quarter. Comments welcome." }] };
  const got = html(doc, doc.ReadText);
  const rows = got.split("data-tq-chain-mail").slice(1);
  assert.equal(rows.length, 2, got);
  assert.match(rows[0], /Gail Moreno[\s\S]*November 19, 2026 3:30 PM[\s\S]*Could we move the review/);
  assert.match(rows[1], /Erin Blake[\s\S]*November 18, 2026 9:12 AM[\s\S]*Here is the draft schedule/);
  assert.match(got, /^[\s\S]*Thursday works for me[\s\S]*data-tq-chain-mail/, "the note leads, the earlier mails under it");
  assert.doesNotMatch(got, /(From|Sent|Subject):/, "no quoted header line drawn as text");
  // ...and a mail with nothing split off has no chain: its words as they came stand
  assert.equal(wholeOf({ Chain: [] }), null);
});

test("a task waiting on a person says who and when it was due", () => {
  const now = new Date(2026, 9, 25, 9, 0);
  const task = { Status: "waiting", Assignee: "person:erin.blake@northwind.example", DueAt: "2026-10-23" };
  assert.equal(holderName("erin.blake@northwind.example"), "Erin Blake");
  assert.match(waitingOn({ task, now }).line, /^Waiting on Erin Blake\. Due Oct 23, 2 days late\.$/);
  // ...the name their own mail signs with, where the task has it
  assert.equal(waitingOn({ task, now, messages: [{ FromEmail: "Erin.Blake@northwind.example", FromName: "Erin B." }] }).name, "Erin B.");
  assert.equal(waitingOn({ task: { ...task, DueAt: "" }, now }).line, "Waiting on Erin Blake.");
  assert.equal(waitingOn({ task: { ...task, DueAt: "2026-10-30" }, now }).line, "Waiting on Erin Blake. Due Oct 30.");
  assert.equal(waitingOn({ task: { ...task, Status: "open" }, now }), null, "not waiting");
  assert.equal(waitingOn({ task: { ...task, Assignee: "agent:coding" }, now }), null, "an agent is not a person it waits on");
});

// the state matrix (2026-10-28): the Agent tab read "AGENT REPORT" - the report's marker, not what it said
test("a report's line is its Summary, never its AGENT REPORT marker", () => {
  assert.equal(reportLine("AGENT REPORT\nDetermination: Ray has it.\nActions: Read the sheet.\nSummary: Ray has the code."), "Ray has the code.");
  assert.equal(reportLine("AGENT REPORT\nDetermination: Ray has it."), "Ray has it.");
  assert.equal(reportLine("Looked at the sheet."), "Looked at the sheet.");
  assert.equal(reportLine(""), "");
  // a first line ending on a colon carries the line it opens - never "It says:" and nothing (the email walk, 2026-10-29)
  assert.equal(reportLine("AGENT REPORT\nThe vendor page says:\nRegistration closes Friday."), "The vendor page says: Registration closes Friday.");
  assert.equal(reportLine("Summary: It says:"), "Summary: It says:".replace(/^Summary:\s*/, ""));
});

// A "LAST, FIRST" SENDER IS CALLED BY THEIR NAME (the owner's live task, 2026-11-25: Outlook's "Moreno, Gail at Partner Co" read as written,
// and its Trust "Trust Moreno,") - who it came from, the spine's line and the chat's run all read personName
test("an Outlook 'Last, First at Org' sender reads First Last wherever the page names them", async () => {
  const { senderOf } = await import("../src/taskSources.js");
  const m = { Channel: "email", SourceName: "alex@northwind.example", FromName: "Moreno, Gail at Partner Co", FromEmail: "gail@partner.example" };
  assert.equal(cameFrom(m), "Gail Moreno");
  assert.equal(fromLine({ sender: m, count: 2 }), "Gail Moreno · 2 messages");
  assert.equal(senderOf(m), "Gail Moreno");
  assert.equal(waitingOn({ task: { Status: "waiting", Assignee: "person:gail@partner.example" }, messages: [m] })?.name, "Gail Moreno");
});

// THE MESSAGE'S MARKS - how hard, how sensitive - are said in one place, beside who sent it (the owner, 2026-11-25: under the attachments pill)
test("triage's marks on a message: only where not ordinary", () => {
  assert.equal(judgedMarks({ difficulty: "hard", data_class: "sensitive" }), "hard work · sensitive data");
  assert.equal(judgedMarks({ data_class: "sensitive" }), "sensitive data");
  assert.equal(judgedMarks({ difficulty: "standard", data_class: "ordinary" }), "");
  assert.equal(judgedMarks(null), "");
});

// THE MESSAGE BOX IS ALWAYS ON SCREEN UNDER WHAT WAITS ON HIM (the owner, 2026-12-14, a question card on his screen: "and no input box?? what
// happened here"). The live shape, in a window ~520px high: the canvas view held a 340px floor over a chat body 273px tall, and its chat room a
// 240px floor over a guess at the heads above it - the room's foot, the box, stood under the dock's Back / Next; a stranger's task lost it
// under its own trust line too. What is checked is the geometry, never a word: each height said in CSS, read at the body's height
const cssPx = (expr, cqh) => Function(`"use strict"; return (${String(expr).replace(/(-?[\d.]+)cqh/g, (_, n) => `${(n * cqh) / 100}`).replace(/px/g, "")
  .replace(/calc\(/g, "(").replace(/\b(max|min)\(/g, "Math.$1(")})`)();
test("the canvas view is never taller than the chat body it is seen in, and a side-by-side chat fills its section with no floor over it", () => {
  for (const body of [220, 273, 313, 420, 700, 1000]) assert.ok(cssPx(CANVAS_ITEM_HEIGHT, body) <= body + 14, `a ${body}px body: the view ${cssPx(CANVAS_ITEM_HEIGHT, body)}px`);
  assert.equal(chatRoomFloor({ canvas: true, twoUp: true }), 0, "laid side by side, its section's height is known: the room is that height, by flex");
  assert.equal(chatRoomFloor({ canvas: false, twoUp: true }), 0);
  assert.ok(chatRoomFloor({ canvas: true, twoUp: false }), "a stacked page scrolls as a whole: its room keeps a floor");
});
test("in a short chat what stands over the box scrolls in its own room, and the chat gives way before the footer does", () => {
  const css = fs.readFileSync(new URL("../src/generalWorkspace.css", import.meta.url), "utf-8").replace(/\/\*[\s\S]*?\*\//g, "");
  const rule = (sel) => Object.fromEntries((css.match(new RegExp(`(^|\\})\\s*${sel.replace(/[.>*]/g, (c) => `\\${c}`)}\\s*\\{([^}]*)\\}`, "m"))?.[2] || "")
    .split(";").map((d) => d.split(":").map((x) => x.trim())).filter((d) => d[0]));
  assert.match(rule(".tq-aui-footer").flex, /^0 1 /, "the footer may give way"); assert.equal(rule(".tq-aui-footer")["min-height"], "0");
  assert.equal(rule(".tq-aui-footer > *").flex, "none", "the box and its hint keep their height");
  assert.equal(rule(".tq-aui-footer > .tq-aui-over-box")["overflow-y"], "auto", "the no-AI line, his waiting lines: scrolled");
  assert.ok(Number(rule(".tq-aui-thread > .tq-aui-viewport")["flex-shrink"]) >= 100, "the chat over it shrinks first");
  const ws = fs.readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf-8");
  const over = ws.slice(ws.indexOf('className="tq-aui-over-box"'), ws.indexOf("<OneBox root="));
  for (const k of ["<PendingStrip", "{noAi}"]) assert.ok(over.indexOf(k) > 0 && over.indexOf(k) < over.indexOf("</div>\n"), `${k} stands in the room over the box`);
  // ...a stranger's line and its Trust stand together at the top, over the chat and out of the transcript, giving way in a short one (2026-12-24)
  assert.ok(ws.indexOf("<HeldStart") > 0 && ws.indexOf("<HeldStart") < ws.indexOf('className="tq-aui-viewport"'));
  assert.match(fs.readFileSync(new URL("../src/HeldStart.jsx", import.meta.url), "utf-8"), /data-tq-held-start=""[^>]*flex: "0 1 auto"[^>]*overflowY: "auto"/);
});
