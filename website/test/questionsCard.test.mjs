// THE AGENT'S QUESTIONS ARE ONE CARD (the owner, 2026-11-26: an agent that interviews him asks on one card, answered together with one press):
// the one review card every other kind is drawn by, a field a question - a pick where the agent gave choices, a line to type in always - one
// press that sends every answer, and, pressed, the same card showing what he answered. Invented bakery.
import test from "node:test";
import assert from "node:assert/strict";
import { answeredAny, answerLine, answersFor, answersOf, askedCard, askedOpen, askFields, asksOf } from "../src/questionsCard.js";
import { outcomeOf, proposalPresentation, reviewText } from "../src/reviewProposal.js";

const P = { action: "questions", title: "Before I build the site", questions: [{ question: "Who is the site for?" },
  { question: "Which pages?", choices: ["Home, Menu, Contact", "One page"] }, { question: "What tone?", choices: ["Warm", "Plain"] }] };
const rv = (over = {}) => ({ ReviewId: 12, TaskId: 7, Kind: "action", Status: "pending", CreatedAt: "2026-11-26 09:00:00", Reason: "Before I build the site",
  DraftText: JSON.stringify(P), ...over });
const pressed = rv({ Status: "approved", FinalText: JSON.stringify({ ...P, result: { answers: [{ question: "Who is the site for?", answer: "Locals" },
  { question: "Which pages?", answer: "One page" }, { question: "What tone?", answer: "" }] } }) });

test("its data is its questions: a field each, his answers by place, and only what he typed goes", () => {
  assert.deepEqual(asksOf(P).map((q) => q.choices.length), [0, 2, 2]);
  assert.deepEqual(asksOf({ action: "run_tool", questions: P.questions }), [], "only a questions card has any");
  const got = [], fs = askFields(P, ["Locals"], (i, v) => got.push([i, v]));
  assert.deepEqual(fs.map((f) => [f.type, f.label, f.value, f.editable]), [["ask", "Who is the site for?", "Locals", true], ["ask", "Which pages?", "", true], ["ask", "What tone?", "", true]]);
  fs[1].onChange("One page"); assert.deepEqual(got, [[1, "One page"]]);
  assert.equal(askFields(P, ["Locals"])[0].editable, false, "pressed: read-only");
  assert.deepEqual(answersFor(P, [" Locals ", undefined]), ["Locals", "", ""]);
  assert.equal(answeredAny(["", "  "]), false); assert.equal(answeredAny(["", "Warm"]), true);
  assert.deepEqual(answersOf(JSON.parse(pressed.FinalText)), ["Locals", "One page", ""]);
});

test("it reads as a card of questions - its heading, one press named for what it does - never its JSON in a box", () => {
  const p = proposalPresentation(rv());
  assert.equal(p.lead, "Before I build the site"); assert.equal(p.approveLabel, "Send answers"); assert.equal(p.asks.length, 3);
  assert.match(p.leadWhy, /^3 questions/); assert.equal(p.bare, true); assert.equal(reviewText(rv()), "");
  assert.equal(proposalPresentation(rv({ DraftText: JSON.stringify({ ...P, title: "" }) })).lead, "The agent has a few questions");
  // ...one question is one question (walk 35: a lone question stood under "The agent has a few questions") - asked in words or on the tool
  assert.equal(proposalPresentation(rv({ DraftText: JSON.stringify(askedCard([{ text: "What is the new window?" }])) })).lead, "The agent has a question");
  assert.deepEqual([outcomeOf(pressed).mark, outcomeOf(pressed).label], ["approved", "✓ Answered"]);
});

const AXIOS = { name: "axios", setup(b) { b.onResolve({ filter: /^axios$/ }, () => ({ path: "axios", namespace: "stub" }));
  b.onLoad({ filter: /.*/, namespace: "stub" }, () => ({ loader: "js", contents: "const a = { get: async () => ({ data: {} }), post: async () => ({ data: {} }), put: async () => ({ data: {} }), interceptors: { request: { use() {} }, response: { use() {} } }, defaults: { headers: { common: {} } } }; export default { ...a, create: () => a };" })); } };
