// LOCKED (tests/contract/LOCK, the owner, 2026-12-07: the browser opened beside the chat for a sign-in "and the chat scrolled up ... what are we
// doing"). A chat held at its end keeps the top of what is NEW in view (chatStream.endAt) - but a chat made narrower is no new content: the same
// words wrap taller, and held at the old place the view stood on lines above what he read. A change of the view's width keeps it at its end.
import test from "node:test";
import assert from "node:assert/strict";
import { stuckAt } from "../src/chatStream.js";

// a chat 2000px tall in a 500px view, his card waiting (no turn at work), what was new since he stood at the end starting at 1400
const view = (w) => ({ scrollHeight: 2000, clientHeight: 500, scrollTop: 900, clientWidth: w });
const root = { querySelector: () => null };

test("the browser opening beside the chat narrows it: the chat stays at its end", () => {
  assert.equal(stuckAt(view(400), root, 1400, 700), 1500);
});

test("and widening it back the same", () => {
  assert.equal(stuckAt(view(700), root, 1400, 400), 1500);
});

test("the same width: what is new is shown from its top, as before", () => {
  assert.equal(stuckAt(view(700), root, 1400, 700), 1392);
  assert.equal(stuckAt(view(700), root, 1400, undefined), 1392);
});
