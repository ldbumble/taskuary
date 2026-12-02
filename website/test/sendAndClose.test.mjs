// CLOSE OUT HAS TWO SENDS (the owner, 2026-11-03: "when you send message through close out we need button send and close and send without
// closing so task stays open on send"): Send and close sends and then closes - the primary, and still kept open while an agent works - and
// Send sends with the task left open, as Send does everywhere else. On a tight line Send folds into a ▾, never Send and close.
import test from "node:test";
import assert from "node:assert/strict";
import { hint, label, rowsOf, verbOfRow, ALL_LABELS } from "../src/buttons.js";
import { advisedIn, typeOf } from "../src/actionRow.js";
import { barFolds } from "../src/foldBar.js";

test("the one list names both sends, and each hover says exactly what it does", () => {
  assert.equal(label("send_close"), "Send and close");
  assert.match(hint("send_close"), /^Sends the reply, then closes the task - its agent is stopped, and it stays open only while something else on it still waits on you/);
  assert.equal(hint("approve"), "Sends the reply - the task stays open until you Mark done");
  assert.doesNotMatch(hint("approve"), /Close out|closes/);
  assert.deepEqual(rowsOf("send_close"), ["send_close"]);
  assert.equal(verbOfRow("41:send_close"), "send_close");
  assert.ok(ALL_LABELS.includes("Send and close"));
  assert.equal(typeOf({ id: "41:send_close" }), "reply", "it sits with the reply's moves");
});

test("the Advisor's or the Assistant's pick lights its own send - Send never lights Send and close, nor the other way round", () => {
  const list = [{ id: "41:send_close", label: "Send and close", group: "decide", tone: "p", card: true },
    { id: "41:approve", label: "Send", group: "decide", tone: "s", card: true }, { id: "done", label: "Mark done", group: "more" }];
  assert.equal(advisedIn(list, { verb: "send_close", label: "Send and close" })?.id, "41:send_close");
  assert.equal(advisedIn(list, { verb: "approve", label: "Send" })?.id, "41:approve");
  // ...and where the draft stands without Send and close (outside Close out, a send frozen on Check delivery) its Send is the same yes
  const one = [{ id: "41:approve", label: "Send", group: "decide", tone: "p", card: true }, { id: "done", label: "Mark done", group: "more" }];
  assert.equal(advisedIn(one, { verb: "send_close", label: "Send and close" })?.id, "41:approve");
  assert.equal(advisedIn([{ id: "done", label: "Mark done", group: "more" }], { verb: "send_close", label: "Send and close" }), null);
});

test("a close-out's pair: Approve and close and Approve, on the one list, and the close-out's yes lights Approve and close", () => {
  assert.equal(label("send_close", "closeout"), "Approve and close");
  assert.match(hint("send_close", "closeout"), /^Runs what finishing it does on GitHub, sends the reply, then closes the task - its agent is stopped, and it stays open only while something else/);
  assert.ok(ALL_LABELS.includes("Approve and close"));
  const list = [{ id: "41:send_close", label: "Approve and close", group: "decide", tone: "p", card: true },
    { id: "41:approve", label: "Approve", group: "decide", tone: "s", card: true }, { id: "41:alt", label: "Decline", group: "decide", tone: "s", card: true }];
  assert.equal(advisedIn(list, { verb: "approve", label: "Approve" })?.id, "41:send_close");
  // ...a draft's Send stays Send: "send it" never lights Send and close
  const sends = [{ id: "41:send_close", label: "Send and close", group: "decide", tone: "p", card: true }, { id: "41:approve", label: "Send", group: "decide", tone: "s", card: true }];
  assert.equal(advisedIn(sends, { verb: "approve", label: "Send" })?.id, "41:approve");
});

