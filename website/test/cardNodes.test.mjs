// ONE CARD, ONE PRODUCER (the owner, 2026-12-06): every review of a task is one node in the chat or none, whatever the page's reads say of it.
import test from "node:test";
import assert from "node:assert/strict";
import { cardNodes } from "../src/cardNodes.js";
import { noteRead } from "../src/cardView.js";

const keys = (ns) => ns.map((n) => n.key);
const step = (id, turn, status = "pending") => ({ ReviewId: id, TaskId: 7, Kind: "action", Status: status, DecidedAt: status === "pending" ? null : "2026-12-06 09:00:00",
  DraftText: JSON.stringify({ action: "shell_act", sid: "run1", turn, command: "git push origin master", about: "Push master" }) });

// THE HIPAA WALK, 2026-12-06: his line set the waiting reply aside. The chat's read brought the card's view set aside while the task's read still
// held the reply pending - and for that frame the reply's own node and the moved-past node were both drawn: the card twice, its turn 374 -> 706
// -> 375 px. The same two reads, in that order, are one node: the card it was, greyed
test("a reply his line set aside between the task's read and the chat's is one node, under the key it had while it waited", () => {
  const row = { ReviewId: 901, Kind: "draft", Status: "pending", DraftText: "Hi Gail, yes - Friday at 10 works.", CreatedAt: "2026-12-06 01:16:00",
    view: { id: 901, state: "pending", mark: "", waits: true, lit: true, aside: "" } };
  noteRead({ reviews: [row] }, 1);
  const waiting = cardNodes({ reviews: [row], reply: row });
  assert.deepEqual(waiting.map((n) => [n.key, n.type, n.waits, n.past]), [["rv:901", "reply", true, false]]);
  // ...the chat's read, asked after his line; the task's row is not read again yet
  noteRead({ items: [{ kind: "card", review: 901, view: { id: 901, state: "set_aside", mark: "aside", waits: false, lit: false, aside: "" } }] }, 2);
  const after = cardNodes({ reviews: [row], reply: row });
  assert.deepEqual(after.map((n) => [n.key, n.type, n.waits, n.past]), [["rv:901", "review", false, true]]);
});

test("a proposal is one node from waiting to pressed to moved past, under one key", () => {
  const ask = { ReviewId: 9, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "save_routine", title: "x" }) };
  assert.deepEqual(cardNodes({ reviews: [ask], asks: [ask] }).map((n) => [n.key, n.ask, n.waits]), [["rv:9", true, true]]);
  const pressed = { ...ask, Status: "approved", DecidedBy: "owner", DecidedAt: "2026-12-06 09:00:00" };
  assert.deepEqual(cardNodes({ reviews: [pressed] }).map((n) => [n.key, n.ask, n.past]), [["rv:9", false, false]]);
  const passed = { ...ask, Status: "superseded", DecideNote: "set aside when you moved on" };
  // ...and one that waits by its row while its view says the chat moved past it is the greyed card alone
  assert.deepEqual(cardNodes({ reviews: [passed], asks: [passed] }).map((n) => [n.key, n.past, n.waits]), [["rv:9", true, false]]);
});

// THE OWNER, 2026-11-09: "this should be one action button and one card" - and once pressed it is still that card, in its turn
test("a turn's held steps are one node: waiting whole while one step waits, pressed once none does", () => {
  const save = { ReviewId: 9, TaskId: 7, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "save_routine", title: "x" }) };
  const half = cardNodes({ reviews: [step(1, 4, "approved"), step(2, 4), save], asks: [save] });
  assert.deepEqual(half.map((n) => [n.key, n.type, n.reviews.length, n.waits]), [["held:1", "held", 2, true], ["rv:9", "review", 1, true]]);
  const done = cardNodes({ reviews: [step(1, 4, "approved"), step(2, 4, "approved")] });
  assert.deepEqual(done.map((n) => [n.key, n.reviews.length, n.waits, n.ask]), [["held:1", 2, false, false]]);
});

