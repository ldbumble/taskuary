// THE DEMO'S VIEWS ARE ONES THE REAL RENDERER DRAWS (the owner, 2026-12-05: "a fake chat with cool charts an agent would make"): every `show`
// in the recorded demo (demoFixtures.json, dumped from `taskuary --demo`) passes the page's own guard as the server's check passed it, and
// every plot compiles in Vega-Lite - so the static demo never stands a view as a folded step or a "could not be drawn". The bakery chat holds
// its eight: tiles, five plots, a flow and a table, whole in the recording (a capped answer lost its spec and drew nothing).
import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { compile } from "vega-lite";
import { normalise, specIn } from "../src/viewSpec.js";

const fx = JSON.parse(readFileSync(new URL("../src/demoFixtures.json", import.meta.url), "utf8"));
const chats = Object.entries(fx["/api/tasks/detail"]).filter(([k]) => k.endsWith(":conversation"));
const shows = (c) => (c.items || []).flatMap((i) => i.steps || []).filter((s) => s.k === "tool" && s.name === "show");

test("every view the demo shows passes the page's guard, and every plot compiles", () => {
  const all = chats.flatMap(([, c]) => shows(c));
  assert.ok(all.length >= 8);
  for (const s of all) {
    const raw = specIn(s.output), v = raw && normalise(raw);
    assert.ok(v, `a shown view the page cannot draw: ${String(s.output).slice(0, 120)}`);
    for (const e of Object.values(v.elements).filter((e) => e.type === "plot")) assert.doesNotThrow(() => compile(e.props.spec), e.props.title);
  }
});

test("the bakery chat: three of his questions, each answered with its views drawn where its turn showed them", () => {
  const t = fx["/api/tasks"].data.find((x) => x.Title.startsWith("Bakery"));
  assert.ok(t, "the bakery task is in the recording");
  const c = fx["/api/tasks/detail"][`${t.TaskId}:conversation`];
  assert.deepEqual(c.items.map((i) => i.kind), ["line", "turn", "line", "turn", "line", "turn"]);
  const kinds = shows(c).map((s) => Object.values(normalise(specIn(s.output)).elements)[0].type);
  assert.deepEqual(kinds, ["stats", "plot", "plot", "flow", "plot", "plot", "plot", "table"]);
  // ...the flow balances: what came in is what went out, profit included
  const flow = Object.values(normalise(specIn(shows(c)[3].output)).elements)[0].props.rows;
  const sum = (f) => flow.filter(f).reduce((a, l) => a + l.value, 0);
  assert.equal(sum((l) => l.target === "Revenue"), sum((l) => l.source === "Revenue"));
});
