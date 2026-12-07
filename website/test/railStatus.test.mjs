// ONE STATUS, TWO PLACES (the redesign, owner-approved 2026-10-21): the task header's pill and the rail row's icon wear the same mark and
// word for one task, read from lanes.json through the rail's own rowMeta - so they cannot disagree.
import test from "node:test";
import assert from "node:assert/strict";
import { ANIM, BADGE, agentGone, chatOf, forgetStatuses, noteStatus, railStatus, rowWhy, stateStatus, statusLabel, taskStatus } from "../src/railStatus.js";
import { LANE_META, rowMeta } from "../src/funnelPile.js";

test("a new sender's held row reads held on the rail, the header and the Tasks list alike, never waiting to start", () => {
  // 2026-11-17: the rail and the page said "waiting to start" over a task nothing starts until the owner trusts the sender
  for (const lane of ["queued", "asked", "yours"]) {
    const item = { lane, kind: "task", hold: true, tid: 7 };
    assert.equal(rowMeta(item).word, "new sender", lane);
    assert.deepEqual([railStatus(item).key, railStatus(item).word], ["held", "new sender"], lane);
    assert.equal(taskStatus({ rail: item }).word, stateStatus("held").word, `${lane}: the header reads what the list's state says`);
  }
});

test("the header's status is exactly the rail row's mark and word, for every lane", () => {
  for (const lane of Object.keys(LANE_META)) {
    const item = { lane, kind: "task" }, st = taskStatus({ rail: item }), m = rowMeta(item);
    assert.deepEqual([st.mark, st.word], [m.mark, m.word], lane);
    assert.deepEqual(railStatus(item), st, `${lane}: the rail's icon and the header read one status`);
  }
  // a kind over its lane, and a refused send over both - as the rail says them
  assert.equal(railStatus({ lane: "yours", kind: "agentdone" }).word, "agent finished");
  assert.equal(railStatus({ lane: "approve", kind: "review", not_sent: true }).word, "didn't send");
  // a finished run's row says the finish its line says, never "on you" under "the assistant finished" (the product audit, 2026-11-08)
  const fin = { lane: "yours", kind: "todo", finished: true, why: "the assistant finished - read what it found" };
  assert.equal(railStatus(fin).word, "agent finished"); assert.equal(taskStatus({ rail: fin }).word, "agent finished");
  assert.equal(railStatus({ lane: "yours", kind: "todo" }).word, rowMeta({ lane: "yours" }).word, "an unfinished one keeps its lane's word");
});


test("an agent at work spins; only the hand waves", () => {
  const working = railStatus({ lane: "working", kind: "task" });
  assert.equal(working.spins, true); assert.equal(working.anim, "ring"); assert.equal(working.badge, "");
  assert.equal(railStatus({ lane: "working", settling: true }).spins, false, "a row still settling never spins");
  assert.equal(railStatus({ lane: "blocked" }).anim, "wave", "👋 waves");
  for (const lane of ["approve", "saved", "stopped", "theirs", "queued"]) assert.equal(railStatus({ lane }).anim, null, `${lane} holds still`);
  assert.deepEqual(Object.keys(ANIM).sort(), ["asked", "blocked"]);
});

test("the live session's word leads, then the rail's row, then the server's state", () => {
  assert.equal(taskStatus({ live: { alive: true, waiting: false }, rail: { lane: "approve" } }).key, "working");
  assert.equal(taskStatus({ live: { alive: true, waiting: true }, rail: { lane: "working" } }).key, "blocked");
  // ...but a parked agent the server read as its drafted reply waiting (taskstate `approve`) is that, as the Board and the rail say (2026-10-29)
  assert.equal(taskStatus({ live: { alive: true, waiting: true }, state: "approve" }).word, "ready to send");
  assert.equal(taskStatus({ live: { alive: true, waiting: false }, state: "approve" }).key, "working");
  assert.equal(taskStatus({ rail: { lane: "approve", kind: "review" }, state: "yours" }).word, "ready to send");
  // no rail row (the Tasks tab, or a closed task): the server's own state, in the same words
  assert.equal(taskStatus({ state: "agentdone" }).word, "agent finished");
  assert.equal(taskStatus({ state: "closed" }).word, "done");
  assert.equal(taskStatus({ state: "theirs" }).word, "waiting for their input");
  assert.equal(taskStatus({ state: "working" }).spins, true);
  assert.equal(taskStatus({}), null);
  // a closed task pulled onto the table by a link wears no stale lane: the server says it is done
  assert.equal(taskStatus({ rail: { lane: "fyi" }, state: "closed", closed: true }).word, "done");
  assert.equal(taskStatus({ rail: { lane: "fyi" }, state: "agentdone", closed: true }).word, "agent finished");
  assert.equal(stateStatus("nonsense"), null);
});

