import test from "node:test";
import assert from "node:assert/strict";
import { suggester, fits } from "../src/suggest.js";

test("a cold catalogue refreshes the current text and cancels on edit", async () => {
  let fire;
  const seen = [], table = { kind: "object", word: "table", label: "table dbo.apInvoiceHistory", match: "inv", span: [0,3] };
  const s = suggester({
    timer: fn => { fire = fn; return 1; }, untimer: () => { fire = null; },
    post: async ({text}) => { seen.push(text); return seen.length < 3 ? {loading:true} : {chips:[table]}; },
    show: () => {},
  });
  const tick = async () => { fire(); await new Promise(r => setImmediate(r)); };
  s.typed("ap"); await tick();
  s.typed("inv"); await tick(); await tick();
  assert.deepEqual(seen, ["ap", "inv", "inv"]);
  assert.equal(s.pending, false);
  assert.equal(fits(table, "invo"), true);
  assert.equal(fits({...table, match:"", span:[0,0]}, "invo"), false);
});
