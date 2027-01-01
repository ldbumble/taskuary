import test from "node:test";
import assert from "node:assert/strict";
import { cliCardOf, disconnectLine, harnessPress, toolUpdateLine } from "../src/cliCard.js";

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
  assert.deepEqual(cliCardOf(clis), { state: "off", desc: "2 installed on this computer, none connected yet" });
  clis[0].configured = true;
  assert.deepEqual(cliCardOf(clis), { state: "on", desc: "Connected: Claude Code" });
  // a saved connection to a CLI that is not on this machine is not "Connected" (a fresh install, 2026-10-20)
  assert.equal(cliCardOf([{ name: "claude", label: "Claude Code", installed: false, configured: true }]).state, "off");
  assert.equal(cliCardOf([]).state, "off");
  assert.deepEqual(cliCardOf(null), {});
});


test("a card whose Disconnect signs his own terminal out says so before the press", () => {
  const c = { label: "Cursor CLI", configured: true, signs_out: "terminal" };
  assert.match(disconnectLine(c), /^Disconnect also signs Cursor CLI out in your own terminal/);
  for (const x of [{ ...c, signs_out: "agents" }, { ...c, signs_out: "" }, { ...c, configured: false }, null]) assert.equal(disconnectLine(x), "");
});
