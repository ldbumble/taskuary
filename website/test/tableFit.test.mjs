// A TABLE KEEPS ITS COLUMNS AND SCROLLS IN ITS CARD (the owner, 2026-11-24, a trending-repositories report: "elementalsoul/s" broken mid-word -
// "I hate wrapped text"; 2026-12-05: a write-up's table ran off the screen, then stood cut mid-word at its card's edge with no way to see the rest).
import test from "node:test";
import assert from "node:assert/strict";
import { fitIn, shortColumn } from "../src/tableFit.js";

test("a numeric or short column never wraps; a column of sentences does", () => {
  assert.ok(shortColumn(["1", "2", "15"])); assert.ok(shortColumn(["$1,204", "12%", "3.5k"]));
  assert.ok(shortColumn(["elementalsoul/sigil", "northwind/ledger"]), "a repository slug is one word: never broken");
  assert.ok(shortColumn(["Python", "TypeScript", ""]));
  assert.ok(!shortColumn(["A terminal UI for watching your agents work", "Rust"]), "words wrap at their spaces");
});

// THE FLICKER (the owner's recording, 2026-11-24: a report's table in its frame narrow then wide every frame), and OFF THE SCREEN (the owner,
// 2026-12-05): the fit marks the table - its short columns, whether it scrolls - and never sets a width or a font, on it or its frame
test("a fit marks its short columns and whether it scrolls, the same every run, and never sizes its frame or its font", () => {
  const set = [], frame = { style: { setProperty: (k, v) => set.push([k, v]) } }, cell = (text) => ({ innerText: text, toggleAttribute(k, on) { this.short = on; } });
  const rows = [["Vendor", "Notice"], ["Payworth", "60 days, in writing to accounts@vendor.example"], ["Trainly", "30 days, in writing to billing@vendor.example"]]
    .map((r) => ({ cells: r.map(cell) }));
  const t = { rows, style: {}, offsetWidth: 900 }, wrap = { dataset: {}, clientWidth: 620, querySelector: () => t, closest: () => frame };
  const runs = Array.from({ length: 3 }, () => { fitIn(wrap); return [wrap.dataset.tqFit, rows[1].cells.map((c) => c.short).join()]; });
  assert.deepEqual(runs, Array(3).fill(["scroll", "true,false"]), "the vendor on one line, the notice wrapped at its words; wider than its box, it scrolls");
  assert.deepEqual([set, t.style], [[], {}], "no width and no font set: the table keeps its columns");
  t.offsetWidth = 600; fitIn(wrap); assert.equal(wrap.dataset.tqFit, "fit");
});
