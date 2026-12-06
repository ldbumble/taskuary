// A task says what closes it (spec 2026-10-05): its emails are slot reviews, shown in their own block - never the reply card.
import test from "node:test";
import assert from "node:assert/strict";
import { pendingReplyReview, sentReplyReview, slotReviews, unsentReplyReview } from "../src/taskLifecycle.js";

const slot = { ReviewId: 9, Kind: "slot", Status: "pending", DraftText: "Tab 1 is fine." };
const reply = { ReviewId: 3, Kind: "draft_reply", Status: "pending", DraftText: "Thanks, done." };

test("a slot draft is never the task's reply", () => {
  assert.equal(pendingReplyReview([slot]), undefined);
  assert.equal(pendingReplyReview([slot, reply]), reply);
  assert.equal(sentReplyReview([{ ...slot, Status: "approved" }]), undefined);
  assert.equal(unsentReplyReview([{ ...slot, Status: "rejected" }]), undefined);
});

test("the slot block gets every slot review", () => {
  assert.deepEqual(slotReviews([reply, slot, { ...slot, ReviewId: 10 }]).map((r) => r.ReviewId), [9, 10]);
});

test("the footer says what closes the task", async () => {
  const { completionLine } = await import("../src/taskLifecycle.js");
  assert.match(completionLine(true, false), /so does Send - Send and close or Mark done closes it/);   // Send never closes (2026-10-18); Send and close does (2026-11-03)
  assert.match(completionLine(false, false), /Send leaves the task open - Send and close or Mark done closes it/);
  assert.match(completionLine(true, true), /so does sending its emails - Mark done closes it/);   // the last email closes nothing (slots._left)
  assert.match(completionLine(false, false), /Automatic task/);
  assert.match(completionLine(true, false, true), /press Mark done/);       // nobody to answer: no reply to send
});

test("waiting emails open Close out, and it says how many", async () => {
  const { focusStage, waitingEmails } = await import("../src/taskLifecycle.js");
  const checklist = [{ id: "a", out: { to: "p@x.example" }, rid: 9 }, { id: "b", out: { to: "Gail" } }];
  assert.equal(waitingEmails(checklist, [slot]), 1);
  assert.equal(focusStage({ kind: "coding", task: "waiting", agent: "stopped and saved", emails: 1 }), "reply");
  assert.equal(focusStage({ kind: "coding", task: "waiting", agent: "waiting for your input", emails: 1 }), "agent");
});
