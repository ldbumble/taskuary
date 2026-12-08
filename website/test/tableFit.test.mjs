// A TABLE KEEPS ITS COLUMNS AND SCROLLS IN ITS CARD (the owner, 2026-11-24, a trending-repositories report: "elementalsoul/s" broken mid-word -
// "I hate wrapped text"; 2026-12-05: a write-up's table ran off the screen, then stood cut mid-word at its card's edge with no way to see the rest).
import test from "node:test";
import assert from "node:assert/strict";
import { fitIn, markNums, shortColumn } from "../src/tableFit.js";

test("a numeric or short column never wraps; a column of sentences does", () => {
  assert.ok(shortColumn(["1", "2", "15"])); assert.ok(shortColumn(["$1,204", "12%", "3.5k"]));
  assert.ok(shortColumn(["elementalsoul/sigil", "northwind/ledger"]), "a repository slug is one word: never broken");
  assert.ok(shortColumn(["Python", "TypeScript", ""]));
  assert.ok(!shortColumn(["A terminal UI for watching your agents work", "Rust"]), "words wrap at their spaces");
});

// THE FLICKER (the owner's recording, 2026-11-24: a report's table in its frame narrow then wide every frame), and OFF THE SCREEN (the owner,
// 2026-12-05): the fit marks the table - its short columns, whether it stacks - and never sets a width or a font, on it or its frame
test("a fit marks its short columns and whether it stacks, the same every run, and never sizes its frame or its font", () => {
  const set = [], frame = { style: { setProperty: (k, v) => set.push([k, v]) } }, cell = (text) => ({ innerText: text, toggleAttribute(k, on) { this.short = on; } });
  const rows = [["Vendor", "Notice"], ["Payworth", "60 days, in writing to accounts@vendor.example"], ["Trainly", "30 days, in writing to billing@vendor.example"]]
    .map((r) => ({ cells: r.map(cell) }));
  const t = { rows, style: {}, offsetWidth: 900 }, wrap = { dataset: {}, clientWidth: 620, querySelector: () => t, closest: () => frame };
  const runs = Array.from({ length: 3 }, () => { fitIn(wrap); return [wrap.dataset.tqFit, rows[1].cells.map((c) => c.short).join()]; });
  assert.deepEqual(runs, Array(3).fill(["stack", "true,false"]), "the vendor on one line, the notice wrapped at its words; wider than its box, it stacks");
  assert.deepEqual([set, t.style], [[], {}], "no width and no font set: the table keeps its columns");
  t.offsetWidth = 600; fitIn(wrap); assert.equal(wrap.dataset.tqFit, "fit");
});

// a table in an agent's words drawn as a view's (ViewSpec.WordsTable): its money and counts right-aligned as a `show` table's are, its words not
test("a column of numbers is marked to read as numbers; a column of words, or one with words in it, is not", () => {
  const cell = (text) => ({ innerText: text, on: null, classList: { toggle(k, v) { cell.seen.push([text, k, v]); } } });
  cell.seen = [];
  const rows = [["Product", "Revenue", "Note"], ["Rye", "$7,670.00", "12"], ["Croissant", "$18,150.00", "thin margin"], ["Macarons", "", "62%"]].map((r) => ({ cells: r.map(cell) }));
  markNums({ rows });
  const col = (i) => [...new Set(cell.seen.slice(i * 4, i * 4 + 4).map((x) => x[2]))];
  assert.deepEqual([col(0), col(1), col(2)], [[false], [true], [false]]);
});

