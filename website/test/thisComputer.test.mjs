import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const read = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");

// THE OWNER, 2026-12-01: "we should have card for local machine where you can turn off so it can't access correct but on by default no?" -
// one card on Connections, one switch, on by default, saved as it is flipped into the setting the one rulebook reads (presspolicy.THIS_COMPUTER)
test("This computer is one card with one switch, on by default, saved as it is flipped", () => {
  const src = read("ThisComputer.jsx"), conn = read("ConnectorsView.jsx");
  assert.match(src, /export const THIS_COMPUTER = "agents_this_computer"/);
  assert.match(src, /String\(v \?\? "1"\)/, "no setting stored is on");
  assert.match(src, /api\.patch\("\/api\/settings", \{ name: THIS_COMPUTER, value: v \? "1" : "0" \}\)/, "the flip is the save - no Save button");
  assert.doesNotMatch(src, />Save</);
  assert.equal((src.match(/<Switch/g) || []).length, 1, "one switch");
  assert.match(conn, /key: "this-computer", type: "this_computer", title: "This computer"/);
  assert.match(conn, /open\?\.kind === "this-computer" \? <ThisComputer/);
});
