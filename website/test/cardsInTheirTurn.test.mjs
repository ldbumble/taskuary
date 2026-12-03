// THE SPINE AUDIT, 2026-11-09: a card did not stay in the turn that raised it, and one waiting act drew two cards. Everything that waited - a
// held step, a browser act, a drafted skill - rode one block under whichever turn was newest; a held act and a skill stood again at the
// chat's foot with a second Approve; and a pressed card was placed by reading an answer's stamp as when its turn BEGAN, which on a general chat
// is when it ended. Each card stands where the chat's log put it (chatlog.advance, tests/test_chatlog.py); the page draws each once, there.
import assert from "node:assert/strict";
import test from "node:test";
import { askNote } from "../src/reviewProposal.js";

test("what the foot's boxes said over a held act is said over its one card - a skill is no card any more (skill_learn.py)", () => {
  const act = (p) => ({ Kind: "action", Status: "pending", DraftText: JSON.stringify(p) });
  assert.match(askNote(act({ action: "browser_act", what: "Press Renew", url: "https://portal.vendor.example/renew" })), /^The agent's browser waits for your yes\./);
  assert.equal(askNote(act({ action: "save_skill", name: "Renewals", text: "# Renewals" })), "", "an old skill card is only ever greyed history");
  assert.equal(askNote(act({ action: "close_task", why: "the folder is clear" })), "", "a card that says itself gets no line over it");
});

