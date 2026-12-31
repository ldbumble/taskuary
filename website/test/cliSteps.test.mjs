// A coding tool's card on Connections walks the same numbered steps as setup's, each failure on its own step (the owner, 2026-12-31)
import test from "node:test";
import assert from "node:assert/strict";
import { cliSteps } from "../src/aiSteps.js";

const said = (x) => cliSteps({ signs: true, ...x })?.map((r) => `${r.key}:${r.state}`).join(" "), cli = (x) => ({ label: "Codex", installed: true, configured: true, ...x });
test("each step is lit in its turn, and one that failed says why on itself", () => {
  assert.equal(said({ cli: cli({ installed: false, configured: false }) }), "install:now connect:todo signin:todo check:todo");
  const no = cliSteps({ cli: cli({ installed: false, configured: false }), why: "npm is not here", signs: true }); assert.equal(no[0].state, "bad"); assert.equal(no[0].why, "npm is not here");
  assert.equal(said({ cli: cli({ configured: false }) }), "install:done connect:now signin:todo check:todo");
  assert.equal(said({ cli: cli(), signing: true }), "install:done connect:done signin:now check:todo");
  assert.equal(said({ cli: cli(), test: { busy: true } }), "install:done connect:done signin:todo check:now");
  const bad = cliSteps({ cli: cli(), test: { ok: false, error: "Not signed in" }, signs: true }); assert.deepEqual([bad[3].state, bad[3].why, bad[2].why], ["bad", "Not signed in", ""]);
  assert.equal(said({ cli: cli(), test: { ok: true } }), "install:done connect:done signin:done check:done");
  assert.equal(cliSteps({ cli: cli() }), null, "one that is connected and that nobody just tested is no walk");
  assert.equal(said({ cli: cli({ configured: false }), signs: false }), "install:done connect:now check:todo", "one with a key has no sign-in");
});
