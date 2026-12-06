// A TABLE NEVER WRAPS WHILE THERE IS ROOM (the owner, 2026-11-24, a trending-repositories report in the 640px frame: "elementalsoul/s" broken
// mid-word, "What it is" in tall rows, half the screen empty - "I hate wrapped text ... make font smaller or make the report a little bigger").
import test from "node:test";
import assert from "node:assert/strict";
import { fitIn, fitTable, shortColumn, SMALLER } from "../src/tableFit.js";

test("a table fits its card first, then a smaller font, and only then wraps - and scrolls last; it never widens its card", () => {
  const at = (need, least = 400) => fitTable({ need, least, room: 620, font: 13.5 });
  assert.deepEqual(at(600), { font: 13.5, wrap: false, scroll: false }, "fits as it is");
  assert.deepEqual(at(680), { font: SMALLER, wrap: false, scroll: false }, "one notch down and it fits whole - the card never widens to it");
  assert.deepEqual(at(1800, 500), { font: SMALLER, wrap: true, scroll: false }, "then it wraps at its words, in the card");
  assert.equal(at(3000, 1400).scroll, true, "too wide even wrapped: it scrolls inside its own box");
  assert.equal(fitTable({ need: 700, room: 620, font: 12 }).font, 12, "never below the one notch");
});

test("a numeric or short column never wraps; a column of sentences does", () => {
  assert.ok(shortColumn(["1", "2", "15"])); assert.ok(shortColumn(["$1,204", "12%", "3.5k"]));
  assert.ok(shortColumn(["elementalsoul/sigil", "northwind/ledger"]), "a repository slug is one word: never broken");
  assert.ok(shortColumn(["Python", "TypeScript", ""]));
  assert.ok(!shortColumn(["A terminal UI for watching your agents work", "Rust"]), "words wrap at their spaces");
});

// THE FLICKER (the owner's recording, 2026-11-24: the whole chat flickered, a report's table in its frame narrow then wide every frame), and
// OFF THE SCREEN (the owner, 2026-12-05): the fit touches the table only - never its frame - so run again it answers the same, at the card's width
test("a fit run again gives the same answer, and never sets a width on its frame", () => {
  globalThis.getComputedStyle ??= () => ({ fontSize: "13px" });
  const set = [], frame = { style: { setProperty: (k, v) => set.push([k, v]) } };
  const t = { rows: [], style: {}, get offsetWidth() { return this.style.width === "max-content" ? 900 : this.style.width === "min-content" ? 500 : 620; } };
  const wrap = { dataset: {}, clientWidth: 620, querySelector: () => t, closest: () => frame };
  const fits = Array.from({ length: 4 }, () => { fitIn(wrap); return [wrap.dataset.tqFit, t.style.fontSize]; });
  assert.deepEqual(fits, Array(4).fill(["wrap", "12px"]), "a smaller font and its words wrapped, every time");
  assert.deepEqual(set, [], "its frame is never told a width");
});
