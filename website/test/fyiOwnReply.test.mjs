// REPLY ON EVERY FYI, BESIDE SEND TO AGENT (the owner, 2026-11-27 option A; 2026-11-29: "i still don't see send reply on fyi's ... i want it on
// each fyi next to send to agent"; 2026-12-22: "make a task and reply on every single fyi"): his own box - To and Subject filled in, his words,
// his Send; no agent, no task. On a machine's notice and a suspicious one too (the server's `own_reply`). Invented Northwind people only.
import test from "node:test";
import assert from "node:assert/strict";

import { arrivalMoves, cardCovers, ownReplies } from "../src/itemHand.js";
import { hint, label } from "../src/buttons.js";

const person = { key: "msg:1", mid: 1, who: "Erin Blake", title: "Team lunch moved to Thursday", replies: true, own_reply: true };
const phish = { ...person, key: "msg:2", mid: 2, danger: "Wants Alex to sign in on a look-alike page.", danger_aim: "owner" };
const notice = { ...person, key: "msg:3", mid: 3, who: "Portal Updates", title: "Maintenance window Sunday", replies: false };
const nobody = { key: "msg:4", mid: 4, who: "Taskuary", title: "A line it wrote itself" };

test("an FYI open on its own view keeps the row's Reply beside Send to agent - the card covers it only where it draws its own", () => {
  const fyi = cardCovers({ replyHere: true });
  assert.ok(!fyi.includes("reply"), "the FYI view's Reply rides the pane and opens his own box there");
  assert.ok(!fyi.includes("regular_agent"), "Send to agent stays beside it");
  assert.ok(cardCovers().includes("reply"), "a message card that draws its own Reply still covers the row's");
  assert.deepEqual(cardCovers({ agentish: true, coding: true }), ["coding_agent", "coder"]);
  assert.deepEqual(cardCovers({ agentish: true, mineAlone: true, replyHere: true }), ["regular_agent", "reply", "not_ours"], "no reply to himself");
});

test("each line of an FYI handful offers Reply beside Send to agent, whoever sent it - not where nobody did, nor on a line on a task", () => {
  assert.equal(ownReplies(person), true);
  assert.deepEqual(arrivalMoves(person), ["regular_agent"], "Send to agent stands beside it");
  assert.equal(ownReplies(phish), true, "his words, his Send - the warning stands over it");
  assert.equal(ownReplies(notice), true, "a machine's too: every single FYI");
  assert.equal(ownReplies(nobody), false, "nobody sent it");
  assert.equal(ownReplies({ ...person, tid: 4 }), false, "a line on a task is the task's");
  assert.equal(ownReplies(person, { tid: 5 }), false, "nor one made a task here");
});

test("its button says Reply and its hover says the box is his own, never the agent's", () => {
  assert.equal(label("reply"), "Reply");
  assert.match(hint("reply", "own"), /your words, your Send; no agent/);
  assert.doesNotMatch(hint("reply", "own"), /agent to write/);
});
