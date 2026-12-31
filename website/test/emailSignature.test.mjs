import test from "node:test";
import assert from "node:assert/strict";
import { savedSignature, signedDraft } from "../src/emailSignature.js";
import { boxText } from "../src/replyDraft.js";

const sig = "Alex Doyle\nEngineer · Northwind\nDrafted with Pip, my Taskuary AI assistant";
const settings = { on: true, default: sig, mailboxes: [{ address: "sales@example.com", signature: "Sales team" }] };

test("an untouched greeting shows the saved footer once in the editable box", () => {
  const draft = signedDraft("Hi", savedSignature(settings));
  assert.equal(draft, "Hi\n\n" + sig);
  assert.equal(signedDraft(draft, sig), draft);
  assert.equal(boxText({ text: "Hi", draft }), "Hi");
  assert.equal(boxText({ text: "", draft }), "");
});

test("the sending address and signature switch control the suggestion", () => {
  assert.equal(savedSignature(settings, "Sales@Example.com"), "Sales team");
  assert.equal(savedSignature(settings, "other@example.com"), sig);
  assert.equal(savedSignature({ ...settings, on: false }, "sales@example.com"), "");
  assert.equal(savedSignature({ on: true, accounts: [{ signature: "Not confirmed" }] }), "");
});

test("the signature an agent typed itself, a stop or a blank line off, is the saved one and keeps its mascot", () => {
  const whole = "Hi Gail,\n\nIt is live.\n\nSincerely,\n\n" + sig;
  for (const typed of ["Sincerely,\n" + sig + ".", "Sincerely,\n\n" + sig + ".\n", "Sincerely,\n\n" + sig.replaceAll("\n", "\n\n")])
    assert.equal(signedDraft("Hi Gail,\n\nIt is live.\n\n" + typed, sig), whole);
  // ...another name's is that name's, and a signature alone is no letter
  for (const other of ["Hi\n\n" + sig.replace("Engineer", "Lead"), sig + "."]) assert.equal(signedDraft(other, sig), other);
});

test("leave a blank box, a partial signature, and a flattened sign-off alone", () => {
  for (const draft of ["", "  ", "Hi\n\nAlex Doyle", "Hi\n\n" + sig.replaceAll("\n", " / ")])
    assert.equal(signedDraft(draft, sig), draft);
});
