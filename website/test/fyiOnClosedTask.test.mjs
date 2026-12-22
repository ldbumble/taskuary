// A LINE FILED ONTO A CLOSED TASK OPENS AS ITS MESSAGE (the owner, 2026-11-29: "it opens as message combined with the other ones if applicable
// instead of opening the agent screen"): the server's row is the message with the task a fact on it (processing_unread.filed_news `kept_on`, no
// `tid`) - drawn as every FYI is, with Reply and Send to agent, and a line of the FYI handful beside the others. Invented Northwind people only.
import test from "node:test";
import assert from "node:assert/strict";

import { cardFor, showsTask } from "../src/funnelPile.js";
import { arrivalHand, arrivalMoves, ownReplies } from "../src/itemHand.js";

const kept = { key: "filed:59", kind: "fyi", lane: "fyi", mid: 59, kept_on: 37, filed: true, replies: true, own_reply: true, who: "Erin Blake",
  title: "Erin Blake wrote on Send Erin the August statement (closed): Thanks, got it" };
const other = { key: "msg:60", kind: "fyi", lane: "fyi", mid: 60, who: "Marcus Reed", title: "FW: Quarterly newsletter", replies: false };

test("opened from the rail it is the FYI view, never the closed task's agent screen", () => {
  assert.equal(cardFor(kept), "message");
  assert.equal(showsTask(kept, cardFor(kept)), false);
  assert.equal(showsTask({ ...kept, tid: 37 }, cardFor(kept)), true, "the task's id is what drew the agent screen");
});

test("it offers Reply beside Send to agent, as every FYI does", () => {
  assert.deepEqual(arrivalMoves(kept), ["regular_agent"]);
  assert.equal(ownReplies(kept), true);
});

test("in the FYI handful it is one of the lines, its Send to agent putting it on the box first with the others", () => {
  const batch = { key: `fyis:${other.key},${kept.key}`, kind: "fyis", lane: "fyi", items: [other, kept] };
  assert.equal(cardFor(batch), "fyis");
  const hand = arrivalHand(kept, batch.items, {}, null);
  assert.deepEqual(hand.items.map((i) => i.key), [kept.key, other.key]);
});
