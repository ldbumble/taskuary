// ONLY THE PRESSED BUTTON SAYS ITS WORD (the owner, 2026-12-14: "all buttons instant"): Dismiss pressed on a reply card turned the Send beside
// it to "Sending…" while the reject was out, as if the reply were going - every send-side label keyed on the card's one `busy`. The card keeps
// the verb pressed (`busyHere`), the send-side words key on `saying` (a press that is not the reject), and Dismiss reads Dismissing….
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../src/ReviewDecision.jsx", import.meta.url), "utf8");
const reply = src.slice(src.indexOf("const decideBoth = async"), src.indexOf("const keptMoves = ["));

test("a reply card's presses say their own word: Send's busy word never rides a Dismiss", () => {
  assert.match(src, /saying = sent \|\| \(busyNow && busyHere !== "reject"\)/, "the send-side word is for a press that is not the reject");
  assert.match(reply, /setBusy\(verb\)/, "the press keeps which verb it was");
  assert.doesNotMatch(reply, /label: busy \?/, "no send-side label keys on the card's busy alone");
  assert.match(reply, /label: dismissing \? "Dismissing…"/, "Dismiss says its own word");
});
