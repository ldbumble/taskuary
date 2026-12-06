// ONE REVIEW IS ONE NODE, EVEN BETWEEN TWO READS (the HIPAA walk, 2026-12-06): his line set the waiting reply aside; the chat's read brought the
// card's view set_aside while the task's read still held the reply pending, and for that one frame the reply's own node and the moved-past node
// (both `rv:<id>`) were drawn - the card twice, its turn 374 -> 706 -> 375 px. The page's two producers, fed that exact sequence, give one node.
import test from "node:test";
import assert from "node:assert/strict";
import { isPassed, noteRead, oneNodeEach } from "../src/cardView.js";
import { replyCardShown } from "../src/sendState.js";

test("a reply set aside by his line, between the task's read and the chat's, is one node", () => {
  // the task's read, asked first: the reply waits, written
  const row = { ReviewId: 901, Kind: "draft", Status: "pending", DraftText: "Hi Gail, yes - Friday at 10 works.", CreatedAt: "2026-12-06 01:16:00",
    view: { id: 901, state: "pending", mark: "", waits: true, lit: true } };
  noteRead({ reviews: [row] }, 1);
  assert.equal(isPassed(row), false);
  // the chat's read, asked after his line: the same card, set aside
  noteRead({ items: [{ kind: "card", review: 901, view: { id: 901, state: "set_aside", mark: "aside", waits: false, lit: false } }] }, 2);
  // ...the task's row is not read again yet: both producers now claim it (TaskPage replyNode and passedCards)
  const replyNode = replyCardShown(row) ? [{ key: `rv:${row.ReviewId}`, rid: row.ReviewId, waits: true }] : [];
  const passed = [row].filter(isPassed).map((r) => ({ key: `rv:${r.ReviewId}`, rid: r.ReviewId, record: true }));
  assert.equal(replyNode.length + passed.length, 2);
  const nodes = oneNodeEach([...replyNode, ...passed]);
  assert.deepEqual(nodes.map((n) => n.key), ["rv:901"]);
  assert.equal(nodes.filter((n) => n.rid === 901).length, 1);
});

test("nodes of different keys all stand, in their order", () => {
  assert.deepEqual(oneNodeEach([{ key: "rv:1" }, { key: "batch:2" }, { key: "rv:1" }, { key: "passed:3" }]).map((n) => n.key), ["rv:1", "batch:2", "passed:3"]);
});
