// WHAT A CHAT ANSWER RENDERS AS: md.jsx draws markdown only when looksMd says the text is markdown. An answer that
// was only a fenced ascii diagram read as prose - every line a paragraph, the boxes in pieces (2026-10-06).
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { cellLines, linkRefs, looksMd, refNumber, refParts } from "../src/mdText.js";

test("a fence, inline code or a link is markdown; plain prose and an email's asterisk are not", () => {
  for (const s of ["```\n┌──┐\n│ a │\n└──┘\n```", "Run `Get-ChildItem -Recurse` there", "Start at [the portal](https://entra.example/users)",
                   "## Heading", "| a | b |", "**bold**", "- item"]) assert.ok(looksMd(s), s);
  for (const s of ["Morning, Dana. Two are waiting on you.", "Price is 5 * 3 today", "", null]) assert.ok(!looksMd(s), String(s));
});


// the walk, 2026-12-07: a table's cell read "Erin Blake&lt;br&gt;Gail Moreno" - GFM breaks a line in a cell with <br>, and only that tag is read
test("a <br> written in a table cell is a line break, however it is spelled; nothing else is", () => {
  assert.deepEqual(cellLines("Erin Blake<br>Gail Moreno"), ["Erin Blake", "Gail Moreno"]);
  assert.deepEqual(cellLines("a<BR/>b<br />c"), ["a", "b", "c"]);
  assert.deepEqual(cellLines("<b>bold</b> stays words"), ["<b>bold</b> stays words"]);
});
