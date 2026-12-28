// PREPARE ON A MEETING (the owner, 2026-10-25: "add prepare that creates agent to research about person and topic through your mails"):
// the row's button beside Next, named by buttons.json, grouped with the agent's verbs - so on a narrow row it folds behind the ▾ and
// Next never does. Its press is the ordinary proposal road (runChip -> proposeDirect, concierge.AUTO), never a road of its own.
import test from "node:test";
import assert from "node:assert/strict";

import { label, hint, liveVerb } from "../src/buttons.js";
import { typeOf, phoneRow } from "../src/actionRow.js";
import { afterConfirm, afterExecute } from "../src/proposalCard.js";

test("Prepare is a button of the one list, and the old Prep me stays gone", () => {
  assert.equal(label("prepare"), "Prepare");
  assert.match(hint("prepare"), /writes to nobody/);
  assert.equal(liveVerb("prep"), null);
});

test("on the row it is an agent's verb, and a phone row keeps Next apart from it", () => {
  assert.equal(typeOf({ id: "w:prepare" }), "agent");
  const prep = { id: "w:prepare", group: "decide", tone: "s", label: "Prepare" };
  const ph = phoneRow({ decide: [prep], agent: [], more: [] });
  assert.deepEqual(ph.shown, [prep]);
});

test("its press opens the task its agent works in, started now or at work already", () => {
  const p = { kind: "calendar.prepare", key: "meeting:1", params: { key: "meeting:1" } };
  for (const outcome of [{ started: true, taskId: 41 }, { started: false, existing: true, taskId: 41 }]) {
    assert.equal(afterConfirm(p, afterExecute(p, { status: "done", outcome }), "meeting:1"), "watch");
  }
});