test("the state is readable without colour or motion: its words are the icon's label", () => {
  assert.equal(statusLabel(railStatus({ lane: "approve" })), "ready to send");
  assert.equal(statusLabel(railStatus({ lane: "working" }), "Coding agent"), "Coding agent is working on this");
  assert.equal(statusLabel(railStatus({ lane: "working" })), "an agent is working on this");
  assert.equal(statusLabel(null), "");
});

// TOO MANY EMOJIS (the owner, 2026-10-22): a badge only where the move is the owner's - the hand of somebody waiting on you and the flag
// of a reply ready to send. Every other state is the plain logo, its words the icon's label; the header pill keeps every lane's mark.
test("only waiting on you and ready to send wear a badge; every other state is the plain logo, said in words", () => {
  assert.deepEqual(BADGE, { blocked: "👋", asked: "👋", approve: "🏁" });
  for (const [lane, badge] of Object.entries({ blocked: "👋", asked: "👋", approve: "🏁" })) assert.equal(railStatus({ lane }).badge, badge, lane);
  for (const lane of ["yours", "queued", "saved", "stopped", "time", "theirs", "broken", "unjudged", "forgotten"]) {
    const st = railStatus({ lane });
    assert.equal(st.badge, "", `${lane}: the plain logo`); assert.equal(st.spins, false);
    assert.equal(statusLabel(st), st.word, `${lane}: its words are its label`);
    assert.ok(st.mark, `${lane}: the header pill still has its mark`);
  }
  assert.equal(railStatus({ lane: "approve", not_sent: true }).badge, "", "a refused send is said in words, not a flag");
  assert.equal(railStatus({ lane: "working" }).badge, "");
  // every lane, kind and state: a badge is only ever the hand or the flag
  for (const key of [...Object.keys(LANE_META)]) assert.ok(["", "👋", "🏁"].includes(stateStatus(key).badge), key);
});

test("a reply owed with no draft yet wears no flag and no 'ready to send' - the rail row and the header alike, until the draft lands", () => {
  const owed = { lane: "approve", kind: "review", draft: false, channel: "email" };
  const row = railStatus(owed), pill = taskStatus({ rail: owed });
  assert.equal(row.key, "owed"); assert.equal(row.word, "reply owed"); assert.equal(row.badge, ""); assert.deepEqual(pill, row);
  assert.equal(railStatus(owed, true).key, "owed", "no draft is no draft to copy either");
  // ...the draft lands: the flag and the words come back
  assert.equal(railStatus({ ...owed, draft: true }).word, "ready to send"); assert.equal(railStatus({ ...owed, draft: true }).badge, "🏁");
  // the task's own read is newer than the rail's: its draft lifts "reply owed", its missing draft puts it there - Tasks tab included
  assert.equal(taskStatus({ rail: owed, owed: false }).key, "approve");
  assert.equal(taskStatus({ rail: { ...owed, draft: true }, owed: true }).key, "owed");
  assert.equal(taskStatus({ state: "approve", owed: true }).word, "reply owed");
  // an agent's proposed action, a refused send and a row with no draft field keep their own words
  assert.equal(taskStatus({ rail: { lane: "approve", kind: "action" }, owed: true }).key, "approve");
  assert.equal(railStatus({ ...owed, not_sent: true }).key, "not_sent");
  assert.equal(railStatus({ lane: "approve", kind: "review" }).key, "approve");
});

test("a draft its channel cannot send wears no flag and no 'ready to send' - on the rail row and the header pill alike", () => {
  const teams = { lane: "approve", kind: "review", channel: "teams" };
  const row = railStatus(teams, true), pill = taskStatus({ rail: teams, cantSend: true });
  assert.equal(row.key, "unsendable"); assert.equal(row.badge, ""); assert.notEqual(row.word, "ready to send");
  assert.deepEqual(pill, row, "the header says what the rail says");
  // ...with no rail row (the Tasks tab) the server's approve state reads the same
  assert.equal(taskStatus({ state: "approve", cantSend: true }).key, "unsendable");
  // a channel that sends, an agent's proposed action, and a refused send keep their own words
  assert.equal(railStatus(teams, false).word, "ready to send");
  assert.equal(railStatus({ lane: "approve", kind: "action" }, true).key, "approve");
  assert.equal(taskStatus({ rail: { lane: "approve", kind: "action" }, cantSend: true }).key, "approve");
  assert.equal(railStatus({ ...teams, not_sent: true }, true).key, "not_sent");
});

