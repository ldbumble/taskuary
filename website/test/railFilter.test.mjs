// The owner, 2026-12-24: a filter picked on the rail left every row standing - the pick reached no read and no draw.
import test from "node:test";
import assert from "node:assert/strict";
import { filtered, pileRows } from "../src/funnelPile.js";

const row = (key, channel, source, tid = null) => ({ key, channel, source, tid });
const pile = { items: [row("a", "email", "alex@northwind.example", 1), row("b", "teams", "Finance", 2), row("c", "email", "billing@northwind.example", 3)],
  fyi_tail: { lane: "fyi", order_band: 4, fields: ["key", "channel", "source"], rows: [["d", "teams", "Finance"], ["e", "email", "billing@northwind.example"]] } };
const keys = (by, cur) => pileRows(filtered(pile, by, cur)).map((r) => r.key).join("");

test("the rail shows the kind, the channel or the one source he picked, the FYI below the page included", () => {
  assert.equal(keys({ channel: "teams" }), "bd");
  assert.equal(keys({ channel: "slack,email" }), "ace");
  assert.equal(keys({ channel: "email", source: "billing@northwind.example" }), "ce");
  assert.equal(keys({ channel: "jira" }), "");
});
test("nothing picked is the rail as it came, and the row on the table never leaves it", () => {
  assert.equal(filtered(pile, {}), pile);
  assert.equal(keys({ channel: "teams" }, { key: "review:9", tid: 1 }), "abd");
  assert.equal(keys({ channel: "teams" }, { key: "zz", tid: null }), "bd");
  assert.equal(filtered(null, { channel: "teams" }), null);
});
