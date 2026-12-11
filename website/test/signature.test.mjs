// The reply box: an empty box he writes in opens on his signature; a draft is shown exactly as it was proposed - its sign-off, or none,
// is the agent's, never cut or added to (the owner, 2026-12-11: "email signs like posts"; rule 11: the card is what goes).
import test from "node:test";
import assert from "node:assert/strict";

import { withSignature, withoutSignature } from "../src/signature.js";

const SIG = "Alex Doyle\nOperations | Northwind";

test("an empty box opens on the signature, two lines down for the words", () => {
  assert.equal(withSignature("", SIG), `\n\n${SIG}`);
  assert.equal(withoutSignature(`\n\n${SIG}`, SIG).trim(), "", "only the signature is still an empty box");
});

test("a draft is shown exactly as proposed: nothing added under it, nothing taken off it", () => {
  assert.equal(withSignature("Hi Erin,\n\nDone.", SIG), "Hi Erin,\n\nDone.");
  assert.equal(withSignature("Hi Erin,\n\nDone.\n\nBest,\nAlex", SIG), "Hi Erin,\n\nDone.\n\nBest,\nAlex");
  assert.equal(withoutSignature(`Hi Erin,\n\nDone.\n\n${SIG}`, SIG), "Hi Erin,\n\nDone.");
});

test("no signature (chat, an invite, the switch off) leaves the box as filed", () => {
  assert.equal(withSignature("on it", ""), "on it");
  assert.equal(withSignature("", ""), "");
});