// AN AGENT LANE IS A CLAIM ABOUT A LIVE SESSION (the owner, 2026-10-23: "this shows agent working but it's not working"): the agent had
// finished, its pty was closed and its reply waited in Close out, while a rail built minutes earlier still said "agent working" - on the
// row and on the header pill that reads it - beside the Result that said it had finished. A task read newer than the rail takes it back.
test("a newer read of the task takes back the rail's agent lane - on the row, its line and the header pill alike", () => {
  const row = { lane: "working", kind: "agent", tid: 7, why: "An agent is working on this; nothing needs your input yet" };
  for (const [state, word] of [["approve", "ready to send"], ["agentdone", "agent finished"], ["stopped", "agent stopped"], ["saved", "stopped and saved"]]) {
    const page = { working: false, state };
    const st = railStatus(row, false, page), pill = taskStatus({ rail: row, state, page });
    assert.equal(st.word, word, state); assert.equal(st.spins, false, `${state}: nothing spins`);
    assert.deepEqual(pill, st, `${state}: the header pill says what the row says`);
    assert.doesNotMatch(rowWhy(row, page), /is working on this/, `${state}: the row's line goes with its lane`);
    // ...and is never the lane's definition (walk 31: "a reply, an action or a task's finish ... waits for your yes" under "ready to send")
    assert.equal(rowWhy(row, page), "", `${state}: nothing said by the read, nothing on the line`);
    assert.equal(rowWhy(row, { ...page, rec: { why: "Finished - nothing is left for you." } }), "Finished - nothing is left for you.", `${state}: the read's own words`);
  }
  // a reply its channel cannot send is a draft to copy here too
  assert.equal(railStatus(row, true, { working: false, state: "approve" }).key, "unsendable");
  // ...AND A HELD CARD THE PAGE READ WAITING ON HIM TAKES BACK "agent working" (the owner's task 1536, 2026-12-02: a push waited for his press
  // while the agent's other steps ran, and the row read "An agent is working on this" with no hand)
  assert.equal(railStatus(row, false, { working: false, state: "blocked" }).key, "blocked");
  assert.equal(railStatus(row, false, { working: false, state: "blocked" }).badge, BADGE.blocked);
  // ...and an agent waving on a stale rail is taken back the same way
  assert.equal(railStatus({ lane: "blocked", tid: 7 }, false, { working: false, state: "agentdone" }).word, "agent finished");
  // the rail stands when no newer read speaks, when that read still has the agent live, or itself names an agent state
  assert.equal(railStatus(row, false, null).spins, true);
  assert.equal(railStatus(row, false, { working: true, state: "agentdone" }).spins, true);
  assert.equal(railStatus(row, false, { working: false, state: "working" }).spins, true);
  assert.equal(railStatus(row, false, { working: false, state: null }).spins, true);
  assert.equal(rowWhy(row, null), row.why);
  // ...and only an agent lane is ever taken back: a reply ready to send is the rail's own word whatever the read says
  assert.equal(agentGone({ lane: "approve" }, { working: false, state: "agentdone" }), false);
  assert.equal(railStatus({ lane: "approve", kind: "review" }, false, { working: false, state: "agentdone" }).word, "ready to send");
  // a live session on the page still leads everything
  assert.equal(taskStatus({ live: { alive: true, waiting: false }, rail: row, page: { working: false, state: "approve" } }).key, "working");
});

// A CHAT TASK'S WAITING MOVE IS THE AGENT'S (the owner, 2026-11-05: "we can remove reply ready for you since it can be any action")
test("a chat task's waiting agent and its ready reply both say agent waiting on you; a coding task keeps its words", () => {
  for (const lane of ["blocked", "approve"]) {
    const st = railStatus({ lane, kind: lane === "approve" ? "review" : "agent", chat: true });
    assert.equal(st.word, "waiting for your input"); assert.equal(st.key, lane); assert.equal(st.badge, BADGE.blocked);   // ...the hand (2026-12-02)
  }
  assert.equal(railStatus({ lane: "approve", kind: "review" }).word, "ready to send", "a coding task keeps its words");
  assert.equal(taskStatus({ chat: true, live: { alive: true, waiting: true } }).word, "waiting for your input");
  assert.equal(taskStatus({ live: { alive: true, waiting: true } }).word, LANE_META.blocked.word);
  assert.equal(taskStatus({ chat: true, live: { alive: true, waiting: false } }).word, LANE_META.working.word);
  assert.equal(railStatus({ lane: "approve", kind: "review", not_sent: true, chat: true }).word, rowMeta({ lane: "approve", kind: "review", not_sent: true }).word);
});

