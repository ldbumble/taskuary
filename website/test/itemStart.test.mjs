// HIS WORDS ON AN ITEM START ITS TASK, IN THE ITEM'S PLACE (the owner, 2026-11-30: "the whole view DISAPPEARED", "the selected task on the canvas
// went to next advisor idea instead of sticking with the task i typed into", "it should have the advisor idea and then what i typed in").
import test from "node:test";
import assert from "node:assert/strict";
import { afterConfirm, afterExecute } from "../src/proposalCard.js";
import { arrivalHand } from "../src/itemHand.js";
import { withMine } from "../src/chatStream.js";

test("an Advisor idea sent to an agent opens its task - never a settle that walks on to the next item", () => {
  const p = { id: "op1", kind: "idea.act", target: 3, version: 1, params: { verb: "agent", instructions: "what does this mean for the close?", kind: "general" },
    settles: true, key: "processing:pi_idea", label: "Send to agent" };
  const out = afterExecute(p, { status: "done", outcome: { ideaId: 3, verb: "agent", taskId: 41, ref: "TQ-0041", dispatch: "assistant", started: true } });
  assert.equal(out.handoff, true);
  assert.equal(afterConfirm(p, out, "processing:pi_idea"), "watch");
  // ...and Not ours on the same idea is still the settle it was
  const no = { ...p, params: { verb: "dismiss" } };
  assert.notEqual(afterConfirm(no, afterExecute(no, { status: "done", outcome: { ideaId: 3, verb: "dismiss" } }), "processing:pi_idea"), "watch");
});

test("a handful's Send to agent starts on his exact words - the other lines ride beside them, never written into them", async () => {
  const items = [{ key: "msg:1", mid: 1, who: "Erin Blake", title: "Bank feed" }, { key: "msg:2", mid: 2, who: "Gail Moreno", title: "Payroll" },
    { key: "msg:3", mid: 3, who: "Ray Colton", title: "Badge printer" }];
  const sent = [];
  const hand = arrivalHand(items[0], items, {}, (lead, o) => { sent.push([lead.key, o]); });
  await hand.start({ verb: "regular_agent", text: "what does this mean for the close?", files: [], items: hand.items, line: "lx1" });
  assert.deepEqual(sent, [["msg:1", { verb: "regular_agent", text: "what does this mean for the close?", files: [], line: "lx1", also: ["msg:2", "msg:3"] }]]);
});

test("his line on an item's box is drawn at his press with the working turn under it, and the task's own line takes its place by name", () => {
  const at = new Date("2026-11-30T08:00:00");
  const mine = [{ id: "lx1", kind: "line", text: "what does this mean for the close?", files: [], at, rest: true }];
  const drawn = withMine({ items: [{ id: "s:41", kind: "arrival" }], pending: [], working: false }, mine);
  assert.deepEqual(drawn.items.map((x) => [x.id, x.kind, x.state || ""]), [["s:41", "arrival", ""], ["lx1", "line", ""], ["t:lx1:0", "turn", "starting"]]);
  // ...the server's read of the task holds his line under the same name (DispatchBody.line_id): one line, never two
  const served = withMine({ items: [{ id: "s:41", kind: "arrival" }, { id: "lx1", kind: "line", text: "what does this mean for the close?" },
    { id: "t:lx1:0", kind: "turn", state: "starting" }], pending: [], working: true }, mine);
  assert.equal(served.items.filter((x) => x.kind === "line").length, 1);
});
