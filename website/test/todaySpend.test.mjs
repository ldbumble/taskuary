import test from "node:test";
import assert from "node:assert/strict";
import { dailyUsage, todaySpend, tokenSummary, hasTokens, dollars } from "../src/todaySpend.js";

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

test("hide empty model rows while retaining missing usage in the summary", () => {
  const active = [{ input: 1 }, { output: 1 }, { cached: 1 }, { writes: 1 }, { input: 5, unpriced: 1 }];
  const empty = { input: 0, output: 0, cached: 0, writes: 0, missing: 1, unpriced: 1 };
  const rows = [empty, { ...empty, requested: "astra" }, { ...empty, model: "astra" }, ...active];
  assert.deepEqual(rows.filter(hasTokens), active);
  assert.equal(tokenSummary(rows).missing, 3);
});

test("subscription and API token totals include unpriced work and count shared models once", () => {
  const result = dailyUsage({
    usage_models: [
      { basis: "plan", model: "a", input: 100, cached: 90, output: 5, unpriced: 1 },
      { basis: "api", model: "a", input: 10, output: 1 },
      { basis: "local", model: "b", input: 2, output: 0 },
      { basis: "plan", model: "c", input: 0, output: 0, missing: 1 },
    ],
    tokens_by_activity: { plan: { Tasks: 105 }, api: { Triage: 11 }, local: { Advisor: 2 } },
  });
  assert.equal(result.total, 118);
  assert.equal(result.modelCount, 2);
  assert.equal(result.counts.missing, 1);
  assert.deepEqual(result.groups.map(g => [g.basis, g.tokens, g.parts[0]]),
    [["plan", 105, ["Tasks", 105]], ["api", 11, ["Triage", 11]], ["local", 2, ["Advisor", 2]]]);
  assert.deepEqual(dailyUsage().groups, []);
});

test("HIPAA AI alone has its own label and only gateway-reported costs", () => {
  const data = { usage_models: [{ basis: "hipaa", model: "a", input: 110, cached: 80, output: 10 }] };
  assert.deepEqual(dailyUsage(data).groups, [{ basis: "hipaa", label: "HIPAA AI", tokens: 120, parts: [] }]);
  const costs = todaySpend({ hipaa_reported: { Tasks: 0.25 }, spend: { Triage: 0.50 } });
  assert.equal(costs.hipaa.display, "$0.25");
  assert.equal(costs.api.display, "$0.50");
});