// ONE CYCLE (the owner, 2026-11-06): working -> waiting on you -> after a Send "agent done" -> typed to again, working
test("a chat agent the owner answered is agent done on the rail and the chip, never waiting on you; typed to again it works", () => {
  const row = railStatus({ lane: "yours", kind: "wrapup", chat_done: true, tid: 5 });
  assert.equal(row.word, "agent done"); assert.equal(row.badge, ""); assert.equal(row.spins, false);
  const parked = { alive: true, waiting: true };
  assert.equal(taskStatus({ chat: true, live: parked, state: "agentdone" }).word, "agent done");
  assert.equal(taskStatus({ chat: true, live: parked, state: "blocked" }).word, "waiting for your input");
  assert.equal(taskStatus({ chat: true, live: { alive: true, waiting: false }, state: "agentdone" }).key, "working");
  // ...a coding agent's too (the owner, 2026-11-10): it pushed, said nothing is left - "agent done", never "waiting for your input"
  assert.equal(taskStatus({ live: parked, state: "agentdone" }).word, "agent done");
  assert.equal(taskStatus({ live: parked, state: "blocked" }).word, LANE_META.blocked.word, "one that asked, or waits on its Push, still waits on you");
  assert.equal(taskStatus({ state: "queued", queued: { state: "failed" } }).word, "couldn't start");
  assert.equal(taskStatus({ state: "queued", queued: { state: "waiting" } }).word, LANE_META.queued.word);
});

// THE RAIL WALK (2026-11-12): a general task with a reply drafted read "ready to send" on its rail row and "waiting for your input" in its
// header - the header passed `chat` for any general task, the rail only where the server marked the row a chat. One reading: the row's.
test("a general task's header reads its rail row's own words, chat or not", () => {
  for (const item of [{ lane: "approve", kind: "review" }, { lane: "approve", kind: "review", chat: true }, { lane: "yours", kind: "task", chat_done: true }, { lane: "blocked", kind: "agent" }])
    assert.deepEqual(taskStatus({ chat: chatOf(item, true), rail: item }), railStatus(item), JSON.stringify(item));
  assert.equal(taskStatus({ chat: chatOf({ lane: "approve", kind: "review" }, true), rail: { lane: "approve", kind: "review" } }).word, "ready to send");
  assert.equal(chatOf(null, true), true, "off the rail its kind says it");
});

// ONE STATUS, SAID BY THE SERVER (the roads audit, 2026-11-19 #9): off the rail, the page read the state key and laid the chat's words, a reply
// owed and a failed start over it itself; the server says them now (taskstate.status, the detail's `status`), and the pill draws them as given
test("off the rail the header draws the server's status as it is said, with the rail's mark and ring", () => {
  const server = { key: "chat_done", word: "agent done", hint: "you answered the agent", mark: "", spins: false };
  const st = taskStatus({ state: "agentdone", server });
  assert.deepEqual([st.key, st.word, st.spins], ["chat_done", "agent done", false]);
  assert.equal(taskStatus({ state: "working", server: { key: "working", word: LANE_META.working.word, spins: true } }).anim, "ring");
  assert.equal(taskStatus({ state: "queued", server: { key: "start_failed", word: "couldn't start" } }).word, "couldn't start");
  assert.equal(taskStatus({ state: "agentdone", closed: true, server }).word, "agent done", "a closed task's too");
  const item = { lane: "approve", kind: "review" };
  assert.deepEqual(taskStatus({ rail: item, state: "approve", server: { key: "owed", word: "reply owed" } }), taskStatus({ rail: item }),
    "on the rail the row still leads");
});

