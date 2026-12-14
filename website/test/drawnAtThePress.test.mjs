// EVERY PRESS DRAWS BEFORE IT ASKS (the owner, 2026-12-14: "i need this perfectly snappy. test every button in the entire app."): each press
// below drew nothing until the server answered - a switch flipped after its save and two re-reads, a pick after its operation, a stop after
// its turn ended. Each now sets what it draws before its first await; the answer after it is still what is stored (a refusal goes back).
// docs/plans/button-latency.md lists every button and which of these it is.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
// the handler's body from its start up to its first `await` (or, where it awaits nothing, its first 600 characters)
const beforeAsk = (f, start) => { const s = src(f), i = s.indexOf(start); assert.ok(i >= 0, `${f}: ${start}`);
  const body = s.slice(i, i + 1500), j = body.indexOf("await "); return j >= 0 ? body.slice(0, j) : body.slice(0, 600); };

const PRESSES = [
  ["SettingsView.jsx", "const saveSetting = async (name, value, el) => {", /setSettings\(/, "a Settings switch, select or knob"],
  ["SettingsView.jsx", "const togglePolicy = async (p) => {", /setPolicies\(/, "a rule's switch"],
  ["TaskPage.jsx", "const change = async (kind, params) => {", /setDetail\(/, "Who does it / Priority"],
  ["TaskPage.jsx", "const tick = async (s) => {", /setSteps\(/, "a goal's step tick"],
  ["TaskPage.jsx", "const judge = async (patch) => {", /setDetail\(/, "a correction of how hard the work is, or its data"],
  ["RouteRules.jsx", "const save = async (patch, shown = patch) => {", /setP\(/, "an AI route switch"],
  ["ReportsView.jsx", "const switchOn = async (s) => {", /setSources\(/, "a report's clock"],
  ["WorkflowEditor.jsx", "const toggle = async () => {", /setOnNow\(/, "a routine's clock"],
  ["CheckBackChip.jsx", "const cancel = async () => {", /setGone\(cb\.at\)/, "a check-back's x"],
  ["AssistantView.jsx", "const cancelProposal = async (p) => {", /setMsgs\(/, "a proposal's Cancel"],
  ["AssistantView.jsx", "const chatAi = async (pick) => {", /setState\(/, "the chat's model pick"],
];

for (const [f, start, drawn, what] of PRESSES)
  test(`${what} is drawn before it asks the server`, () => assert.match(beforeAsk(f, start), drawn, `${f}: ${what}`));

test("the run clock's x reads Stopping… at its press", () => {
  const s = src("RunClock.jsx");
  assert.match(s, /onClick=\{\(\) => \{ setStopping\(true\); stop\(\); \}\}/);
  assert.match(s, /Stopping…/);
});

test("a section heading is its first row's press, drawn at once, when the rail the page holds has one", () => {
  const s = src("AssistantView.jsx"), i = s.indexOf("const walkSection = (level) => {"), body = s.slice(i, s.indexOf("};", i));
  assert.match(body, /\.find\(\(i\) => levelOf\(i\) === level && !i\.settling\)/);
  assert.match(body, /if \(first\) railPress\(first\.key\);\s*else surface\(/);
});