// THE RENDER CHECK, 2026-12-05: a column of short phrases ("Holiday cake (pre-order)") was given the whole 28em reading width and a four-column
// table of short cells scrolled out of its card. A column of words is as wide as its longest cell needs (--tq-read); the 28em cap is the CSS's
test("a column of words is given its longest cell's width; a short column is given none", () => {
  const cell = (text) => { const c = { innerText: text, set: {}, toggleAttribute() {}, style: { setProperty: (k, v) => { c.set[k] = v; } } }; return c; };
  const rows = [["Product", "Sold"], ["Holiday cake (pre-order)", "312"], ["Macarons in a box of six", "2,940"]].map((r) => ({ cells: r.map(cell) }));
  const t = { rows, offsetWidth: 500 }, wrap = { dataset: {}, clientWidth: 594, querySelector: () => t };
  fitIn(wrap, (cells) => cells.map((c) => c.innerText.length * 7.5));
  assert.deepEqual(rows.map((r) => r.cells[0].set["--tq-read"]), ["181px", "181px", "181px"], "the longest cell, 24 letters at 7.5px, and a pixel");
  assert.deepEqual(rows.map((r) => r.cells[1].set), [{}, {}, {}], "a numeric column keeps its one line and needs no width");
  // ...and three columns of sentences too wide for the box at their reading width give way, wrapping more, before the table scrolls
  const long = "Ingredients are a third of revenue and butter rises nine percent in December";
  const rs = [["Watch", "Why", "Act when"], ["Butter +9% from December", long, long]].map((r) => ({ cells: r.map(cell) }));
  const box = { dataset: {}, clientWidth: 594, querySelector: () => ({ rows: rs, offsetWidth: 594 }) };
  fitIn(box, (cells) => cells.map((c) => c.innerText.length * 7.5));
  const got = rs[0].cells.map((c) => parseInt(c.set["--tq-read"], 10));
  assert.ok(got.reduce((a, b) => a + b, 0) <= 594, `the three fit the box: ${got}`);
  assert.ok(got.every((x) => x >= 12 * 14 - 1), `none under 12em: ${got}`);
});

// THE REAL-AI WALK, 2026-12-08: a renewals table of ten short columns stood 919 px wide in a 612 px chat and scrolled sideways inside its card.
// A table still wider than its box once its columns of words gave way wraps every column at its words, at the box's width; only one whose
// words alone are wider than the box is stacked
test("a table too wide for its card wraps its columns at their words to fit, and stacks only where its words alone do not fit", () => {
  const cell = (text) => ({ innerText: text, toggleAttribute() {}, style: { setProperty() {} } });
  const head = ["Vendor", "Owner", "Plan", "Seats", "Cost", "Renews", "Notice", "Term", "Status", "Next step"];
  const rows = [head, ["Payworth", "Erin Blake", "Business", "40", "$9,310", "14 Oct", "60 days", "Annual", "Open", "Ask for last year's rate"]].map((r) => ({ cells: r.map(cell) }));
  const at = (natural, words) => { const box = { dataset: {}, clientWidth: 612 };
    const t = { rows, get offsetWidth() { return "tqWrap" in box.dataset ? Math.max(words, box.clientWidth) : natural; } };
    box.querySelector = () => t; fitIn(box, (cells) => cells.map((c) => c.innerText.length * 7.5)); return box.dataset; };
  const fits = at(919, 540);
  assert.deepEqual([fits.tqFit, "tqWrap" in fits], ["fit", true], "ten columns wrapped at their words fit the 612 px card");
  const no = at(919, 700);
  assert.deepEqual([no.tqFit, "tqWrap" in no], ["stack", true], "words alone wider than the box: it stacks, a block a row");
  const small = at(500, 500);
  assert.deepEqual([small.tqFit, "tqWrap" in small], ["fit", false], "a table that fits is never wrapped");
});

// THE OWNER'S MORNING REPORT, 2026-12-08: a trending-repositories table fit its card only with "chrome-devtools-mcp" broken at its hyphens, while the
// column of sentences beside it had room to wrap more. Its columns of words (and the heads) wrap first, a name kept whole; every column wraps
// only where that is not enough
test("a too-wide table wraps its sentences first and keeps a name whole; it breaks short columns only where that does not fit", () => {
  const cell = (text) => ({ innerText: text, toggleAttribute() {}, style: { setProperty() {} } });
  const rows = [["#", "Repo", "Stars today", "What it is"], ["1", "northwind/ledger-sync-for-every-site", "400", "Keeps the books of every site in one ledger."]]
    .map((r) => ({ cells: r.map(cell) }));
  const at = (words, all) => { const box = { dataset: {}, clientWidth: 610 };
    const t = { rows, get offsetWidth() { const w = box.dataset.tqWrap; return w === "all" ? all : w === "" ? words : 900; } };
    box.querySelector = () => t; fitIn(box, (cells) => cells.map((c) => c.innerText.length * 7.5)); return box.dataset; };
  assert.deepEqual(Object.entries(at(600, 560)).filter(([k]) => k !== "tqCols"), [["tqFit", "fit"], ["tqWrap", ""]], "its sentences wrap; the name stays whole");
  assert.deepEqual([at(700, 600).tqWrap, at(700, 600).tqFit], ["all", "fit"], "only where that is not enough does a name break");
});

