import test from "node:test";
import assert from "node:assert/strict";
import { todaySpend, tokenSummary, dollars } from "../src/todaySpend.js";

test("API and plan prices remain separate", () => {
  const result = todaySpend({
    spend: { Triage: 2.392481, Tasks: 0.00527, Other: 0.076132 },
    plan_equivalent: { Tasks: 5.635405, Other: 0.206915, Triage: 0.007752, Advisor: 0.635333 },
    unknown: 3, plan_unknown: 8, estimated: true,
  });
  const { api, plan } = result;
  assert.equal(result.all, undefined);
  assert.equal(api.display, "$2.47");
  assert.equal(plan.display, "$6.49");
  assert.equal(dollars(api.parts.at(-1)[1]), "<$0.01");
  assert.deepEqual([api.missing, plan.missing], [3, 8]);
});

test("unpriced usage is unknown, a quiet day is zero, and API-only responses still work", () => {
  assert.equal(todaySpend({ plan_unknown: 1 }).plan.display, "Unknown");
  assert.equal(todaySpend({ unknown: 1, plan_equivalent: { Tasks: 1 } }).api.display, "Unknown");
  assert.equal(todaySpend().api.display, "$0.00");
  assert.equal(todaySpend({ spend: { Tasks: 0.75 } }).api.display, "$0.75");
});

test("all tokens include unpriced rows and never count cached input twice", () => {
  assert.deepEqual(tokenSummary([
    { input: 110, cached: 80, writes: 20, output: 4 },
    { input: 9, output: 2, unpriced: 1, missing: 1 },
  ]), { input: 119, cached: 80, writes: 20, output: 6, missing: 1 });
});
