// A RAIL READ SAYS ONLY WHAT MOVED (speed A1, 2026-11-29): the server answers a page that names the rail it holds with what differs from it
// (funnel_presentation.since); applyRail puts that on the rail held. The cases are the server's own words between two rails
// (railDelta.cases.json, which tests/processing/test_presses_count_statements.py checks against since()), so the two sides cannot drift.
import { test } from "node:test";
import assert from "node:assert";
import { readFileSync } from "node:fs";
import { applyRail, railBook, refreshPilePresentation } from "../src/funnelPile.js";

const { cases } = JSON.parse(readFileSync(new URL("./railDelta.cases.json", import.meta.url), "utf8"));

test("what moved, put on the rail held, is the rail built whole", () => {
  for (const c of cases) assert.deepStrictEqual(applyRail(c.base, c.said), c.rail, c.name);
});

test("nothing moved keeps what is drawn: the same rows, the same object on screen", () => {
  const c = cases.find((x) => x.said.same);
  const held = applyRail(c.base, c.said);
  assert.strictEqual(held.items, c.base.items, "the rows are the ones held, not copies");
  assert.strictEqual(refreshPilePresentation(c.base, held), c.base, "the rail on screen is not drawn again");
});

test("a row that did not move is the row held", () => {
  const c = cases.find((x) => x.name.startsWith("Next"));
  const held = applyRail(c.base, c.said);
  assert.strictEqual(held.items[0], c.base.items[0]);
  assert.notStrictEqual(held.items[1], c.base.items[1]);
});

test("said against a rail not held, it is null and the page reads the rail whole; a whole rail is taken as it came", () => {
  const [a, b] = cases;
  assert.strictEqual(applyRail(null, a.said), null);
  assert.strictEqual(applyRail({ display_revision: "another" }, a.said), null);
  assert.strictEqual(applyRail(a.base, b.rail), b.rail);
});

test("the book names the newest rail and takes answers said against any it still holds", () => {
  const book = railBook(2), steps = cases.filter((c) => !c.said.same);
  assert.strictEqual(book.since(), null);
  assert.strictEqual(book.take(steps[0].base), steps[0].base);
  assert.strictEqual(book.since(), steps[0].base.display_revision);
  // ...two reads in flight said against the same rail both land
  assert.deepStrictEqual(book.take(steps[0].said), steps[0].rail);
  assert.deepStrictEqual(book.take(steps[1].said), steps[1].rail);
  assert.strictEqual(book.since(), steps[1].rail.display_revision);
  // ...and one said against a rail it no longer keeps is null
  book.take(steps[2].rail); book.take({ ...steps[3].rail });
  assert.strictEqual(book.take(steps[4].said), null);
});
