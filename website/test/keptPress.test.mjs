import test from "node:test";
import assert from "node:assert/strict";
import { keptAgain, keptKey } from "../src/keptPress.js";

// The owner's live app, 2026-12-03: his task reopened by a sender he had not trusted, opened again after a while - the page drew its last read
// (a kept copy) while the fresh one took 7-18 s, and the row's "Trust Erin" took thirty presses and sent nothing
const row = () => [{ verb: "done", text: "Mark done" }, { verb: "trust", text: "Trust Erin" }];

test("a press of the row's Trust on a kept copy is held, and runs on the fresh read's Trust of the same task", () => {
  const key = keptKey({ verb: "trust", text: "Trust Erin" }, 7);
  assert.ok(key, "taken, never dropped");
  assert.equal(keptAgain(key, 7, row(true))?.verb, "trust");
});

test("it runs nothing where the fresh read has no such move lit, or the page is on another task", () => {
  const key = keptKey({ verb: "trust", text: "Trust Erin" }, 7);
  assert.equal(keptAgain(key, 7, [{ verb: "done", text: "Mark done" }]), null, "trusted since: the fresh page says so");
  assert.equal(keptAgain(key, 7, [{ verb: "trust", text: "Starting…", disabled: true }]), null);
  assert.equal(keptAgain(key, 8, row(true)), null, "moved on to another task");
});

test("a button with no verb is found again by its words; a card's button never runs on words he has not seen", () => {
  assert.equal(keptAgain(keptKey({ text: " Trust Erin " }, 7), 7, [{ text: "Trust Erin" }])?.text, "Trust Erin");
  assert.equal(keptKey({ text: "Send", card: "12" }, 7), null);
  assert.equal(keptAgain(keptKey({ verb: "x", text: "Go" }, 7), 7, [{ verb: "x", text: "Go", card: "12" }]), null);
  assert.equal(keptKey({ verb: "trust", text: "Trust Erin", disabled: true }, 7), null, "a greyed button takes no press");
});
