import test from "node:test";
import assert from "node:assert/strict";
import { taskActivity } from "../src/taskActivity.js";

const message = { kind: "arrival", id: "m:1", at: "2026-12-12 09:00:00", who: "Erin", words: "Thank you" };
const reply = { kind: "turn", id: "t:2", cards: [{ what: "draft_reply", review: 7,
  row: { DeliveryState: "sent", DecidedAt: "2026-12-12 10:00:00" } }] };
const check = { kind: "turn", id: "t:3", at: "2026-12-12 11:00:00",
  steps: [{ name: "mcp__taskuary__check_back", text: "2026-12-31", status: "completed" }] };
const task = { CheckBackAt: "2026-12-31 07:00:00", Status: "open" };

test("the preview and jump follow the last actual activity, including a newer incoming message", () => {
  const items = [message, reply];
  const sent = taskActivity(task, items);
  assert.equal(sent.id, reply.id);
  assert.equal(sent.review, 7);
  assert.match(sent.text, /^You replied/);
  items.push(check);
  assert.equal(taskActivity(task, items).id, check.id);
  assert.match(taskActivity(task, items).text, /^Checks back/);
  assert.equal(taskActivity({}, items).id, reply.id);
  items.push({ ...message, at: "2026-12-13 10:30:00", id: "m:4", words: "One more question" });
  assert.equal(taskActivity(task, items).text, "Erin: One more question");
  assert.equal(taskActivity(task, items).id, "m:4");
});

test("a failed send, failed check-back or cancelled schedule cannot hide mail", () => {
  const items = [message, { ...reply, cards: [{ ...reply.cards[0], row: { DeliveryState: "failed" } }] },
    { ...check, steps: [{ ...check.steps[0], status: "failed" }] }];
  assert.equal(taskActivity(task, items).id, message.id);
  assert.equal(taskActivity({ Status: "done" }, [...items, { id: "p:5", kind: "press", closes: true,
    text: "You marked it done.", at: "2026-12-14 09:00:00" }]).id, "p:5");
});
