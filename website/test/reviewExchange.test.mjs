import assert from "node:assert/strict";
import test from "node:test";
import { eventsOf, turnParts } from "../src/chatStream.js";

test("review exchanges survive live and saved steps and render only as text", () => {
  const x = { primary: "Codex", reviewer: "Claude", question: "Check?", context: "", round: 1, files: ["plan.md"], answer: "Check the date." };
  const step = { k: "tool", name: "review_exchange", status: "completed", output: JSON.stringify(x) };
  for (const live of [true, false]) {
    const parts = turnParts(eventsOf([step], live));
    assert.equal(parts.length, 1);
    assert.deepEqual(parts[0].exchange, x);
  }
  for (const output of ["{", JSON.stringify({ ...x, answer: {} })])
    assert.ok(!turnParts(eventsOf([{ ...step, output }], false)).some(p => p.type === "exchange"));
});
