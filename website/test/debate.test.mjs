import assert from "node:assert/strict";
import test from "node:test";
import { debateChoices, debateBody } from "../src/debate.js";

test("Debate sends two concrete models and never falls through to Auto", () => {
  const choices = debateChoices([
    { pick: "cli:claude", models: ["a", { id: "b", label: "B" }] },
    { pick: "cli:codex", models: ["c"] },
    { pick: "cli:claude", signed_out: true, models: ["gone"] },
    { pick: "connector:1", models: ["other"] },
  ]);
  assert.equal(choices.length, 3);
  const [a, b, c] = choices;
  for (const builder of [a, c]) {
    assert.deepEqual(debateBody(choices, { builder, reviewer: b }), {
      pick: builder.pick, model: builder.model, reviewer: { pick: "cli:claude", model: "b" },
    });
  }
  assert.equal(debateBody(choices, { builder: a, reviewer: a }), null);
  assert.equal(debateBody([a], { builder: a, reviewer: b }), null);
  assert.equal(debateBody(choices, null), null);
});
