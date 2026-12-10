// A CARD'S STATE IS THE SERVER'S VIEW, ON EVERY LIST OF THE PAGE (centralize, group A; card.view on every review row). A row a read behind
// still says Status "pending" while its view - the newest word of it - says how it settled; every list that asks "does it wait, did it go,
// was it put down" answers from the view, never the raw Status. Each kind x each state, with the stale Status the page held for a beat.
import test from "node:test";
import assert from "node:assert/strict";

import { pendingProposals, pendingReplyReview, sentReplyReview, isUnsentReply, waitingEmails, wentOut } from "../src/taskLifecycle.js";
import { askedFirst } from "../src/chatStream.js";
import { cardNodes } from "../src/cardNodes.js";

const VIEWS = {
  pending: { state: "pending", mark: "", verb: null },
  pressed: { state: "pressed", mark: "", verb: null },
  approved: { state: "done", mark: "approved", verb: "yes" },
  edited: { state: "done", mark: "approved", verb: "edited" },
  failed: { state: "failed", mark: "failed", verb: null },
  dismissed: { state: "done", mark: "dismissed", verb: "no" },
  set_aside: { state: "set_aside", mark: "aside", verb: null },
  withdrawn: { state: "withdrawn", mark: "withdrawn", verb: null },
};
const OPEN = ["pending", "pressed"], WENT = ["approved", "edited"], DOWN = ["failed", "dismissed", "set_aside", "withdrawn"];
const row = (Kind, st, extra = {}) => ({ ReviewId: 7, TaskId: 1, Kind, Status: "pending", DraftText: Kind === "action" ? '{"action":"push"}' : "words",
  view: { id: 7, words: "", error: "", url: "", presses: [], waits: OPEN.includes(st), lit: false, aside: "", doubt: false, send: "", post: "", ...VIEWS[st] }, ...extra });

for (const st of Object.keys(VIEWS)) {
  test(`a reply whose view says ${st} is read so on every list, whatever its Status says`, () => {
    const r = row("draft_reply", st);
    assert.equal(!!pendingReplyReview([r]), OPEN.includes(st));
    assert.equal(!!sentReplyReview([r]), WENT.includes(st));
    assert.equal(isUnsentReply(r), DOWN.includes(st));
    assert.equal(wentOut([r]), WENT.includes(st));
    assert.equal(askedFirst({ q: "?" }, [r]), !OPEN.includes(st));
  });
  test(`a letter whose view says ${st} waits only while its view does`, () => {
    const r = row("slot", st);
    assert.equal(waitingEmails([{ out: true, rid: 7 }], [r]), OPEN.includes(st) ? 1 : 0);
    assert.equal(cardNodes({ reviews: [r] })[0]?.waits ?? false, OPEN.includes(st));
  });
  test(`a proposal whose view says ${st} is asked only while its view waits`, () => {
    assert.equal(pendingProposals([row("action", st)]).length, OPEN.includes(st) ? 1 : 0);
  });
}

test("a reply parked while its agent works (Status held) is no reply that waits, though its view reads pending", () => {
  assert.equal(pendingReplyReview([row("draft_reply", "pending", { Status: "held" })]), undefined);
});
