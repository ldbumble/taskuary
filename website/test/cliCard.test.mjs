import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { cliCardOf, harnessPress, toolUpdateLine } from "../src/cliCard.js";

test("an AI card offers its harness's own Install where it is missing and Update where it is here - the card is where a reinstall is pressed", () => {
  const h = { install: "codex", label: "Codex", installed: false, installable: true, updatable: false, fault: false };
  assert.deepEqual(harnessPress(h), { verb: "install", label: "Install Codex", ing: "Installing…", loud: true });
  assert.deepEqual(harnessPress({ ...h, installed: true, updatable: true }), { verb: "update", label: "Update Codex", ing: "Updating…", loud: false });
  // ...a Codex that will not start is the card's move: drawn as it
  assert.equal(harnessPress({ ...h, installed: true, updatable: true, fault: true }).loud, true);
  assert.equal(harnessPress({ ...h, installable: false }), null);
  assert.equal(harnessPress(null), null);
});

test("the CLI agents card is on only when a CLI is connected; installed alone is off and says so", () => {
  const clis = [{ name: "claude", label: "Claude Code", installed: true, configured: false }, { name: "codex", label: "OpenAI Codex CLI", installed: true, configured: false },
    { name: "qwen", label: "Qwen Code", installed: false, configured: false }];
  assert.deepEqual(cliCardOf(clis), { state: "off", desc: "2 installed on this computer · none connected - open to connect one" });
  clis[0].configured = true;
  assert.deepEqual(cliCardOf(clis), { state: "on", desc: "Connected: Claude Code" });
  // a saved connection to a CLI that is not on this machine is not "Connected" (a fresh install, 2026-10-20)
  assert.equal(cliCardOf([{ name: "claude", label: "Claude Code", installed: false, configured: true }]).state, "off");
  assert.equal(cliCardOf([]).state, "off");
  assert.deepEqual(cliCardOf(null), {});
});


// agent-browser's card says when npm has a newer one, with the command to run (clis.tools `update`, the owner 2026-11-07); current or
// unknown says nothing
test("a tool behind npm's latest says update available, a current or unchecked one says nothing", () => {
  const t = { name: "agent-browser", install: "npm install -g agent-browser", installed: true, version: "0.5.0", latest: "0.6.1", update: "0.6.1" };
  assert.equal(toolUpdateLine(t), "Update available: agent-browser 0.5.0 is here, 0.6.1 is out - run npm install -g agent-browser@latest");
  assert.equal(toolUpdateLine({ ...t, update: "" }), "");
  assert.equal(toolUpdateLine({ ...t, installed: false }), "");
  assert.equal(toolUpdateLine(null), "");
  for (const f of ["AgentsPanel.jsx", "ConnectorsView.jsx"]) assert.ok(readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8").split("toolUpdateLine").length > 2, f);   // imported, and drawn
});
