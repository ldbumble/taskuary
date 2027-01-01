import test from "node:test";
import assert from "node:assert/strict";
import { normalizeBrainOptions } from "../src/brainOptions.js";

test("old profile-shaped brain rows collapse to one choice per CLI", () => {
  const rows = [
    { value: "", label: "auto" },
    { value: "cli:coding", label: "claude · coding", models: [] },
    { value: "cli:researcher", label: "claude · researcher", models: [] },
    { value: "cli:copilot", label: "copilot · copilot", models: [] },
  ];
  const models = {
    coding: { cli: "claude", choices: ["opus", "sonnet"] },
    researcher: { cli: "claude", choices: ["opus", "sonnet"] },
    copilot: { cli: "copilot", choices: ["auto", "gpt-5.4"] },
  };
  const got = normalizeBrainOptions(rows, models, ["cli:researcher"]);
  assert.deepEqual(got.map((r) => r.label), ["claude", "auto", "copilot"]);
  assert.equal(got[0].value, "cli:researcher");
  assert.deepEqual(got[2].models, ["auto", "gpt-5.4"]);
});

// ONE NAME PER AI (decided 2026-11-12): the server's name for a CLI is drawn as it comes - "Claude Code", never "claude (on this computer)"
test("a CLI keeps the one name the server gives it", () => {
  const got = normalizeBrainOptions([{ value: "cli:claude", label: "Claude Code" }, { value: "cli:codex", label: "OpenAI Codex CLI" }], { claude: { cli: "claude" }, codex: { cli: "codex" } });
  assert.deepEqual(got.map((r) => r.label), ["Claude Code", "OpenAI Codex CLI"]);
});

test("API connector choices are not rewritten", () => {
  const row = { value: "connector:7", label: "Azure OpenAI", models: [] };
  assert.deepEqual(normalizeBrainOptions([row]), [row]);
});

// EVERY BOX'S PICKER IS ONE (the owner, 2027-01-01: "the same across every single prompt box"): what a task's box offers is read here
import { LEADS, switchChoices as choicesOf, taskAi } from "../src/brainOptions.js";

const BRAINS = [
  { pick: "cli:claude", label: "Claude Code", type: "cli", cmd: "claude", model: "opus", models: ["opus", "sonnet"], ready: true },
  { pick: "cli:codex", label: "OpenAI Codex CLI", type: "cli", cmd: "codex", model: "gpt-6.2", models: ["gpt-6.2"], ready: true },
  { pick: "cli:gemini", label: "Gemini CLI", type: "cli", cmd: "gemini", models: [], ready: true },
  { pick: "cli:card-4", label: "A card", type: "cli", cmd: "claude", models: [], ready: true },
  { pick: "connector:4", label: "Azure OpenAI", type: "azure", models: [], ready: true },
];
const agents = { generalBrains: BRAINS, codingOptions: [], brainModels: {}, agentsRead: true };

test("a swarm's box offers the AIs that can lead one and names its lead, no helper", () => {
  const ask = taskAi({ task: { Kind: "general", SwarmPick: "cli:codex" }, detail: { willRun: { pick: "connector:4", model: "x" } }, agents });
  assert.equal(ask.current, "cli:codex");
  assert.deepEqual([...new Set(choicesOf(ask).rows.map((r) => r.pick))], ["cli:claude", "cli:codex"]);
  assert.match(LEADS, /leads this swarm/);
});

test("a task's box names what ran last, else what will; two agents sharing a task have no one AI to pick", () => {
  const task = { Kind: "general" };
  assert.equal(choicesOf(taskAi({ task, detail: { willRun: { pick: "cli:claude", model: "opus" } }, agents })).said, "Claude Code · opus");
  const on = taskAi({ task, detail: { ranOn: { pick: "cli:codex", model: "gpt-6.2" }, willRun: { pick: "cli:claude" } }, agents });
  assert.deepEqual([on.current, on.model], ["cli:codex", "gpt-6.2"]);
  assert.equal(taskAi({ task: { Kind: "general", AgentPair: "{}" }, agents }), null);
});

// HAND THE TASK TO ANOTHER AI (the owner, 2026-11-18): every AI ready, each with its models, the one at work marked - greyed with its reason
// where there is nothing else to hand it to
test("the task's AI switch lists every ready AI and its models, the one at work marked", async () => {
  const { switchChoices } = await import("../src/brainOptions.js");
  const generalBrains = [{ pick: "cli:claude", label: "Claude Code", models: [{ id: "opus", label: "Opus" }] },
    { pick: "cli:codex", label: "Codex CLI", models: [{ id: "gpt-6.2", label: "gpt-6.2" }] }, { pick: "connector:4", label: "Azure OpenAI", models: [] }];
  const got = switchChoices({ generalBrains, current: "cli:claude", model: "opus" });
  assert.deepEqual(got.rows.map((r) => [r.pick, r.model, !!r.now]),
    [["cli:claude", "", false], ["cli:claude", "opus", true], ["cli:codex", "", false], ["cli:codex", "gpt-6.2", false], ["connector:4", "", false]]);
  assert.equal(got.said, "Claude Code · opus"); assert.equal(got.why, "");
  // a coding task: its CLIs (models from brain_models) and its AI cards; one not ready is no choice
  const coding = switchChoices({ coding: true, current: "cli:claude", brainModels: { codex: { models: [{ id: "gpt-6.2" }] } }, generalBrains,
    codingOptions: [{ value: "cli:claude", key: "claude", kind: "cli", label: "Claude Code", ready: true },
      { value: "cli:codex", key: "codex", kind: "cli", label: "Codex CLI", ready: true }, { value: "cli:gemini", key: "gemini", kind: "cli", label: "Gemini", ready: false }] });
  assert.deepEqual(coding.rows.map((r) => r.pick + "/" + r.model), ["cli:claude/", "cli:codex/", "cli:codex/gpt-6.2"]);
  assert.ok(coding.rows[0].now);
  // nothing else to hand it to: greyed, with the reason
  assert.match(switchChoices({ generalBrains: [{ pick: "cli:claude", label: "Claude Code" }], current: "cli:claude" }).why, /Only one AI is ready/);
  // the 2026-11-18 walk: one AI listed sixteen models - each AI shows its few, the one at work always, the rest folded under More models
  const many = Array.from({ length: 16 }, (_, i) => ({ id: `m${i}`, label: `Model ${i}` }));
  const long = switchChoices({ generalBrains: [{ pick: "cli:claude", label: "Claude Code", models: many }, { pick: "cli:codex", label: "Codex CLI", models: [] }],
    current: "cli:claude", model: "m9" });
  assert.deepEqual(long.rows.filter((r) => !r.more).map((r) => r.model), ["", "m0", "m1", "m2", "m9", ""]);
  assert.equal(long.rows.filter((r) => r.more).length, 12);
  assert.match(switchChoices({ generalBrains: [] }).why, /No AI is connected/);
  // the owner's live app, 2026-11-23: a task on Codex carrying a Claude model read "Codex CLI · claude-sonnet-5-5" with Codex's default ticked
  const mixed = switchChoices({ generalBrains, current: "cli:codex", model: "claude-sonnet-5-5" });
  assert.equal(mixed.said, "Codex CLI"); assert.deepEqual(mixed.rows.filter((r) => r.now).map((r) => r.pick + "/" + r.model), ["cli:codex/"]);
});
