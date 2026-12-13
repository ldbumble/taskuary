import test from "node:test";
import assert from "node:assert/strict";
import { heading, ordered, opens, without } from "../src/owedRows.js";

const ROWS = [
  { id: 3, kind: "promised", since: "2026-12-09 10:00:00", line: "Promised Erin Blake the export on Wed 09 Dec, due Sun 13 Dec", key: "task:7" },
  { id: 1, kind: "asked", since: "2026-12-11 09:00:00", line: 'Ray Colton asked Fri 11 Dec ("Rota"), not answered', key: "task:4" },
  { id: 2, kind: "asked", since: "2026-12-10 08:00:00", line: 'Gail Moreno asked Thu 10 Dec ("Lease"), not answered', key: "" },
];

test("nothing owed says nothing", () => { assert.equal(heading([]), ""); assert.equal(heading(null), ""); });
test("the people waiting lead, the longest wait first, then the promises", () => {
  assert.deepEqual(ordered(ROWS).map((r) => r.id), [2, 1, 3]);
  assert.equal(heading(ROWS), "Owed · 3");
});
test("a row with no task still stands, with nothing to open", () => { assert.equal(opens(ROWS[2]), false); assert.equal(opens(ROWS[1]), true); });
test("Not owed takes the row off at once", () => assert.deepEqual(without(ROWS, 1).map((r) => r.id), [3, 2]));