const page = async () => {
  const hold = setInterval(() => {}, 1000);
  try {
    const { build } = await import("esbuild");
    const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
      import React from "react"; import { renderToStaticMarkup } from "react-dom/server.browser";
      import ReviewDecision, { AskedCard } from "./src/ReviewDecision.jsx"; import PassedCard from "./src/PassedCard.jsx";
      export const waiting = (r) => renderToStaticMarkup(<ReviewDecision review={r} onChanged={() => {}} />);
      export const asked = (qs, onAnswer) => renderToStaticMarkup(<AskedCard qs={qs} onAnswer={onAnswer} />);
      export const settled = (r) => renderToStaticMarkup(<PassedCard reviews={[r]} />);` },
      bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", plugins: [AXIOS], define: { "process.env.NODE_ENV": '"production"' },
      loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
    const { writeFileSync } = await import("node:fs"), { join } = await import("node:path"), { pathToFileURL } = await import("node:url");
    const f = join((await import("../browser/tempdirs.mjs")).ownTemp("tq-asks-"), "page.mjs"); writeFileSync(f, out.outputFiles[0].text);
    return import(pathToFileURL(f).href);
  } finally { clearInterval(hold); }
};

// ...A QUESTION WITH NO CHOICES IS THE QUESTION ALONE (the owner, 2026-11-29: "we don't need the line or the button over here since you have to
// write prompt to move on .. it should just be question in card (unless there is multiple choice where they can choose answer)"): his answer
// is his line in the chat's box. Send answers only where every question has choices - the picks alone answer the card
test("drawn by the one review card: every question on it, a pick per choice, no line to type in - Send answers only where picks answer it all", async () => {
  const { waiting, settled } = await page(), html = waiting(rv());
  assert.equal((html.match(/data-tq-review-card=/g) || []).length, 1, "one card");
  assert.match(html, /data-tq-review-kind="questions"/);
  assert.deepEqual([...html.matchAll(/data-tq-ask-question="">([^<]*)</g)].map((m) => m[1]), P.questions.map((q) => q.question));
  assert.deepEqual([...html.matchAll(/data-tq-ask-choice="([^"]*)"/g)].map((m) => m[1]), ["Home, Menu, Contact", "One page", "Warm", "Plain"]);
  assert.doesNotMatch(html, /data-tq-ask-line=|<input|<textarea/, "no answer line: his answer is his line in the chat");
  assert.doesNotMatch(html, /data-tq-press="approve"/, "a question with no choices on it: the box answers the card, no Send of its own");
  // ...and never tells him where to type (the owner, 2026-12-14: "Any question should not say fill out box no?"): the chat's box is the answer's place
  assert.doesNotMatch(html, /data-tq-ask-box-hint|message box|box below/, "no line telling him to fill out a box");
  assert.match(html, /data-tq-press="reject"[^>]*>Dismiss</, "his no, as on every action card");
  assert.doesNotMatch(html, /&quot;action&quot;|data-tq-draft-box=""(?![^>]*display:none)/, "its JSON is never a box of words");
  const free = waiting(rv({ DraftText: JSON.stringify({ action: "questions", questions: [{ question: "Which vendors go in the summary?" }] }) }));
  assert.deepEqual([...free.matchAll(/data-tq-ask-question="">([^<]*)</g)].map((m) => m[1]), ["Which vendors go in the summary?"]);
  assert.doesNotMatch(free, /data-tq-ask-line=|data-tq-ask-choice=|data-tq-press="approve"|<input|<textarea/, "the question alone");
  const picks = waiting(rv({ DraftText: JSON.stringify({ action: "questions", questions: P.questions.slice(1) }) }));
  assert.deepEqual([...picks.matchAll(/data-tq-ask-choice="([^"]*)"/g)].map((m) => m[1]), ["Home, Menu, Contact", "One page", "Warm", "Plain"]);
  assert.doesNotMatch(picks, /data-tq-press="approve"|Send answers/, "every question has choices: his click on one is the press, no Send to draw");
  assert.match(picks, /data-tq-press="reject"[^>]*>Dismiss</, "Dismiss stays while it waits");
  const after = settled(pressed);
  assert.match(after, /data-tq-pressed="approved"[^>]*>✓ Answered</);
  // ...SETTLED, EVERY CHOICE IT HAD, GREYED, THE ONE HE PICKED MARKED (the owner, 2026-12-04: "keep the options that were there just gray them out")
  assert.deepEqual([...after.matchAll(/data-tq-ask-answer=""[^>]*>([^<]*)</g)].map((m) => m[1]), ["Locals", "No answer"]);
  assert.deepEqual([...after.matchAll(/data-tq-ask-choice="([^"]*)"/g)].map((m) => m[1]), ["Home, Menu, Contact", "One page", "Warm", "Plain"], "every choice stays");
  assert.deepEqual([...after.matchAll(/<button[^>]*disabled=""[^>]*aria-pressed="(true|false)"[^>]*data-tq-ask-choice="([^"]*)"/g)].map((m) => [m[2], m[1]]),
    [["Home, Menu, Contact", "false"], ["One page", "true"], ["Warm", "false"], ["Plain", "false"]], "all greyed, the picked one marked");
  assert.doesNotMatch(after, /<textarea|<button(?![^>]*disabled="")/, "nothing left to press or type");
});

// THE ONE QUESTION ITS TOOL ASKED IS THE SAME CARD (the owner, 2026-11-27: a routine's agent asked "what idea?" and his chat drew a plain line -
// "shouldn't all questions if possible be a card? Like survey question"): the turn's asked questions (chatlog.asked_in) drawn by the one review
// card, a pick per choice and a line of his own, its press his answer as the line the agent hears - and, answered, it stays with his words.
const ONE = [{ request_id: "r1", text: "Which idea should the posts be about?", choices: ["Skip today"], open: true, answer: "" }];
test("a question asked in words is the questions card, answered as one line, and stays answered with his words", async () => {
  assert.deepEqual(askedCard(ONE), { action: "questions", questions: [{ question: "Which idea should the posts be about?", choices: ["Skip today"] }] });
  assert.equal(askedOpen(ONE), true); assert.equal(askedOpen([{ ...ONE[0], open: false }]), false);
  assert.equal(answerLine(ONE, [" Approvals that wait "]), "Approvals that wait", "one question: his answer alone");
  assert.equal(answerLine([...ONE, { ...ONE[0], request_id: "r2", text: "Which network first?" }], ["Approvals", "LinkedIn"]), "1. Approvals\n2. LinkedIn");
  const { asked } = await page(), html = asked(ONE, async () => {});
  assert.equal((html.match(/data-tq-review-card=/g) || []).length, 1, "one card");
  assert.match(html, /data-tq-review-kind="questions"/);
  assert.deepEqual([...html.matchAll(/data-tq-ask-question="">([^<]*)</g)].map((m) => m[1]), ["Which idea should the posts be about?"]);
  assert.deepEqual([...html.matchAll(/data-tq-ask-choice="([^"]*)"/g)].map((m) => m[1]), ["Skip today"]);
  assert.doesNotMatch(html, /data-tq-ask-line=|<input|<textarea/, "his own words go in the chat's box");
  assert.doesNotMatch(html, /data-tq-press="approve"|Send answer/, "a pick is its press: no Send");
  // ...asked with no choices: the question alone - no line, no press - the box is where he answers
  const free = asked([{ ...ONE[0], choices: [] }], async () => {});
  assert.deepEqual([...free.matchAll(/data-tq-ask-question="">([^<]*)</g)].map((m) => m[1]), ["Which idea should the posts be about?"]);
  assert.doesNotMatch(free, /data-tq-ask-line=|data-tq-ask-choice=|data-tq-press=|<input|<textarea/, "the question alone");
  const done = asked([{ ...ONE[0], open: false, answer: "Approvals that wait" }], null);
  assert.equal((done.match(/data-tq-pressed="approved"[^>]*>✓ Answered</g) || []).length, 1, "its one result mark, where every card has it");
  // ...HIS WORDS ARE HIS LINE IN THE CHAT, NEVER DRAWN A SECOND TIME ON THE CARD (walk 28 Q1: in "✓ Answered" and again as his "You" line; a
  // line that is taken away breaks locked rule 10, so the card is what stops repeating them): the question stays
  assert.doesNotMatch(done, /data-tq-ask-answer=|Approvals that wait/, "the answer is not restated");
  assert.deepEqual([...done.matchAll(/data-tq-ask-question="">([^<]*)</g)].map((m) => m[1]), ["Which idea should the posts be about?"]);
  assert.deepEqual([...done.matchAll(/<button[^>]*disabled=""[^>]*data-tq-ask-choice="([^"]*)"/g)].map((m) => m[1]), ["Skip today"], "its choice stays, greyed");
  assert.doesNotMatch(done, /data-tq-kept-press="approve"|data-tq-kept-took/, "no Send it never drew, and nothing marked a second time");
  assert.doesNotMatch(done, /<textarea|<button(?![^>]*disabled="")|data-tq-press=/, "nothing left to press or type");
});

test("his line in the box carries the picks he made on a card it answers, each to its own question, once", async () => {
  const { heldPick, withPicks } = await import("../src/questionsCard.js");
  const qs = [{ request_id: "q1", target: "q11", text: "Which vendors?", choices: [], open: true }, { request_id: "q2", target: "q12", text: "How long?", choices: ["One page", "Three"], open: true }];
  const says = (q = qs) => withPicks(q, "Payworth only").text;
  assert.equal(says(), "Payworth only", "nothing picked: his line as he typed it");
  heldPick("q12", "One page");
  assert.equal(says(), "1. Payworth only\n2. One page");
  assert.equal(says([{ ...qs[1], target: "q99" }]), "Payworth only", "the same words asked on another task take none of it");
  const { text, taken } = withPicks(qs, "Payworth only"); assert.equal(says(), text, "one that did not go sends them again");
  taken(); assert.equal(says(), "Payworth only", "the pick went with that line, once");
  heldPick("q12", "Three"); heldPick("q12", "");
  assert.equal(says(), "Payworth only", "a pick let go goes nowhere");
  heldPick("q11", "All"); heldPick("q12", "Three");
  assert.equal(says(), "1. All\n2. Three\nPayworth only", "every question picked: his own words go too"); withPicks(qs, "").taken();
});

test("a questions card answered by his line in the chat says Answered once, where every card says it, and does not repeat his words", async () => {
  const { settled } = await page();
  const was = JSON.parse(pressed.FinalText), html = settled({ ...pressed, FinalText: JSON.stringify({ ...was, result: { ...was.result, by_line: true } }) });
  assert.equal((html.match(/data-tq-pressed="approved"[^>]*>✓ Answered</g) || []).length, 1, "one result mark"); assert.doesNotMatch(html, /data-tq-ask-answer=/);
  assert.doesNotMatch(html, /data-tq-ask-said=/, "never a tick on each question as well");
});

test("his own words are his line in the chat's box: no own-words choice and no box on the card", async () => {
  // ...the owner, 2026-12-14, of the choice that opened a second box on the card: "just remove it, it's confusing, we have box on bottom anyway"
  const { waiting } = await page();
  const Q = { action: "questions", questions: [{ question: "Build it as planned?", choices: ["Yes, build it"], other: "Change something first" }] };
  const [q] = asksOf(Q);
  assert.equal(q.other, undefined, "a saved card's own-words choice is not carried");
  assert.equal(askFields(Q, [])[0].other, undefined);
  assert.deepEqual(answersFor(Q, [" Yes, build it "]), ["Yes, build it"]);
  const html = waiting(rv({ DraftText: JSON.stringify(Q) }));
  assert.deepEqual([...html.matchAll(/data-tq-ask-choice="([^"]*)"/g)].map((m) => m[1]), ["Yes, build it"], "its real choices only");
  assert.doesNotMatch(html, /Change something first|data-tq-ask-own=|<textarea|<input/, "no own-words row, no box of its own");
});

test("its choices are one a row, full width - never wrapped chips", async () => {
  // ...the owner, 2026-11-30: "you should layout options 1. 2. 3 in row after row instead of haphazardly" - and 2026-12-12, C's 56px rows for a
  // question ("C for questions is the best though.."): a row each, in order, no numbers drawn
  const { waiting } = await page();
  const Q = { action: "questions", questions: [{ question: "Which pages?", choices: ["Home, Menu, Contact", "One page"], other: "Something else" },
    { question: "What tone?", choices: ["Warm", "Plain"] }] };
  const html = waiting(rv({ DraftText: JSON.stringify(Q) }));
  assert.equal((html.match(/data-tq-picks-rows=/g) || []).length, 2, "one list of rows a question");
  assert.deepEqual([...html.matchAll(/class="[^"]*\btq-pick\b[^"]*"[^>]*data-tq-ask-choice="([^"]*)"/g)].map((m) => m[1]),
    ["Home, Menu, Contact", "One page", "Warm", "Plain"], "a row each, in each question's own list");
});

// HIS CLICK ON A CHOICE IS THE PRESS (the owner, 2026-12-04, over an answered card with "✓ Send answers" and "✓ Answered" both green: "let's
// remove Send answers unless it's text. Click on multiple choice options should be considered press"): one rule for both cards
// (questionsCard.picker) - the click that answers the card sends it, once; Send only where he has to type; settled, one mark
test("a click on a choice of a one-question card sends it at once, and a second click after it went does nothing", async () => {
  const { picker } = await import("../src/questionsCard.js");
  const Q = { action: "questions", questions: [{ question: "Is the skill imported?", choices: ["Skill imported", "I need help importing it"] }] };
  const sent = [], { pick } = picker();
  assert.deepEqual(pick(Q, [], 0, "Skill imported", (a) => sent.push(a)), ["Skill imported"]);
  assert.deepEqual(sent, [["Skill imported"]], "the click is the press: sent once, with his pick");
  pick(Q, ["Skill imported"], 0, "I need help importing it", (a) => sent.push(a));
  assert.equal(sent.length, 1, "a second click after it went sends nothing");
  // ...a press that failed is pressed again by his next click
  const again = picker(), tries = [];
  again.pick(Q, [], 0, "Skill imported", (a) => tries.push(a)); again.again(); again.pick(Q, [], 0, "Skill imported", (a) => tries.push(a));
  assert.equal(tries.length, 2);
});

test("a two-question card records the first pick and sends both on the second, once", async () => {
  const { picker } = await import("../src/questionsCard.js");
  const Q = { action: "questions", questions: [{ question: "Which day?", choices: ["Tuesday", "Thursday"] }, { question: "How long?", choices: ["30 min", "1 hour"] }] };
  const sent = [], { pick } = picker(), go = (a) => sent.push(a);
  let a = pick(Q, [], 1, "1 hour", go);
  assert.deepEqual(sent, [], "one question still open: the pick is recorded, nothing sent");
  a = pick(Q, a, 1, "30 min", go); assert.deepEqual(sent, [], "changing it sends nothing either");
  a = pick(Q, a, 0, "Thursday", go);
  assert.deepEqual(sent, [["Thursday", "30 min"]], "the click that leaves none unanswered sends all together");
  pick(Q, a, 0, "Tuesday", go); assert.equal(sent.length, 1);
  // ...a card with a question the box answers (no choices) is never sent by a pick: his line in the box answers it
  const free = { action: "questions", questions: [{ question: "Which vendors?" }, { question: "How long?", choices: ["30 min"] }] }, none = [];
  picker().pick(free, ["Payworth"], 1, "30 min", (x) => none.push(x)); assert.deepEqual(none, []);
});

test("a pick card never draws a Send: a click is its press, the chat's box the rest", async () => {
  const { picker, pickSends } = await import("../src/questionsCard.js"), { waiting } = await page();
  const Q = { action: "questions", questions: [{ question: "Build it as planned?", choices: ["Yes, build it", "Not yet"] }] };
  const sent = [];
  picker().pick(Q, [], 0, "Yes, build it", (a) => sent.push(a));
  assert.deepEqual(sent, [["Yes, build it"]], "his click sends it");
  assert.ok(!pickSends(Q, []));
  const card = (ans, id) => waiting(rv({ ReviewId: id, DraftText: JSON.stringify(Q), OwnerEdit: ans ? JSON.stringify({ answers: ans }) : null }));
  assert.doesNotMatch(card(null, 61), /data-tq-press="approve"/, "nothing picked: no Send");
  assert.doesNotMatch(card(["Yes, build it"], 64), /data-tq-press="approve"/, "a choice picked: no Send");
});

// ...A QUESTION ANSWERED WITH A FILE (its `file`; a real-data replay, 2026-12-09: the agent asked for a file with no choices, and nothing on the
// card took one): the card offers the chat box's own paperclip, a press away - greyed in its place once settled; a question in words draws none
test("a question that needs a file offers the attach door on its card, and only that question", async () => {
  const { waiting } = await page();
  const r = (qs, more = {}) => ({ ReviewId: 81, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "questions", questions: qs }), ...more });
  const file = waiting(r([{ question: "Which export should I read?", choices: [], file: true }]));
  assert.equal((file.match(/data-tq-ask-attach=""/g) || []).length, 1);
  assert.match(file, /data-tq-ask-attach=""[^>]*role="button"|role="button"[^>]*data-tq-ask-attach=""/, "a press");
  assert.doesNotMatch(waiting(r([{ question: "Which room should I book?", choices: [] }])), /data-tq-ask-attach/, "a question in words: the question alone");
  const done = waiting(r([{ question: "Which export should I read?", choices: [], file: true }], { Status: "approved", FinalText: JSON.stringify({ action: "questions", result: { answers: [{ answer: "ledger.csv" }] } }) }));
  assert.match(done, /data-tq-ask-attach=""[^>]*aria-disabled="true"|aria-disabled="true"[^>]*data-tq-ask-attach=""/, "settled: greyed where it stood");
});

// ...AN UNANSWERED QUESTION SAYS SO ON ITS OWN LINE (the card gallery's size check, 2026-12-12: while a pick was pressed its answer was read back
// a beat later, and "No answer" stood as a row of its own for that beat - the card grew 22 px and shrank again)
test("a settled question with no answer says so inside its question's line, never as a row under it", async () => {
  const { settled } = await page(), html = settled(pressed);
  const q = [...html.matchAll(/<div[^>]*data-tq-ask-question=""[^>]*>[\s\S]*?<\/div>/g)].map((m) => m[0]);
  assert.ok(q.some((d) => /data-tq-ask-answer=""[^>]*>No answer</.test(d)), "No answer on the question's line");
});

// ...A QUESTION WITH NO CHOICES IS THE SAME CARD WAITING AND ANSWERED (the owner, 2026-12-14: "Any question should not say fill out box no? you can
// just answer in the current message the agent box"; cards never change size): no hint line while it waits, none once his line answered it - the
// chip says "✓ Answered" - and passed by, its "No answer" on the question's own line, never a row that appears
test("a question with no choices: no hint to fill out a box, and no line appears or vanishes once it is settled", async () => {
  const { waiting } = await page();
  const free = { DraftText: JSON.stringify({ action: "questions", questions: [{ question: "Who should the weekly vendor summary go to?" }] }) };
  const rows = (html) => (html.match(/data-tq-ask=[\s\S]*?(?=<div class="tq-tk-bar|data-tq-press=)/)?.[0].match(/<(p|div)[^>]*data-tq-ask-[a-z-]+=/g) || []).map((m) => m.match(/data-tq-ask-[a-z-]+/)[0]);
  const wait = waiting(rv(free));
  assert.doesNotMatch(wait, /Type your answer|message box|data-tq-ask-box-hint/);
  const said = waiting(rv({ ...free, Status: "approved", FinalText: JSON.stringify({ action: "questions", result: { by_line: true, answers: [{ answer: "Erin and Gail" }] } }) }));
  assert.doesNotMatch(said, /Your answer is your message below|data-tq-ask-box-hint/, "answered by his line: the chip says so, no line under it");
  assert.deepEqual(rows(said), rows(wait), "the same rows waiting and answered");
  const passed = waiting(rv({ ...free, Status: "rejected" }));
  assert.deepEqual(rows(passed), rows(wait), "passed by: the same rows");
  assert.match(passed, /data-tq-ask-question=""[^>]*>[^<]*(<style[^>]*>[^<]*<\/style>)?<span[^>]*data-tq-ask-answer=""[^>]*>No answer<\/span><\/div>/, "its No answer on the question's line");
});

test("each fenced snippet in a question has its own Copy, holding its lines as written", async () => {
  const question = "Check these?\n```python\nif ok:\n    print('a  b')\n```\nThen\n~~~sql\nSELECT 1\n~~~";
  const html = (await page()).waiting(rv({ DraftText: JSON.stringify({ action: "questions", questions: [{ question }] }) }));
  const { JSDOM } = await import("jsdom"), blocks = [...new JSDOM(html).window.document.querySelectorAll("[data-tq-ask-question] .tq-code-block")];
  assert.deepEqual(blocks.map((b) => b.querySelector("pre").textContent), ["if ok:\n    print('a  b')\n", "SELECT 1\n"]);
  for (const b of blocks) assert.equal(b.querySelectorAll("button[data-tq-copy]").length, 1);
});
