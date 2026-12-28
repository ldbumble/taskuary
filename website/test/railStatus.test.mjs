// ONE STATUS, TWO PLACES (the redesign, owner-approved 2026-10-21): the task header's pill and the rail row's icon wear the same mark and
// word for one task, read from lanes.json through the rail's own rowMeta - so they cannot disagree.
import test from "node:test";
import assert from "node:assert/strict";
import { ANIM, BADGE, forgetStatuses, noteStatus, railStatus, rowWhy, statusLabel, statusOf, taskStatus } from "../src/railStatus.js";
import { LANE_META, rowMeta } from "../src/funnelPile.js";

test("a new sender's held row reads held on the rail, the header and the Tasks list alike, never waiting to start", () => {
  // 2026-11-17: the rail and the page said "waiting to start" over a task nothing starts until the owner trusts the sender
  for (const lane of ["queued", "asked", "yours"]) {
    const item = { lane, kind: "task", hold: true, tid: 7 };
    assert.equal(rowMeta(item).word, "trust required", lane);
    assert.deepEqual([railStatus(item).key, railStatus(item).word], ["held", "trust required"], lane);
    assert.deepEqual([railStatus(item).badge, railStatus(item).anim], ["👋", "wave"], `${lane}: Trust is his press, so the hand is up`);
  }
});

