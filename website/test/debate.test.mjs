import assert from "node:assert/strict";
import test from "node:test";
import { turnHeads } from "../src/chatStream.js";
import { debateChoices, debateBody } from "../src/debate.js";

test("Debate sends two concrete models and never falls through to Auto", () => {
  const choices = debateChoices([
    { pick: "cli:claude", models: ["a", { id: "b", label: "B" }] },
    { pick: "cli:codex", models: ["c"] },
    { pick: "cli:claude", signed_out: true, models: ["gone"] },
    { pick: "connector:1", label: "Team gateway", model: "other" },
    { pick: "connector:2", ready: false, model: "offline" },
  ]);
  assert.equal(choices.length, 4);
  assert.ok(choices[3].label.includes("Team gateway"));
  assert.equal(debateBody(choices, {first: choices[3], partner: choices[0]}).model, "other");
  const [a, b, c] = choices;
  for (const first of [a, c]) {
    assert.deepEqual(debateBody(choices, { first, partner: b }), {
      pick: first.pick, model: first.model, partner: { pick: "cli:claude", model: "b" },
    });
  }
  assert.equal(debateBody(choices, { first: a, partner: a }), null);
  assert.equal(debateBody([a], { first: a, partner: b }), null);
  assert.equal(debateBody(choices, null), null);
});

test("consecutive agents keep their own names above their replies", () => {
  const turns = ["Claude", "Codex", "Claude"].map((speaker, id) =>
    ({ id, speaker, kind: "turn", state: "done", text: "Result" }));
  assert.deepEqual(turnHeads(turns).map(t => t.head), [0, 1, 2]);
});
