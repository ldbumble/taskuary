import assert from "node:assert/strict";
import test from "node:test";
import { turnHeads, agentPills } from "../src/chatStream.js";
import { debateChoices, debateBody, swarmChoice, swarmBody, swarmWait } from "../src/debate.js";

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
  assert.deepEqual(turnHeads(turns, null, true).map(t => t.head), [0, 1, 2]);
});

test("a head is its row's own agent: nothing is read off the turn before", () => {
  // the live shape: his line replaced a started turn, and the turn that answered it went on in a `cont` row
  const t = (id, speaker, seat, more = {}) => ({ id, kind: "turn", state: "done", text: "Result", ...(speaker ? { speaker, seat } : {}), ...more });
  const line = { id: "l", kind: "line", text: "And the totals?" };
  const items = [t("a", "Codex / right", 2), t("b", "Claude Code / left", 1, { cont: "a" }), line, t("b+3", "Claude Code / left", 1, { cont: "b" }), t("c", "", 0, { cont: "b+3" })];
  assert.deepEqual(turnHeads(items, null, true).flatMap((h, i) => (h ? [h.head] : [])), [0, 1, 1, 4], "one agent's rows share its head; a row that names nobody is under nobody's");
  const pills = agentPills(items, true);
  assert.deepEqual(["a", "b", "b+3"].map((id) => pills.get(id)), [{ seat: 2, text: "Codex \u00b7 right" }, { seat: 1, text: "Claude Code \u00b7 left" }, { seat: 1, text: "Claude Code \u00b7 left" }]);
  assert.equal(pills.has("c"), false, "and wears no pill");
});

// THE OWNER'S LIVE TASK, 2026-12-18: its agent came back by itself and the head over its answer said "Agent" - "the pill should say here ... the
// agent name". A task with one agent wears the same pill, in the one quiet tint; a row that names nobody keeps the head above
test("a task with one agent names it on every head, in the one quiet tint", () => {
  const t = (id, speaker) => ({ id, kind: "turn", state: "done", text: "Result", ...(speaker ? { speaker } : {}) });
  const items = [t("a", "Claude Code / fable"), t("b", "Claude Code / fable"), t("c", ""), t("d", "Claude Code / opus")];
  assert.deepEqual(turnHeads(items).map((h) => h.head), [0, 0, 0, 3], "one head while one agent works; another model's turn draws its own");
  const pills = agentPills(items);
  assert.deepEqual(["a", "d"].map((id) => pills.get(id)), [{ seat: 0, text: "Claude Code \u00b7 fable" }, { seat: 0, text: "Claude Code \u00b7 opus" }]);
  assert.equal(pills.has("c"), false, "a row that names nobody wears none");
});

test("rows written before rows said their seat keep each agent one steady tint", () => {
  const items = ["Claude Code / left", "Codex / right", "Claude Code / left"].map((speaker, id) => ({ id, speaker, kind: "turn", state: "done", text: "Result" }));
  assert.deepEqual([...agentPills(items, true).values()].map((p) => p.seat), [1, 2, 1]);
  const now = [...items, { id: 9, kind: "turn", state: "done", text: "Result", speaker: "Codex / right", seat: 1 }];
  assert.deepEqual([...agentPills(now, true).values()].map((p) => p.seat), [2, 1, 2, 1], "the seat a row records wins");
});

test("Swarm stays on the selected subscription and never chooses an API card", () => {
  const cli = { pick: "cli:claude", type: "cli", cmd: "claude", models: ["opus", "sonnet"] };
  assert.equal(swarmChoice([{ ...cli, signed_out: true }], cli), null);
  for (const pick of ["connector:9", "cli:card-1", "connector:hipaa", ""]) {
    assert.equal(swarmChoice([cli, { ...cli, pick }], { pick }), null);
  }
  const codex = { ...cli, pick: "cli:codex", cmd: "codex", models: ["gpt"] };
  assert.equal(swarmChoice([cli, codex], codex).pick, codex.pick);
  assert.deepEqual(swarmChoice([cli], {pick: cli.pick}), { swarm: true, pick: cli.pick, model: "" });
  assert.equal(swarmChoice([cli], { pick: cli.pick, model: "opus" }).model, "opus");
});


test("A subscription switch needs confirmation and cancel leaves the task alone", async () => {
  const { confirmProviderSwitch } = await import("../src/brainOptions.js");
  let calls = 0;
  const original = globalThis.window;
  globalThis.window = { confirm: () => { calls++; return false; } };
  try {
    const api = {pick: "connector:9"};
    assert.equal(confirmProviderSwitch([], "cli:claude", api), false);
    assert.equal(confirmProviderSwitch([], "cli:codex", {pick: "cli:claude"}), false);
    assert.equal(confirmProviderSwitch([{pick:"connector:2",type:"chatgpt"}], "connector:2", api), false);
    assert.equal(confirmProviderSwitch([], "cli:codex", {pick:"cli:codex"}), true);
    assert.equal(confirmProviderSwitch([], "connector:3", api), true);
    assert.equal(calls, 3);
  } finally { globalThis.window = original; }
});

test("Swarm sends the vision and only the explicitly chosen perspectives", () => {
  const cli = { swarm: true, pick: "cli:codex", model: "gpt" };
  assert.equal(swarmBody(null, cli), null);
  assert.equal(swarmBody(cli, {...cli, pick: "cli:claude"}), null);
  assert.deepEqual(swarmBody(cli, cli), {...cli, vision: "", perspectives: [], interview: false, saveSwarmSkill: false});
  const choice = {...cli, vision: "Test timer", perspectives: ["skeptic"], interview: true, saveSwarmSkill: true};
  assert.deepEqual(swarmBody(cli, choice), choice);
});

// The owner, 2026-12-27: "when i hit new the agent swarms did not show up for a second then it did why?"
test("Agent Swarms holds its place while its AI's sign-in is asked", () => {
  assert.match(swarmWait("cli:claude", null), /Checking/, "greyed, never missing, until the answer lands");
  assert.match(swarmWait("cli:claude", { ok: false }), /subscription/, "and says why where it cannot be used");
  assert.equal(swarmWait("cli:claude", { ok: true }), "");
  assert.equal(swarmWait("", null), "", "an AI that has no swarm shows no button");
});
