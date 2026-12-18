// A SYSTEM HE APPROVES FOR A TASK (the owner, 2026-12-18): the card names the computer and account, says exactly what his yes covers -
// reading, never a write or a secret - and offers it only where every selected command is one a system's yes could cover.
import test from "node:test";
import assert from "node:assert/strict";
import { disclosure, folderLine, GRANT_SAID } from "../src/systemAccess.js";

const offer = (system, transport = "ssh") => ({ scope: "s-" + system, life: "l", system, account: "alex", transport });
const row = (id, p) => ({ ReviewId: id, Kind: "action", Status: "pending", DraftText: JSON.stringify({ action: "shell_act", cwd: "C:/work", ...p }) });

test("one system not yet approved is offered by name, beside Run once", () => {
  const d = disclosure([row(1, { command: "ssh build.northwind.example uptime", system_offer: offer("build.northwind.example") })], [1]);
  assert.equal(d.label, "Approve build.northwind.example and run"); assert.equal(d.once, true);
  assert.deepEqual(d.all.map((s) => [s.system, s.account, s.rows]), [["build.northwind.example", "alex", [1]]]);
});

test("a command no system's yes could cover - a write - offers nothing: its card is the plain Approve", () => {
  const rows = [row(1, { command: "hostname", system_offer: offer("DESK-1", "local") }), row(2, { command: "git commit -m wip" })];
  assert.deepEqual([disclosure(rows, [1, 2]).label, disclosure(rows, [1, 2]).once], ["", false]);
  assert.equal(disclosure(rows, [1]).label, "Approve DESK-1 and run");
});

test("a system already approved on this task is not asked for again", () => {
  const d = disclosure([row(1, { command: "hostname", system_offer: offer("DESK-1", "local"), access_id: "g1" })], [1]);
  assert.deepEqual([d.label, d.once, d.all[0].existing], ["", true, true]);
});

test("the card says what his yes covers: reading - never a write, never a secret", () => {
  assert.match(GRANT_SAID, /read there as you for the rest of this task/);
  assert.match(GRANT_SAID, /writes, changes, deletes, sends, pays, installs or deploys still asks every time/);
  assert.match(GRANT_SAID, /so does a script/);
  assert.match(GRANT_SAID, /keys, sign-in files, environment and clipboard/);
  assert.doesNotMatch(GRANT_SAID, /haven.t seen/);
});

test("where a line runs is said one way, with its separator", () => {
  assert.equal(folderLine({ cwd: "C:/work", system_offer: offer("DESK-1", "local") }), "Working folder · C:/work");
  assert.equal(folderLine({ cwd: "C:/work", system_offer: offer("build.northwind.example") }), "Started from · C:/work");
});