// THE OWNER'S MORNING REPORT AGAIN, 2026-12-08: the fit was right and the table still cut - its seven columns stood in a 410 px box inside a 600 px
// report card, the column of sentences a sliver. A table in the words is drawn wide (ViewSpec.WordsTable, .tq-turn-wide: the words' width), but a
// card's cap of the views' own (viewSpec.css), as specific and loaded later, beat it. No rule caps a wide frame at a card's width over the wide one
test("a wide frame - a table in the words, a dashboard - is never held to a card's width by a rule that outranks its own", async () => {
  const { readFileSync, readdirSync } = await import("node:fs"), src = new URL("../src/", import.meta.url);
  const rules = readdirSync(src, { recursive: true }).filter((f) => String(f).endsWith(".css"))
    .flatMap((f) => [...readFileSync(new URL(String(f).replace(/\\/g, "/"), src), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}@]+)\{([^{}]*)\}/g)])
    .flatMap(([, sels, body]) => { const mw = body.match(/(?:^|;)\s*max-width\s*:\s*([^;]+)/)?.[1].trim(); return mw ? sels.split(",").map((s) => [s.trim(), mw]) : []; });
  const spec = (s) => (s.match(/\.[\w-]+/g) || []).length + (s.match(/\[[^\]]+\]/g) || []).length;
  const hits = (s, cls) => { const last = s.split(/[\s>+~]+/).pop(); return /^(\.[\w-]+)+$/.test(last) && last.slice(1).split(".").every((c) => cls.includes(c)); };
  for (const el of ["tq-turn-frame tq-turn-wide tq-dash tq-view tq-words-table", "tq-dash-canvas tq-turn-frame tq-turn-wide"].map((c) => c.split(" "))) {
    const wide = rules.find(([s]) => s === ".tq-turn-frame.tq-turn-wide.tq-turn-wide");
    assert.equal(wide?.[1], "100%", "a wide frame takes the width it stands in");
    const caps = rules.filter(([s, mw]) => hits(s, el) && spec(s) >= spec(wide[0]) && s !== wide[0] && !/^(100%|none)$/.test(mw));
    assert.deepEqual(caps, [], `${el.join(".")}: held to a card's width over its wide rule`);
  }
});

// THE OWNER'S MORNING REPORT AT 1000 PX, 2026-12-08: in a 420 px card its seven columns needed 477 px with no word broken - it scrolled, its column of
// sentences hidden at the right and every row as tall as that hidden column. Too wide even wrapped, a table is STACKED: a block a row, "1. repo" its
// head, every other cell under it as "Header: value" - never sideways, nothing hidden; and a table again once its box is wide enough
test("a table whose words alone are wider than its box is stacked, each cell under its header; a wide box draws it as a table again", () => {
  const cell = (text) => ({ innerText: text, at: {}, style: { setProperty() {} }, setAttribute(k, v) { this.at[k] = v; }, toggleAttribute(k, on) { this.at[k] = on; } });
  const head = ["#", "Repo", "Stars today", "Total ★", "Lang", "What it is"];
  const rows = [head, ["1", "northwind/ledger-sync-for-every-site", "400", "62,066", "TypeScript", "Gives coding agents a ledger of every site."],
    ["2", "northwind/portal", "17", "30,668", "Go", "Packages and deploys the portal on every host."]].map((r) => ({ cells: r.map(cell) }));
  const box = { dataset: {}, clientWidth: 368 }, t = { rows, get offsetWidth() { return box.dataset.tqFit === "stack" ? 368 : 477; } };
  box.querySelector = () => t;
  fitIn(box, (cells) => cells.map((c) => c.innerText.length * 7.5));
  assert.equal(box.dataset.tqFit, "stack", "477 px of whole words in a 368 px box: stacked, never scrolled");
  rows.slice(1).forEach((r) => r.cells.forEach((c, i) => assert.equal(c.at["data-tq-head"], head[i], `${c.innerText} under its header`)));
  assert.deepEqual(rows.slice(1).map((r) => r.cells.map((c) => "data-tq-rank" in c.at)), [[true, false, false, false, false, false], [true, false, false, false, false, false]], "the # heads its row's block");
  box.clientWidth = 600; fitIn(box, (cells) => cells.map((c) => c.innerText.length * 7.5));
  assert.equal(box.dataset.tqFit, "fit", "wide enough again: a table");
});
