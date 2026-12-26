// A SEARCHED TASK OPENS AS ITS RAIL ROW DOES (the owner, 2026-11-18: "when you click on searched tasks its so buggy especially when you are on
// another task. it does nothing then moves to new one slowly ... and then the walk highlight disappears"). A task hit pulled `task:N`; the rail
// keys a task's row by its review, its processing or its agent, so nothing drew at the click, the light went out over the task left standing,
// and the task came a round trip later. A task hit is a press of its row by number - the road the Assistant's own opens take.
import assert from "node:assert/strict";

import test from "node:test";
import { pressOnto, rowOfTask } from "../src/funnelPile.js";


const rail = [{ key: "processing:pi_a", tid: 1, lane: "yours" }, { key: "review:7", tid: 2, lane: "approve" }, { key: "msg:9", tid: 3, lane: "unjudged" }];

test("a task by number is its rail row, whatever key the row wears", () => {
  assert.equal(rowOfTask(rail, 2)?.key, "review:7");
  assert.equal(rowOfTask(rail, "1")?.key, "processing:pi_a");
  assert.equal(rowOfTask(rail, 3), null);            // an unjudged row is no row to stand on
  assert.equal(rowOfTask(rail, 4), null);            // a closed task is on no row: its link opens it
  assert.equal(rowOfTask(null, 1), null);
  // ...so the press draws that row at once (pressOnto names it), where `task:2` named no row on the rail
  const card = rail[0], walk = { on: card.key };
  assert.equal(pressOnto(walk, rail, { key: rowOfTask(rail, 2).key, card }).below, "review:7");
  assert.ok(!rail.some((r) => r.key === pressOnto(walk, rail, { key: "task:2", card }).below));
});

// ...AND A CLOSED TASK PICKED IN SEARCH STANDS ON THE RAIL AT THE CLICK, WHERE THE RAIL WILL HAVE IT (the owner, 2026-12-11: "when you search and
// load task from search it takes a long time still to load the task and for it to show up on the rail"). Its row came 1.7 s after the task: the
// rail's reveal count cut off the row the page drew for it (withOpened, one row more than the rail it read), and drawn it stood at the foot of
// Tasks by "now" and jumped to its arrival when the rail read landed. The hit says its arrival (search._tasks), so the row the click draws is
// the row the server's rail brings back (funnel.bring_back) - same section, same place - and the rail read moves nothing.
import { inOrder, madeRow, withOpened } from "../src/funnelPile.js";
import { readFileSync } from "node:fs";

const tasks = [{ key: "processing:pi_b", tid: 4, lane: "yours", order_band: 2, arrived_at: "2026-12-01 09:00:00" },
  { key: "processing:pi_c", tid: 5, lane: "yours", order_band: 2, arrived_at: "2026-12-09 09:00:00" },
  { key: "processing:pi_d", tid: 6, lane: "yours", order_band: 2, arrived_at: "2026-12-11 08:00:00" }];
const hit = { type: "task", tid: 9, title: "Access review - please confirm your team list", status: "done", arrived_at: "2026-12-06 12:40:42" };

test("a closed hit picked is drawn on the rail at the click, at the place the server's rail brings it back to - and its read moves nothing", () => {
  const made = madeRow(hit.tid, hit.title, true, hit.arrived_at);          // ...what the click puts on the table (AssistantView pressRow)
  const drawn = withOpened({ items: tasks }, made).items;
  const at = drawn.findIndex((i) => i.tid === 9);
  assert.equal(at, 1, "between the tasks that arrived before and after it - never the foot of Tasks");
  // ...the walk's answer: the row the rail holds, under its rail key, answering to `task:N` - same place, before the rail read lands
  const answered = { ...made, key: "processing:pi_x", aliases: ["task:9", "processing:pi_x"], lane: "yours", brought: true };
  assert.equal(withOpened({ items: tasks }, answered).items.findIndex((i) => i.tid === 9), at);
  // ...and the rail read after it, which holds the server's own row: drawn as it is, at the same place
  const server = inOrder(tasks, [{ ...answered, order_band: 2 }]);
  assert.equal(server.findIndex((i) => i.tid === 9), at, "the rail read lands it where it already stands");
  assert.equal(withOpened({ items: server }, answered).items.length, server.length, "and never twice");
});

test("every row of the rail is drawn once it is in, however many a render later - the picked task's row is never cut off", () => {
  const view = readFileSync(new URL("../src/AssistantView.jsx", import.meta.url), "utf8");
  const reveal = view.slice(view.indexOf("const [revealed, setRevealed]"), view.indexOf("const visibleItems ="));
  assert.doesNotMatch(reveal, /setRevealed\(items\.length\)|Math\.min\(items\.length/, "a count held at one read's length cut off the row added after it");
  assert.match(reveal, /return Infinity/); assert.match(view, /items\.slice\(0, revealed\)/);
  // ...and the first frame is a screenful with every row counted: one row alone read "1 to go, then you're clear" as the app came up
  assert.match(reveal, /useState\(SCREENFUL\)/); assert.match(view, /awayFromClear\(\[\.\.\.bands, \{ items: undrawn \}\], tail\)/); assert.match(view, /rows\.length \+ extra \+ \(stillIn\[level\] \|\| 0\)/);
  // ...and the click draws it from the hit, with no read awaited first: the hit's row is the press's own (pull `made`), its arrival on it
  assert.match(view, /madeRow\(n, hit\.title, \["done", "dropped"\]\.includes\(hit\.status\), hit\.arrived_at\)/);
  assert.match(view, /const coming = !row && tidOf \?/, "a row in hand asks nothing before it is drawn");
});

test("the row put on the table is drawn above the rows gliding out from under it, on the rail's paper - never words through words", () => {
  const css = readFileSync(new URL("../src/assistantView.css", import.meta.url), "utf8");
  const rule = css.match(/\.tq-pile-row\.current \{([^}]*)\}/)?.[1] || "";
  assert.match(rule, /z-index:\s*1/); assert.match(rule, /background:\s*var\(--tq-panel/);
  assert.match(css, /\.tq-pile-head \{[^}]*z-index:\s*3/, "and under the band's sticky heading");
});
