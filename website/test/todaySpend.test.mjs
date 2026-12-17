import test from "node:test";
import assert from "node:assert/strict";
import { todaySpend, dollars } from "../src/todaySpend.js";

test("today combines per-activity usage before rounding and keeps API and plan figures separate", () => {
  const { all, api, plan } = todaySpend({
    spend: { Triage: 2.392481, Tasks: 0.00527, Other: 0.076132 },
    plan_equivalent: { Tasks: 5.635405, Other: 0.206915, Triage: 0.007752, Advisor: 0.635333 },
    unknown: 3, plan_unknown: 8, estimated: true,
  });
  assert.equal(api.display, "$2.47");
  assert.equal(plan.display, "$6.49");
  assert.equal(all.display, "$8.96");
  assert.equal(all.parts[0][0], "Tasks");
  assert.equal(dollars(all.parts[0][1]), "$5.64");
  assert.equal(dollars(api.parts.at(-1)[1]), "<$0.01");
  assert.deepEqual([all.missing, api.missing, plan.missing], [11, 3, 8]);
});

test("unpriced usage is unknown, a quiet day is zero, and API-only responses still work", () => {
  assert.equal(todaySpend({ plan_unknown: 1 }).all.display, "Unknown");
  assert.equal(todaySpend({ unknown: 1, plan_equivalent: { Tasks: 1 } }).api.display, "Unknown");
  assert.equal(todaySpend().all.display, "$0.00");
  assert.equal(todaySpend({ spend: { Tasks: 0.75 } }).all.display, "$0.75");
});