// ROUND 3, 2026-11-22: after his Stop the server said "agent stopped" and the page drew "waiting for your input" off the live session at rest -
// at work is the live session's to say, at rest the server's one state
test("an agent at rest reads the server's state, never the live session's own waiting", () => {
  const stopped = taskStatus({ live: { alive: true, waiting: true }, state: "stopped", server: { key: "stopped", word: "agent stopped" } });
  assert.equal(stopped.key, "stopped");
  assert.equal(taskStatus({ live: { alive: true, waiting: false }, state: "stopped" }).key, "working");
  assert.equal(taskStatus({ live: { alive: true, waiting: true } }).key, "blocked");      // ...the server said nothing: waiting, as before
});

test("a task waiting for somebody's input says whose on the rail row and in the header alike - the server's words (taskstate.standing)", () => {
  // walks 14-16: "agent done" over the email that asked Erin for the numbers - the row now carries taskstate.status, named
  const status = { key: "theirs", word: "waiting for Erin's input", hint: "", spins: false };
  const row = { lane: "theirs", kind: "task", tid: 7, chat: true, State: status };
  assert.equal(railStatus(row).word, "waiting for Erin's input");
  assert.equal(taskStatus({ chat: true, rail: row, state: "theirs", server: status }).word, "waiting for Erin's input");
  assert.equal(taskStatus({ chat: true, live: { alive: true, waiting: true }, state: "theirs", server: status }).word, "waiting for Erin's input");
  assert.equal(railStatus({ ...row, not_sent: true }).key, "not_sent", "a send the server refused says so over it");
});

test("a chat task's waiting move wears the hand, waving, on the rail and in the header - never the flag of a reply ready to send", () => {
  // the fold walk, 2026-12-02: an agent's email card on a chat task read "waiting for your input" under the 🏁 of "ready to send"
  for (const key of ["approve", "blocked"]) {
    const st = railStatus({ lane: key, kind: "task", chat: true });
    assert.deepEqual([st.badge, st.anim, st.mark], ["👋", "wave", "👋"], key);
  }
  const server = railStatus({ lane: "approve", kind: "task", chat: true, State: { key: "approve", word: "waiting for your input", mark: "👋" } });
  assert.deepEqual([server.badge, server.anim], ["👋", "wave"]);
  assert.equal(railStatus({ lane: "approve", kind: "review" }).badge, BADGE.approve, "a reply ready to send keeps its flag");
});

// THE RECORDED WALKS, 2026-12-02: his press on a card - the header's read said "agent working" while the rail's older one still waved; a card
// raised - the header waved while the rail still spun. One status per task: the newest the server said (its `rev`), whichever read brought it.
test("the row and the header draw the task's one status - the newest the server said, whichever read brought it", () => {
  forgetStatuses();
  const waving = { key: "blocked", word: "waiting for your input", mark: "👋", spins: false }, at = { key: "working", word: "agent working", spins: true };
  for (const [tid, was, now] of [[41, waving, at], [42, at, waving]]) {
    const row = { lane: was.key, kind: "task", tid, chat: true, State: { ...was, rev: 100 } };
    assert.equal(railStatus(row).key, was.key, "the row's own while nothing newer was said");
    noteStatus(tid, { ...now, rev: 200 });                              // ...the task's own read lands (taskDetail.noteRead)
    assert.equal(railStatus(row).key, now.key, `${was.key} -> ${now.key}: the row draws the newer status`);
    assert.deepEqual(taskStatus({ chat: true, rail: row, state: was.key, live: { alive: true, waiting: !was.spins } }), railStatus(row),
      `${was.key} -> ${now.key}: the header draws the same one`);
    assert.equal(railStatus({ ...row, State: { ...was, rev: 150 } }).key, now.key, "an older read landing later never takes it back");
    assert.equal(railStatus({ ...row, State: { ...was, rev: 300 } }).key, was.key, "a newer one does");
  }
  forgetStatuses();
});

// A MODEL ANSWERING SLOWER THAN ITS USUAL (the owner, 2026-12-04): the working row says what the task's status says of it (taskstate `slow`)
test("a working row whose model answers slowly says so, and goes back to its own line once the status drops it", () => {
  forgetStatuses();
  const slow = "HIPAA AI's hard model (gemini-4-neon) is answering slowly right now - about 47 s a call, usually 3 s";
  const row = { lane: "working", tid: 4021, why: "An agent is working on this", State: { key: "working", word: "agent working", spins: true, rev: 1, slow } };
  assert.equal(rowWhy(row, null), slow);
  assert.equal(rowWhy({ ...row, State: { key: "working", word: "agent working", spins: true, rev: 2 } }, null), "agent working", "the status' word, as the header says it");
  forgetStatuses();
});
