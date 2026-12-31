// Setup's "What AI do you have?" kept its own copy of the Connections AI shelf, and Google Vertex AI and Meta landed on the shelf only
// (the owner, 2026-10-15: "google vertex ai does not show up like in the connection tab why are some missing?"). One list now.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { AI_SHELF, AI_WHY, KEY_SHELF, SETUP_AI, signInOrder } from "../src/aiShelf.js";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("setup offers every AI on the Connections shelf that can sort mail", () => {
  assert.ok(SETUP_AI.includes("vertex_ai") && SETUP_AI.includes("meta"));
  assert.deepEqual(AI_SHELF.filter((t) => !SETUP_AI.includes(t)), ["chatgpt", "typesafe", "subq"]);
});

// a newcomer met "Anthropic API" and "Azure OpenAI" first, and the line named Claude while its card stood in the last row (2026-12-31)
test("setup leads with what one signs in to, what is on this computer first, and what it cannot have last", () => {
  const c = (key, more) => ({ key, ...more }), all = [c("cli-gemini"), c("c3", { type: "hipaa_ai" }), c("cli-copilot"), c("cli-codex"), c("c1", { type: "chatgpt" }), c("cli-claude")];
  const order = (...changed) => signInOrder(all.map((x) => ({ ...x, ...changed.find((y) => y.key === x.key) }))).map((x) => x.type || x.key);
  assert.deepEqual(order(), ["cli-claude", "chatgpt", "cli-codex", "cli-gemini", "cli-copilot", "hipaa_ai"]);
  assert.equal(order(c("cli-codex", { here: true }))[0], "cli-codex"); assert.equal(order(c("cli-claude", { cannot: true })).at(-1), "cli-claude");
  assert.deepEqual([...KEY_SHELF, "hipaa_ai"].sort(), [...SETUP_AI].sort(), "no AI is on neither shelf");
});