// WALK 33 (2026-11-30): two email cards in one task; no to-do item named the second, and the page drew it nowhere. A card the log places is
// drawn, to-do or none. Invented mail.
// The walk, 2026-12-07: Don't send turned a 334 px email into a 101 px note - a dropped one is its own card still, greyed, Don't send marked
test("every email that waits in a chat is its own node; one that went stays, a dropped one stays its card, and a to-do's list holds its own", () => {
  const slot = { Kind: "slot", Status: "pending", DraftText: "Hi Gail, the October close is attached." }, first = { ...slot, ReviewId: 21 }, second = { ...slot, ReviewId: 22 };
  assert.deepEqual(keys(cardNodes({ reviews: [first, second] })), ["rv:21", "rv:22"]);
  assert.deepEqual(cardNodes({ reviews: [{ ...first, Status: "sent" }, { ...second, Status: "rejected", DecidedBy: "owner" }] }).map((n) => [n.key, n.type, n.waits]),
    [["rv:21", "letter", false], ["rv:22", "letter", false]]);
  const reply = { ReviewId: 23, Kind: "reply", Channel: "email", Status: "rejected", DecidedBy: "owner", DraftText: "Thanks Erin." };
  assert.deepEqual(cardNodes({ reviews: [reply] }).map((n) => [n.key, n.type, n.waits]), [["rv:23", "review", false]]);
  assert.deepEqual(cardNodes({ reviews: [first], inTurns: false }), []);
});

test("a reply that went is its card, the one that did not go greyed, and the one the page says in its own box is not drawn again", () => {
  const sent = { ReviewId: 3, Kind: "draft_reply", Status: "sent", DraftText: "Thanks, done." }, dropped = { ReviewId: 4, Kind: "draft_reply", Status: "no_reply", DraftText: "Never mind." };
  assert.deepEqual(cardNodes({ reviews: [sent, dropped] }).map((n) => [n.key, n.went, n.past]), [["rv:3", true, false], ["rv:4", false, true]]);
  assert.deepEqual(keys(cardNodes({ reviews: [sent, dropped], sentId: 3 })), ["rv:4"]);
  // ...a post's card is the act's own (ActionCard, from its own row): no node of the page's while it stands
  const post = { ReviewId: 5, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "run_tool", type: "linkedin_post", text: "We are hiring." }) };
  assert.deepEqual(cardNodes({ reviews: [post], asks: [] }), []);
});

test("a merge or a close he pressed stays in the chat as its card (locked rule 10)", async () => {
  const { cardNodes } = await import("../src/cardNodes.js");
  for (const action of ["merge_pr", "close_issue"]) for (const Status of ["approved", "rejected"]) {
    const p = { action, repo: "northwind/portal", number: 12, title: "#12 Round the totals", closeout: true };
    const row = { ReviewId: 5, Kind: "action", Status, DecidedBy: "owner", DraftText: JSON.stringify(p), FinalText: JSON.stringify({ ...p, result: { merged: "northwind/portal#12" } }) };
    assert.deepEqual(cardNodes({ reviews: [row] }).map((n) => [n.key, n.past, n.waits]), [["rv:5", false, false]], `${action} ${Status}`);
  }
});

// HIS LIVE APP, 2026-12-28 and again 2026-12-29: he pressed Copy on a Teams reply and its card left the chat. The chat listed the presses that keep
// a card, and Copy was in no list. A card he pressed stays, whichever press it was: by its state, so a press added later stays too
test("a reply he pressed is still its one card, whichever press it was", () => {
  for (const Kind of ["draft", "draft_reply", "slot"]) for (const Status of ["copied", "approved", "edited", "sent", "rejected", "no_reply"]) {
    const r = { ReviewId: 31, Kind, Channel: "teams", Status, DecidedBy: "owner", DecidedAt: "2026-12-29 09:05:00", DraftText: "The bill date is the one on the invoice.", FinalText: "The bill date is the one on the invoice." };
    assert.deepEqual(keys(cardNodes({ reviews: [r] })), ["rv:31"], `${Kind} ${Status}`);
    // ...and by the server's own view, whatever word its row carries
    assert.deepEqual(keys(cardNodes({ reviews: [{ ...r, ReviewId: 32, Status: "a press of tomorrow", view: { id: 32, state: "done", mark: "copied", verb: "copy" } }] })), ["rv:32"], `${Kind} by its view`);
  }
  // ...and one turned down stays whoever turned it down, or while its view is a read behind
  assert.deepEqual(keys(cardNodes({ reviews: [{ ReviewId: 33, Kind: "draft_reply", Status: "rejected", DecidedBy: "agent", DraftText: "Never mind." }] })), ["rv:33"]);
});