test("the header's status is exactly the rail row's mark and word, for every lane", () => {
  for (const lane of Object.keys(LANE_META)) {
    const item = { lane, kind: "task" }, st = railStatus(item), m = rowMeta(item);
    assert.deepEqual([st.mark, st.word], [m.mark, m.word], lane);
  }
  // a kind over its lane, and a refused send over both - as the rail says them
  assert.equal(railStatus({ lane: "yours", kind: "agentdone" }).word, "agent finished");
  assert.equal(railStatus({ lane: "approve", kind: "review", not_sent: true }).word, "didn't send");
  // a finished run's row says the finish its line says, never "on you" under "the assistant finished" (the product audit, 2026-11-08)
  const fin = { lane: "yours", kind: "todo", finished: true, why: "the assistant finished - read what it found" };
  assert.equal(railStatus(fin).word, "agent replied");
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


test("the state is readable without colour or motion: its words are the icon's label", () => {
  assert.equal(statusLabel(railStatus({ lane: "approve" })), "ready to send");
  assert.equal(statusLabel(railStatus({ lane: "working" }), "Coding agent"), "Coding agent is working on this");
  assert.equal(statusLabel(railStatus({ lane: "working" })), "an agent is working on this");
  assert.equal(statusLabel(null), "");
});

// TOO MANY EMOJIS (the owner, 2026-10-22): a badge only where the move is the owner's - the hand of somebody waiting on you and the flag
// of a reply ready to send. Every other state is the plain logo, its words the icon's label; the header pill keeps every lane's mark.
test("only waiting on you and ready to send wear a badge; every other state is the plain logo, said in words", () => {
  assert.deepEqual(BADGE, { blocked: "👋", asked: "👋", held: "👋", approve: "🏁" });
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
  for (const key of [...Object.keys(LANE_META)]) assert.ok(["", "👋", "🏁"].includes(railStatus({ lane: key }).badge), key);
});

test("a reply owed with no draft yet wears no flag and no 'ready to send' - the rail row and the header alike, until the draft lands", () => {
  const owed = { lane: "approve", kind: "review", draft: false, channel: "email" };
  const row = railStatus(owed);
  assert.equal(row.key, "owed"); assert.equal(row.word, "reply owed"); assert.equal(row.badge, "");
  assert.equal(railStatus(owed, true).key, "owed", "no draft is no draft to copy either");
  // ...the draft lands: the flag and the words come back
  assert.equal(railStatus({ ...owed, draft: true }).word, "ready to send"); assert.equal(railStatus({ ...owed, draft: true }).badge, "🏁");
  // an agent's proposed action, a refused send and a row with no draft field keep their own words
  assert.equal(railStatus({ ...owed, not_sent: true }).key, "not_sent");
  assert.equal(railStatus({ lane: "approve", kind: "review" }).key, "approve");
});

test("a draft its channel cannot send wears no flag and no 'ready to send' - on the rail row and the header pill alike", () => {
  const teams = { lane: "approve", kind: "review", channel: "teams" };
  const row = railStatus(teams, true);
  assert.equal(row.key, "unsendable"); assert.equal(row.badge, ""); assert.notEqual(row.word, "ready to send");
  // a channel that sends, an agent's proposed action, and a refused send keep their own words
  assert.equal(railStatus(teams, false).word, "ready to send");
  assert.equal(railStatus({ lane: "approve", kind: "action" }, true).key, "approve");
  assert.equal(railStatus({ ...teams, not_sent: true }, true).key, "not_sent");
});


// A CHAT TASK'S WAITING MOVE IS THE AGENT'S (the owner, 2026-11-05: "we can remove reply ready for you since it can be any action")
test("a chat task's waiting agent and its ready reply both say agent waiting on you; a coding task keeps its words", () => {
  for (const lane of ["blocked", "approve"]) {
    const st = railStatus({ lane, kind: lane === "approve" ? "review" : "agent", chat: true });
    assert.equal(st.word, "waiting for your input"); assert.equal(st.key, lane); assert.equal(st.badge, BADGE.blocked);   // ...the hand (2026-12-02)
  }
  assert.equal(railStatus({ lane: "approve", kind: "review" }).word, "ready to send", "a coding task keeps its words");
  assert.equal(railStatus({ lane: "approve", kind: "review", not_sent: true, chat: true }).word, rowMeta({ lane: "approve", kind: "review", not_sent: true }).word);
});

// ONE CYCLE (the owner, 2026-11-06): working -> waiting on you -> after a Send "agent done" -> typed to again, working
test("a chat agent the owner answered is agent done on the rail and the chip, never waiting on you; typed to again it works", () => {
  const row = railStatus({ lane: "yours", kind: "wrapup", chat_done: true, tid: 5 });
  assert.equal(row.word, "agent replied"); assert.equal(row.badge, ""); assert.equal(row.spins, false);
});




test("a task waiting for somebody's input says whose on the rail row and in the header alike - the server's words (taskstate.standing)", () => {
  // walks 14-16: "agent done" over the email that asked Erin for the numbers - the row now carries taskstate.status, named
  const status = { key: "theirs", word: "waiting for Erin's input", hint: "", spins: false };
  const row = { lane: "theirs", kind: "task", tid: 7, chat: true, State: status };
  assert.equal(railStatus(row).word, "waiting for Erin's input");
  assert.equal(taskStatus({ tid: 7, server: status }).word, "waiting for Erin's input");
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
    assert.deepEqual(taskStatus({ tid }), railStatus(row),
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
  assert.equal(rowWhy(row), slow);
  assert.equal(rowWhy({ ...row, State: { key: "working", word: "agent working", spins: true, rev: 2 } }), "agent working", "the status' word, as the header says it");
  forgetStatuses();
});

// ONE TASK STATE FOR EVERY SURFACE (the owner's 'centralize everything', 2026-12-02; one-transcript pass 5): the header, the rail row and the
// chat each draw the task's one State object - whichever read brought it last, the newest by its rev - and none works its own out of a session,
// a lane or a draft. A pending card the chat drew waiting, the header and the row say waiting too; the agent at work again, all three spin.
test("the header, the rail row and the chat show the same word from the one State field, in every state", () => {
  forgetStatuses();
  const states = [
    { key: "working", word: "agent working", spins: true, working: true },
    { key: "blocked", word: "waiting for your input", mark: "👋", spins: false, working: false, on_you: true },
    { key: "approve", word: "ready to send", spins: false, working: false, on_you: true },
    { key: "agentdone", word: "agent replied", spins: false, working: false },
    { key: "stopped", word: "agent stopped", spins: false, working: false },
    { key: "yours", word: "on you", spins: false, working: false, on_you: true },
  ];
  let rev = 0;
  for (const State of states) for (const lane of Object.keys(LANE_META)) {
    const s = { ...State, rev: ++rev }, tid = 300;
    // ...the row was built in any lane; the header read its task's detail; the chat's read noted the same State (taskDetail.noteState)
    const row = railStatus({ tid, lane, kind: "task", State: s }), header = taskStatus({ tid, server: s }), chat = statusOf(tid);
    assert.equal(row.word, s.word, `${s.key} on a ${lane} row`);
    assert.deepEqual(header, row, `${s.key} on a ${lane} row: the header is the row`);
    assert.equal(chat.word, s.word, `${s.key}: the chat's`); assert.equal(!!chat.working, row.spins, `${s.key}: at work in one place is at work in all`);
  }
  // ...an older read landing later says nothing over the newest - on the header as on the row
  const old = { key: "working", word: "agent working", spins: true, rev: 1 };
  assert.equal(taskStatus({ tid: 300, server: old }).word, states.at(-1).word);
  assert.equal(railStatus({ tid: 300, lane: "working", State: old }).word, states.at(-1).word);
  assert.equal(taskStatus({}), null, "no State, no status: nothing is worked out in its place");
  forgetStatuses();
});
