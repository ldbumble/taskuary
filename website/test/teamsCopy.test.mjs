import test from "node:test";
import assert from "node:assert/strict";
import { copyDraft, landedSend } from "../src/press.js";
import { isOpen, isWent, viewOf } from "../src/cardView.js";

test("Teams copy settles only after the edited words reach the clipboard", async () => {
  const actions = [];
  let release;
  const clipboard = { writeText: text => new Promise(resolve => { actions.push(text); release = resolve; }) };
  const copied = copyDraft("teams", "Friday", verb => actions.push(verb), clipboard);
  assert.deepEqual(actions, ["Friday"]);
  release();
  await copied;
  assert.deepEqual(actions, ["Friday", "copy"]);
  const row = { ReviewId: 88, Status: "copied", DecidedBy: "owner", Kind: "draft" };
  assert.equal(viewOf(row).mark, "copied");
  assert.equal(isOpen(row), false);
  assert.equal(isWent(row), false);
  assert.equal(landedSend({ ok: true, status: "copied" }), false);
});

test("clipboard rejection, missing clipboard and other channels never settle the card", async () => {
  let presses = 0;
  const press = () => presses++;
  await assert.rejects(copyDraft("teams", "Friday", press, { writeText: async () => { throw Error("blocked"); } }));
  await assert.rejects(copyDraft("teams", "Friday", press, {}));
  await copyDraft("email", "Friday", press, { writeText: async () => {} });
  assert.equal(presses, 0);
});
