import test from "node:test";
import assert from "node:assert/strict";
import { chatReplyShown } from "../src/agentSummary.js";

test("the chat's Suggested reply stands only once a reply is in it, never over a bare To line", () => {
  const replyMessage = { MessageId: 1, FromName: "Ray Colton" };
  assert.equal(chatReplyShown({ replyMessage }), false);
  assert.equal(chatReplyShown({ replyMessage, pendingReview: { ReviewId: 3 } }), true);
  assert.equal(chatReplyShown({ replyMessage, sentReview: { ReviewId: 3 } }), true);
  assert.equal(chatReplyShown({ pendingReview: { ReviewId: 3 } }), false);
});
