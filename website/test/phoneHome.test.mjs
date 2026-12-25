// THE PHONE'S HOME USES ITS WIDTH (2026-12-25): its bar held a line for one greyed Back and squeezed the box beside it to "Ask...", and the
// mark's own column took 38px off the left of every card.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { deadBar } from "../src/actionRow.js";

const row = (extra = {}) => ({ decide: [], agent: [], more: [], next: null, back: { id: "back", disabled: true }, ...extra });
const phone = { phone: true, inline: false, hold: false };

test("a phone's bar with only a greyed Back gives its line to the box", () => assert.equal(deadBar(row(), phone), true));

test("it stands wherever something can be pressed, on a desk, on a task's own row, and while a press is under way", () => {
  assert.equal(deadBar(row({ back: { id: "back", disabled: false } }), phone), false);
  assert.equal(deadBar(row({ next: { id: "next" } }), phone), false);
  assert.equal(deadBar(row({ next: { id: "next", disabled: true } }), phone), false);
  for (const k of ["decide", "agent", "more"]) assert.equal(deadBar(row({ [k]: [{ id: "x" }] }), phone), false, k);
  for (const at of [{ phone: false }, { inline: true }, { hold: true }]) assert.equal(deadBar(row(), { ...phone, ...at }), false);
});

test("the mark stands on the greeting's line on a phone, and setup keeps its own rule", () => {
  const css = readFileSync(new URL("../src/assistantView.css", import.meta.url), "utf8");
  assert.match(css, /@media \(max-width: 600px\) \{\s*\.tq-welcome-msg:not\(:has\(\[data-tq-firstrun\]\)\) \{ grid-template-columns: minmax\(0, 1fr\); \}/);
});
