import test from "node:test";
import assert from "node:assert/strict";
import { draftState, failureHead, replySendFailure } from "../src/sendState.js";
import { deliveryState as reviewDeliveryState, sendFix } from "../src/cardView.js";

test("a delivery timeout is unknown, while an explicit failed send remains a failure", () => {
  assert.deepEqual(replySendFailure({ send_error: "provider timeout", delivery: "unknown" }),
    { message: "provider timeout", unknown: true });
  assert.deepEqual(replySendFailure({ send_error: "rejected", delivery: "failed" }),
    { message: "rejected", unknown: false });
  assert.equal(replySendFailure({ sent: { id: "sent-once" } }), null);
});

test("a close-out's uncertain nested reply and a busy send never claim the reply was not sent", () => {
  for (const delivery of ["unknown", "sending"]) {
    assert.deepEqual(replySendFailure({ ok: true, send_error: "Done on GitHub; reply delivery is unconfirmed.",
      reply: { ok: false, delivery, send_error: "Original reply is unconfirmed." } }),
    { message: "Done on GitHub; reply delivery is unconfirmed.", unknown: true });
    assert.deepEqual(replySendFailure({ send_error: "A send is already in progress.", delivery }),
      { message: "A send is already in progress.", unknown: true });
  }
  assert.deepEqual(replySendFailure({ reply: { delivery: "unknown", send_error: "Nested receipt is missing." } }),
    { message: "Nested receipt is missing.", unknown: true });
  assert.deepEqual(replySendFailure({ send_error: "Replies are disabled for this channel.", delivery: "failed" }),
    { message: "Replies are disabled for this channel.", unknown: false });
});

test("unknown delivery keeps the attempted text and envelope and offers only a check", () => {
  const attempted = { body: "Owner-approved edited reply.", envelope: { kind: "reply", to: ["erin@example.com"], cc: ["gail@example.com"], attachments: [{ name: "report.txt" }] } };
  const state = reviewDeliveryState({ DeliveryState: "unknown", DraftText: "A newer draft.", FinalText: null,
    Deliver: JSON.stringify({ kind: "reply", to: ["new@example.com"] }), DeliveryEnvelope: JSON.stringify(attempted) });
  assert.equal(state.frozen, true); assert.equal(state.active, false); assert.equal(state.canCheck, true);
  assert.equal(state.body, attempted.body); assert.deepEqual(state.envelope, attempted.envelope);
  assert.equal(state.label, "Check delivery"); assert.match(state.line, /missing receipt will not send it again/);
});

test("a live claim disables another check and failed sends keep normal editing", () => {
  for (const review of [{ Status: "pending", DeliveryState: "sending" }, { Status: "pending", DeliveryState: "unknown", DeliveryClaim: "fixture-claim" }]) {
    const state = reviewDeliveryState(review);
    assert.equal(state.frozen, true); assert.equal(state.active, true); assert.equal(state.canCheck, false);
  }
  const failed = reviewDeliveryState({ DeliveryState: "failed", DraftText: "A draft." });
  assert.equal(failed.frozen, false); assert.equal(failed.body, null);
  const legacy = reviewDeliveryState({ Deliver: JSON.stringify({ delivery: "unknown", cc: ["gail@example.com"] }), FinalText: "Legacy attempt." });
  assert.equal(legacy.body, "Legacy attempt."); assert.equal(legacy.canCheck, true);
});

test("the draft state names a failed draft with its reason and offers the retry", () => {
  assert.deepEqual(draftState({ HasDraft: 0, DraftError: "no AI connector is set up to write replies" }),
    { state: "failed", line: "Draft failed: no AI connector is set up to write replies. Ask its agent in the task's box, or write the answer yourself.", retry: true });
  assert.deepEqual(draftState({ HasDraft: 0, DraftError: "" }), { state: "undrafted", line: "No draft yet — ask its agent in the task's box, or write the answer.", retry: true });
  assert.deepEqual(draftState({ HasDraft: 1, DraftError: "" }), { state: "drafted", line: "", retry: false });
  assert.deepEqual(draftState({ DraftText: "hello", DraftError: null }), { state: "drafted", line: "", retry: false });
});

test("a failed send keeps the place that fixes it - from the answer, and after a reload from the envelope", () => {
  const fix = { label: "Connect a mailbox", href: "#connections=Email" };
  const failure = replySendFailure({ send_error: "no mailbox is connected to send from", send_fix: fix, delivery: "failed" });
  assert.deepEqual(failure.fix, fix);
  assert.deepEqual(sendFix({}, failure), fix);
  assert.deepEqual(sendFix({ DeliveryState: "failed", Deliver: JSON.stringify({ delivery: "failed", fix }) }, null), fix);
  // a draft that went out, or one that never failed, offers no fix
  assert.equal(sendFix({ DeliveryState: "sent", Deliver: JSON.stringify({ delivery: "sent", fix }) }, null), null);
  assert.equal(sendFix({ Deliver: "{" }, null), null);
});


test("a thread that moved under his Send says what arrived beside his kept words, from the answer's `latest`", () => {
  const data = { ok: false, status: "pending", stale: true, sent: null,
    send_error: "A new message arrived after this draft. Nothing was sent. Your words are kept as you wrote them. Read it, then Send sends this as it stands.",
    latest: { MessageId: 7, FromName: "Erin Blake", FromEmail: "erin@northwind.example", SentAt: "2026-11-06 10:30:00", preview: "Actually -\n September too, please." } };
  const f = replySendFailure(data);
  assert.equal(f.stale, true);
  assert.equal(f.arrived, 'Erin Blake wrote: "Actually - September too, please."');
  assert.match(f.message, /Your words are kept/);
  assert.equal(replySendFailure({ ...data, latest: null }).arrived, "", "no message named, nothing made up");
  assert.equal(replySendFailure({ send_error: "rejected", delivery: "failed" }).stale, undefined);
});
