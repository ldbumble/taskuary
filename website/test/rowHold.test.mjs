// THE ROW WAITS FOR ITS DECISION (the dead-end walk's STILL, 2026-10-23): the rule lights a button on every item now, and a row drawn
// before its decision landed reshuffled under the owner's hand - a lit verb kept in view pushed its neighbour into the ▾ (an invite's
// Decline, a waiting task's Hand it to a person). A decision that lights nothing on purpose leaves a mark the walk can tell from a missing one.
// ...AND IT DRAWS ONCE (the owner, 2026-10-27: "there were no buttons on the bottom, then it reloaded the buttons"): the wait hid the row
// (visibility) - an empty bar between two full ones. The row the owner was looking at stays drawn while the new one is not whole
// (actionRow.useRowHold), and the new one comes up in one step; browser/row-draws-once.test.mjs records it per frame.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ROW_HOLD_MS, heldOff, heldRow, rowDrawable, rowReady, sameRow } from "../src/actionRow.js";

const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

test("the row is whole when the item's verbs are up, the walk move is over and the Factory's read after the last press is in", () => {
  const list = [{ id: "next" }, { id: "reply", at: "b" }];
  assert.equal(rowReady({}), true, "nothing on the table, nothing left: nothing to wait for");
  assert.equal(rowReady({ leaving: "a" }), false, "a press leaving an item with nothing up yet waits");
  assert.equal(rowReady({ key: "a", leaving: "a", read: { key: "a" }, list: [{ id: "x", at: "a" }] }), false, "the item being left is not the new one");
  assert.equal(rowReady({ key: "b", read: { key: "b" }, list }), true);
  assert.equal(rowReady({ key: "b", read: { key: "b" }, list, moving: true }), false, "the walk move's answer still decides what is lit");
  assert.equal(rowReady({ key: "b", read: { key: "a" }, list }), false, "the Factory's read is the last item's");
  assert.equal(rowReady({ key: "b", read: { key: "b", round: 1 }, list, round: 2 }), false, "a read made before the last press");
  assert.equal(rowReady({ key: "b", read: { key: "b", round: 2 }, list, round: 2 }), true);
  assert.equal(rowReady({ key: "b", read: { key: "b" }, list: [{ id: "next" }, { id: "send", at: "a" }] }), false, "another item's verbs are not this one's row");
  // ...and what the wait may give way to: the item's own verbs, never a lone Next between two items
  assert.equal(rowDrawable({ key: "b", list: [{ id: "floor:next" }] }), false, "the floor's Next is no item's row");
  assert.equal(rowDrawable({ key: "r", list: [{ id: "next" }, { id: "w:mine" }], keyed: false }), true, "a report's card registers no key: its verbs are the row");
  assert.equal(rowDrawable({ key: "r", list: [{ id: "next" }, { id: "w:mine" }] }), false, "a task's are keyed: none yet is no row");
  assert.equal(rowDrawable({ key: "b", list }), true);
  assert.ok(ROW_HOLD_MS > 0 && ROW_HOLD_MS <= 600);
});

test("the held row follows the live one only for the same buttons of the same item", () => {
  const a = { list: [{ id: "reopen", label: "Reopen task", at: "t" }] }, busy = { list: [{ id: "reopen", label: "Reopening…", disabled: true, at: "t" }] };
  assert.ok(sameRow(a, busy), "a label turned to its busy word is the same row");
  assert.ok(!sameRow(a, { list: [{ id: "reopen", at: "u" }] }), "the same verb of another item is not");
  assert.ok(!sameRow(a, { list: [{ id: "done", at: "t" }] }));
});

// THE BLANK BEAT ON BACK (the visual audit, 2026-11-13): Back from a report to a task drew the task's header with no buttons for 0.3-0.8 s.
// The held row was the report's, laid on the report's one pane; the task lays Came from and the chat, so nothing held had a pane to stand
// on. Where the held row lays other panes than the live one, the live item's own buttons stand, greyed until the hold lets go
test("a held row laid on other panes gives way to the new item's own buttons, greyed", () => {
  const kept = { list: [{ id: "next", group: "next" }, { id: "r:mine", group: "more" }], lay: { all: "report", keys: ["from", "report"] } };
  const now = { list: [{ id: "next", group: "next", disabled: true }, { id: "done", group: "more", at: "t", laid: { open: "from" } },
    { id: "remind", group: "more", at: "t", laid: { open: "from" } }] };
  const { verbs, liveOf } = heldRow(kept, now), by = (id) => verbs.list.find((v) => v.id === id);
  assert.ok(by("done") && by("remind"), "the task's own buttons stand on its own panes, not a blank header");
  assert.ok(by("done").disabled && by("done").inert && !by("r:mine"), "...greyed while the hold is on, the report's gone");
  assert.equal(liveOf("done"), undefined, "...and a press on one runs nothing yet");
  assert.ok(by("next").disabled, "Next stays as the live one is");
  // ...the same panes (task to task): the held row stands as before
  const prev = { list: [{ id: "next", group: "next" }, { id: "done", group: "more", at: "s", laid: { open: "from" } }] };
  assert.ok(heldRow(prev, now).verbs.list.some((v) => v.id === "done" && v.at === "s"), "a task left for a task keeps its row held");
});

// A report opened from a task (2026-12-29): its Share came a beat before its strip did, was drawn as a line over the page, and the page sprang up 34px
test("a held row draws nothing of an item that has not said where its buttons stand", () => {
  const kept = { list: [{ id: "next", group: "next" }, { id: "done", group: "more", at: "t", laid: { open: "agent" } }] };
  const now = { list: [{ id: "next", group: "next" }, { id: "share", group: "more", at: "r" }] };
  assert.deepEqual(heldRow(kept, now).verbs.list.map((v) => v.id), ["next"], "no line of its own over the page");
  now.list[1].laid = { open: "agent" };
  assert.ok(heldRow(kept, now).verbs.list.some((v) => v.id === "share" || v.id === "done"), "its strip up: the buttons stand on it");
});
